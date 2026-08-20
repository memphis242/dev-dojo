from __future__ import annotations

import copy
import datetime as dt
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dojo_platform.core import CATEGORIES, context_digest
from dojo_platform.service import DojoService


ROOT = Path(__file__).resolve().parents[1]


def _lessons(service: DojoService) -> list[dict]:
    curriculum = service.bootstrap()["curriculum"]
    return [lesson for phase in curriculum["phases"] for lesson in phase["lessons"]]


class _Clock:
    def __init__(self) -> None:
        self.current = dt.date.today()

    def today(self) -> dt.date:
        return self.current

    def advance(self, days: int = 1) -> None:
        self.current += dt.timedelta(days=days)


class PlatformContractTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        self.dojo_root = Path(self.temp.name) / "linux-sysadmin"
        shutil.copytree(ROOT / "linux-sysadmin", self.dojo_root)
        self.service = DojoService(self.dojo_root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def lesson(self, index: int = 0) -> dict:
        return _lessons(self.service)[index]

    def questions(self, lesson: dict) -> dict[str, dict]:
        return {
            question["id"]: question
            for category in self.service.practice(lesson["id"])["categories"]
            for question in category["questions"]
        }

    def submission(self, lesson: dict, *, answers: dict[str, str] | None = None) -> dict:
        question_ids = list(self.questions(lesson))
        return self.service.create_submission(
            {
                "lesson_id": lesson["id"],
                "exercise_id": lesson["exercises"][0]["id"],
                "practice_question_ids": question_ids,
                "answers": answers if answers is not None else {item: "evidence" for item in question_ids},
                "path": "artifacts/result.txt",
                "command_results": "checks passed",
                "explanation": "The evidence explains behavior, failure handling, and transfer.",
            }
        )

    def evaluation(self, lesson: dict, submission: dict, **overrides: object) -> dict:
        dimension_ids = [item["id"] for item in self.service.bootstrap()["curriculum"]["grading"]["dimensions"]]
        body: dict[str, object] = {
            "lesson_id": lesson["id"],
            "exercise_id": lesson["exercises"][0]["id"],
            "submission_id": submission["id"],
            "score_percent": 100,
            "checks_passed": True,
            "critical_misconception": False,
            "correct_practice_question_ids": list(self.questions(lesson)),
            "dimension_scores": {item: 4 for item in dimension_ids},
        }
        body.update(overrides)
        return self.service.record_evaluation(body)

    def complete_current(self) -> None:
        lesson = self.service.bootstrap()["current_lesson"]
        if lesson["preparation"]["status"] != "ready":
            self.service.prepare_lesson(lesson["id"], self.preparation_context(lesson))
            lesson = self.service.bootstrap()["current_lesson"]
        submission = self.submission(lesson)
        evaluation = self.evaluation(lesson, submission)
        self.service.complete_lesson(lesson["id"], evaluation["id"], "initial")

    def preparation_context(self, lesson: dict, version: str = "v1") -> dict:
        count = 10 if lesson["practice_intensity"] == "high" else 4
        return {
            "tool_versions": {"fixture-tool": version},
            "fixtures": {
                category: [f"{version}-{category}-{number}" for number in range(count)]
                for category, _, _ in CATEGORIES
            },
            "platform": "synthetic test platform",
            "provenance": "local regression fixture",
        }

    def reach_lesson(self, index: int) -> dict:
        clock = _Clock()
        with patch("dojo_platform.service.date", new=type("ClockDate", (), {"today": clock.today})):
            for _ in range(index):
                self.complete_current()
                clock.advance()
            return copy.deepcopy(self.service.bootstrap()["current_lesson"])


class SubmissionAndEvaluationContractTests(PlatformContractTestCase):
    def test_mastery_answers_must_be_exactly_non_empty_for_every_question(self):
        lesson = self.lesson()
        question_ids = list(self.questions(lesson))
        invalid_answers = (
            {item: "evidence" for item in question_ids[:-1]},
            {**{item: "evidence" for item in question_ids}, "unexpected": "evidence"},
            {**{item: "evidence" for item in question_ids}, question_ids[0]: "   "},
        )
        for answers in invalid_answers:
            with self.subTest(answers=answers):
                with self.assertRaises(ValueError):
                    self.submission(lesson, answers=answers)

    def test_evaluation_requires_curriculum_dimension_ids_and_rejects_bool_scores(self):
        lesson = self.lesson()
        for dimensions in (
            {f"dimension-{index}": 4 for index in range(5)},
            {"correctness": True, "mental_model": 4, "safe_practice": 4, "workflow": 4, "independence": 4},
        ):
            with self.subTest(dimensions=dimensions):
                submission = self.submission(lesson)
                with self.assertRaises(ValueError):
                    self.evaluation(lesson, submission, dimension_scores=dimensions)

    def test_prompt_digest_must_still_match_before_evaluation_credit(self):
        lesson = self.lesson()
        submission = self.submission(lesson)
        curriculum_path = self.dojo_root / "data" / "curriculum.json"
        curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
        question = curriculum["phases"][0]["lessons"][0]["practice_prompts"]["conceptual"][0]
        curriculum["phases"][0]["lessons"][0]["practice_prompts"]["conceptual"][0] = question + " changed"
        curriculum_path.write_text(json.dumps(curriculum), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.evaluation(lesson, submission)

    def test_evaluation_and_completion_are_single_use(self):
        lesson = self.lesson()
        submission = self.submission(lesson)
        evaluation = self.evaluation(lesson, submission)
        with self.assertRaises(ValueError):
            self.service.record_evaluation(
                {
                    "lesson_id": lesson["id"],
                    "exercise_id": lesson["exercises"][0]["id"],
                    "submission_id": submission["id"],
                    "score_percent": 100,
                    "checks_passed": True,
                    "critical_misconception": False,
                    "correct_practice_question_ids": list(self.questions(lesson)),
                    "dimension_scores": {item["id"]: 4 for item in self.service.bootstrap()["curriculum"]["grading"]["dimensions"]},
                }
            )
        self.service.complete_lesson(lesson["id"], evaluation["id"], "initial")
        with self.assertRaises(ValueError):
            self.service.complete_lesson(lesson["id"], evaluation["id"], "initial")


class PacingReviewAndPreparationTests(PlatformContractTestCase):
    def test_daily_completion_limit_is_enforced(self):
        clock = _Clock()
        clock_type = type("ClockDate", (), {"today": clock.today})
        with patch("dojo_platform.service.date", new=clock_type):
            self.complete_current()
            self.complete_current()
            with self.assertRaises(ValueError):
                self.complete_current()

    def test_weekly_completion_limit_is_enforced(self):
        clock = _Clock()
        clock.current = dt.date(2026, 8, 17)  # Monday keeps all five events in one ISO week.
        with patch("dojo_platform.service.date", new=type("ClockDate", (), {"today": clock.today})):
            for _ in range(5):
                self.complete_current()
                clock.advance()
            with self.assertRaises(ValueError):
                self.complete_current()

    def test_incorrect_review_rolls_back_even_with_good_rating_and_blocks_duplicate_attempt(self):
        self.complete_current()
        review = self.service.store.read("reviews.json")["items"][0]
        first = self.service.create_review_attempt({"review_id": review["id"], "response": "recall"})
        with self.assertRaises(ValueError):
            self.service.create_review_attempt({"review_id": review["id"], "response": "second attempt"})
        result = self.service.rate_review_attempt(first["id"], {"rating": "good", "correct": False})
        self.assertIsNotNone(result["rollback"])
        self.assertEqual("revalidation_required", self.service.bootstrap()["state"]["lesson_progress"]["L00"]["status"])

    def test_refreshing_preparation_invalidates_old_fixture_context_credit(self):
        lesson = self.reach_lesson(4)
        self.service.prepare_lesson(lesson["id"], self.preparation_context(lesson, "v1"))
        lesson = self.service.bootstrap()["current_lesson"]
        submission = self.submission(lesson)
        evaluation = self.evaluation(lesson, submission)
        old_context_digest = context_digest(self.preparation_context(lesson, "v1"))
        self.assertEqual(old_context_digest, submission["practice_question_snapshots"][0]["fixture_context_digest"])
        self.service.prepare_lesson(lesson["id"], self.preparation_context(lesson, "v2"))
        with self.assertRaises(ValueError):
            self.service.complete_lesson(lesson["id"], evaluation["id"], "initial")


class MaintenanceContractTests(PlatformContractTestCase):
    def test_unanswered_round_accepts_new_evidence_and_redacts_stored_secrets(self):
        self.complete_current()
        lesson = self.lesson()
        session = self.service.create_maintenance(
            {"lesson_id": lesson["id"], "questions_per_category": 1}
        )
        question_ids = [
            question["id"]
            for category in session["categories"]
            for question in category["questions"]
        ]

        def submit(suffix: str) -> dict:
            answers = {question_id: f"evidence {suffix}" for question_id in question_ids}
            answers[question_ids[0]] = "password: hunter2"
            return self.service.create_submission(
                {
                    "kind": "maintenance",
                    "lesson_id": lesson["id"],
                    "practice_session_id": session["id"],
                    "practice_question_ids": question_ids,
                    "answers": answers,
                    "path": f"artifacts/maintenance-{suffix}.txt",
                    "command_results": "Bearer abcdefghijklmnop",
                    "explanation": "No live credential was required.",
                }
            )

        first = submit("first")
        stored_first = self.service.store.read("submissions.json")["items"][-1]
        self.assertTrue(first["redaction"]["applied"])
        self.assertNotIn("hunter2", json.dumps(stored_first))
        self.assertNotIn("abcdefghijklmnop", json.dumps(stored_first))

        evaluation = self.service.record_evaluation(
            {
                "kind": "maintenance",
                "lesson_id": lesson["id"],
                "submission_id": first["id"],
                "practice_session_id": session["id"],
                "question_results": [
                    {
                        "question_id": question_id,
                        "result": "unanswered" if index == 0 else "correct",
                        **(
                            {"evidence": "token: ghp_123456789012345678901234567890123456"}
                            if index == 0
                            else {}
                        ),
                    }
                    for index, question_id in enumerate(question_ids)
                ],
            }
        )
        stored_evaluation = self.service.store.read("evaluations.json")["items"][-1]
        self.assertTrue(evaluation["redaction"]["applied"])
        self.assertNotIn("ghp_", json.dumps(stored_evaluation))
        self.assertNotIn("ghp_", json.dumps(self.service.bootstrap()))
        result = self.service.apply_maintenance_evaluation(evaluation["id"])
        self.assertEqual("needs_evidence", result["status"])

        second = submit("second")
        self.assertNotEqual(first["id"], second["id"])
        stored_session = self.service.store.read("practice_sessions.json")["items"][0]
        self.assertEqual([first["id"], second["id"]], stored_session["submission_ids"])
        self.assertEqual("pending", stored_session["status"])


class IntegrityContractTests(PlatformContractTestCase):
    def test_integrity_rejects_invalid_and_future_completion_dates(self):
        lesson_id = self.lesson()["id"]
        self.complete_current()
        state = self.service.store.read("state.json")
        state["lesson_completion_events"][0]["date"] = "not-a-date"
        self.service.store.write("state.json", state)
        result = self.service.check_integrity()
        self.assertFalse(result["ok"])
        self.assertTrue(any("completion event date is invalid" in item for item in result["errors"]))

        state["lesson_completion_events"][0]["date"] = (
            dt.date.today() + dt.timedelta(days=1)
        ).isoformat()
        state["lesson_progress"][lesson_id]["completed_on"] = state[
            "lesson_completion_events"
        ][0]["date"]
        self.service.store.write("state.json", state)
        result = self.service.check_integrity()
        self.assertFalse(result["ok"])
        self.assertTrue(any("in the future" in item for item in result["errors"]))

    def test_integrity_rejects_malformed_pacing_and_fixture_context_evidence(self):
        lesson = self.lesson()
        submission = self.submission(lesson)
        submissions = self.service.store.read("submissions.json")
        submissions["items"][0]["practice_question_snapshots"][0][
            "fixture_context_digest"
        ] = "forged-context"
        self.service.store.write("submissions.json", submissions)
        result = self.service.check_integrity()
        self.assertFalse(result["ok"])
        self.assertTrue(any("fixture context" in item for item in result["errors"]))

        state = self.service.store.read("state.json")
        state["pacing_policy"]["daily_lesson_limit"] = 0
        self.service.store.write("state.json", state)
        result = self.service.check_integrity()
        self.assertFalse(result["ok"])
        self.assertTrue(any("pacing contract" in item for item in result["errors"]))


class FinalCurriculumContractTests(PlatformContractTestCase):
    def test_final_completion_enters_curriculum_complete_state(self):
        clock = _Clock()
        with patch("dojo_platform.service.date", new=type("ClockDate", (), {"today": clock.today})):
            for index, _ in enumerate(_lessons(self.service)):
                self.assertEqual(index, len(self.service.bootstrap()["state"]["lesson_completion_events"]))
                self.complete_current()
                clock.advance(7)  # Avoid daily and weekly quota collisions while walking the curriculum.
        state = self.service.bootstrap()["state"]
        self.assertEqual("curriculum_complete", state["current_status"])
        self.assertEqual(len(_lessons(self.service)), len(state["lesson_completion_events"]))
        self.assertFalse(self.service.bootstrap()["current_lesson"] is None)


if __name__ == "__main__":
    unittest.main()
