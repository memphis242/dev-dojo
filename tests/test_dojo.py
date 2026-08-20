from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import dojo_server
import dojo_admin
from dojo_core import (
    PRACTICE_CATEGORIES,
    build_maintenance_practice_set,
    build_practice_bank,
    dependency_practice_ready,
    lesson_pacing,
    next_review,
    practice_prompt_digest,
    record_lesson_completion,
)
from dojo_server import activity_payload, public_practice_session, public_reviews, rollback_to_lesson


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BASE_LESSON_IDS = tuple(f"L{index:02d}" for index in range(36))
BASE_EXERCISE_IDS = (
    "L00-E1", "L01-E1", "L01-E2", "L02-E1", "L03-E1", "L03-E2", "L04-E1", "L05-E1",
    "L06-E1", "L07-E1", "L08-E1", "L09-E1", "L09-E2", "L10-E1", "L11-E1", "L12-E1",
    "L13-E1", "L14-E1", "L15-E1", "L16-E1", "L17-E1", "L18-E1", "L19-E1", "L20-E1",
    "L21-E1", "L22-E1", "L23-E1", "L24-E1", "L25-E1", "L26-E1", "L27-E1", "L28-E1",
    "L29-E1", "L30-E1", "L31-E1", "L32-E1", "L33-E1", "L34-E1", "L35-E1",
)
DEPENDENCY_LESSON_IDS = tuple(f"D{index:02d}" for index in range(1, 28))
DEPENDENCY_EXERCISE_IDS = tuple(f"D{index:02d}-E1" for index in range(1, 28))


def load(name: str):
    with (DATA / name).open(encoding="utf-8") as source:
        return json.load(source)


class SchedulerTests(unittest.TestCase):
    def test_again_returns_to_one_day(self):
        stage, due = next_review(4, "again", date(2026, 8, 17))
        self.assertEqual(stage, 0)
        self.assertEqual(due, date(2026, 8, 18))

    def test_hard_repeats_current_interval(self):
        stage, due = next_review(2, "hard", date(2026, 8, 17))
        self.assertEqual(stage, 2)
        self.assertEqual(due, date(2026, 8, 24))

    def test_good_advances_one_stage(self):
        stage, due = next_review(0, "good", date(2026, 8, 17))
        self.assertEqual(stage, 1)
        self.assertEqual(due, date(2026, 8, 20))

    def test_easy_advances_two_stages_and_caps(self):
        self.assertEqual(next_review(0, "easy", date(2026, 8, 17)), (2, date(2026, 8, 24)))
        self.assertEqual(next_review(5, "easy", date(2026, 8, 17)), (5, date(2026, 10, 16)))

    def test_invalid_values_are_rejected(self):
        with self.assertRaises(ValueError):
            next_review(-1, "good", date.today())
        with self.assertRaises(ValueError):
            next_review(0, "perfect", date.today())

    def test_daily_and_weekly_lesson_limits_are_hard_gates(self):
        state = {
            "pacing_policy": {"daily_lesson_limit": 2, "weekly_lesson_limit": 5},
            "lesson_completion_events": [],
        }
        day = date(2026, 8, 19)
        record_lesson_completion(state, "L00", day, "initial")
        record_lesson_completion(state, "L01", day, "initial")
        pacing = lesson_pacing(state, day)
        self.assertFalse(pacing["can_complete_lesson"])
        self.assertIn("daily", pacing["blocked_by"])
        with self.assertRaisesRegex(ValueError, "daily"):
            record_lesson_completion(state, "L02", day, "initial")

        weekly_state = {
            "pacing_policy": {"daily_lesson_limit": 2, "weekly_lesson_limit": 5},
            "lesson_completion_events": [
                {"date": "2026-08-17", "lesson_id": "L00", "mode": "initial"},
                {"date": "2026-08-17", "lesson_id": "L01", "mode": "initial"},
                {"date": "2026-08-18", "lesson_id": "L02", "mode": "initial"},
                {"date": "2026-08-18", "lesson_id": "L03", "mode": "initial"},
                {"date": "2026-08-19", "lesson_id": "L04", "mode": "initial"},
            ],
        }
        pacing = lesson_pacing(weekly_state, date(2026, 8, 20))
        self.assertFalse(pacing["can_complete_lesson"])
        self.assertEqual(pacing["blocked_by"], ["weekly"])

    def test_fresh_practice_is_deterministic_but_changes_by_sequence(self):
        curriculum = dojo_server.load_curriculum()
        lesson = dojo_server.find_lesson(curriculum, "D03")
        first = build_maintenance_practice_set(lesson, 1, 1)
        repeated = build_maintenance_practice_set(lesson, 1, 1)
        second = build_maintenance_practice_set(lesson, 2, 1)
        self.assertEqual(first, repeated)
        self.assertEqual(first["total_questions"], 6)
        self.assertEqual(len(first["categories"]), 6)
        first_prompts = {
            question["prompt"] for category in first["categories"] for question in category["questions"]
        }
        second_prompts = {
            question["prompt"] for category in second["categories"] for question in category["questions"]
        }
        self.assertTrue(first_prompts.isdisjoint(second_prompts))

    def test_fresh_practice_size_is_restricted(self):
        lesson = dojo_server.find_lesson(dojo_server.load_curriculum(), "L00")
        self.assertEqual(build_maintenance_practice_set(lesson, 1, 4)["total_questions"], 24)
        for invalid in (0, 3, 5):
            with self.assertRaises(ValueError):
                build_maintenance_practice_set(lesson, 1, invalid)

    def test_hundreds_of_early_lesson_rounds_are_fresh_and_stay_in_scope(self):
        lesson = dojo_server.find_lesson(dojo_server.load_curriculum(), "L00")
        seen_prompts = set()
        for sequence in range(1, 501):
            size = (1, 2, 4)[sequence % 3]
            generated = build_maintenance_practice_set(lesson, sequence, size)
            prompts = {
                question["prompt"]
                for category in generated["categories"]
                for question in category["questions"]
            }
            self.assertEqual(len(prompts), generated["total_questions"])
            self.assertTrue(prompts.isdisjoint(seen_prompts))
            seen_prompts.update(prompts)
        combined = " ".join(seen_prompts).casefold()
        for untaught in ("ownership or error tradeoff", "stable application error", "service shutdown", "cargo tree -e features"):
            self.assertNotIn(untaught, combined)


class CurriculumContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.curriculum = dojo_server.load_curriculum()
        cls.state = load("state.json")
        cls.capstone = load("capstone.json")
        cls.phases = cls.curriculum["phases"]
        cls.lessons = [lesson for phase in cls.phases for lesson in phase["lessons"]]

    def test_curriculum_has_unique_ordered_lessons_and_exercises(self):
        lesson_ids = [lesson["id"] for lesson in self.lessons]
        self.assertEqual(len(lesson_ids), len(set(lesson_ids)))
        self.assertGreaterEqual(len(lesson_ids), 30)
        seen = set()
        exercise_ids = []
        for lesson in self.lessons:
            self.assertTrue(set(lesson["prerequisites"]).issubset(seen))
            self.assertTrue(lesson["objectives"])
            self.assertTrue(lesson["topics"])
            self.assertTrue(lesson["exercises"])
            self.assertTrue(lesson["mastery_gate"])
            exercise_ids.extend(item["id"] for item in lesson["exercises"])
            seen.add(lesson["id"])
        self.assertEqual(len(exercise_ids), len(set(exercise_ids)))

    def test_dependency_lessons_are_inserted_without_renumbering_existing_lessons(self):
        lesson_ids = [lesson["id"] for lesson in self.lessons]
        self.assertEqual(len(lesson_ids), 63)
        base = load("curriculum.json")
        base_lessons = [lesson for phase in base["phases"] for lesson in phase["lessons"]]
        self.assertEqual(tuple(lesson["id"] for lesson in base_lessons), BASE_LESSON_IDS)
        self.assertEqual(
            tuple(exercise["id"] for lesson in base_lessons for exercise in lesson["exercises"]),
            BASE_EXERCISE_IDS,
        )
        dependency_lessons = [lesson for lesson in self.lessons if lesson["id"].startswith("D")]
        self.assertEqual(tuple(lesson["id"] for lesson in dependency_lessons), DEPENDENCY_LESSON_IDS)
        self.assertEqual(
            tuple(exercise["id"] for lesson in dependency_lessons for exercise in lesson["exercises"]),
            DEPENDENCY_EXERCISE_IDS,
        )
        for dependency_id in ("D01", "D03", "D04", "D06", "D08", "D10", "D14", "D19", "D22", "D27"):
            self.assertIn(dependency_id, lesson_ids)

    def test_missing_dependency_curriculum_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            isolated_data = Path(temporary)
            shutil.copy2(DATA / "curriculum.json", isolated_data / "curriculum.json")
            original_data_dir = dojo_server.DATA_DIR
            dojo_server.DATA_DIR = isolated_data
            try:
                with self.assertRaisesRegex(ValueError, "required dependency curriculum"):
                    dojo_server.load_curriculum()
            finally:
                dojo_server.DATA_DIR = original_data_dir

    def test_every_dependency_insertion_is_in_the_linear_prerequisite_chain(self):
        ordered = [lesson["id"] for lesson in self.lessons]
        expected_edges = {
            "L10": "D01",
            "D01": "L11",
            "L12": "D03",
            "L13": "D04",
            "D04": "D05",
            "L14": "D06",
            "D07": "D08",
            "D08": "L15",
            "L18": "D10",
            "D10": "L19",
            "L28": "D14",
            "D18": "D19",
            "D19": "L29",
            "D26": "L31",
            "L33": "D27",
            "D27": "L34",
        }
        for prerequisite_id, lesson_id in expected_edges.items():
            lesson = next(item for item in self.lessons if item["id"] == lesson_id)
            self.assertIn(prerequisite_id, lesson["prerequisites"])
            self.assertLess(ordered.index(prerequisite_id), ordered.index(lesson_id))

    def test_current_position_exists_and_is_available(self):
        lesson_ids = {lesson["id"] for lesson in self.lessons}
        phase_ids = {phase["id"] for phase in self.phases}
        self.assertIn(self.state["current_lesson_id"], lesson_ids)
        self.assertIn(self.state["current_phase_id"], phase_ids)
        self.assertIn(self.state["current_lesson_id"], self.state["lesson_progress"])

    def test_first_assigned_lesson_teaches_every_required_construct(self):
        first = next(lesson for lesson in self.lessons if lesson["id"] == "L00")
        teaching_text = " ".join(
            block.get("title", "") + " " + block.get("body", "") + " " + block.get("code", "")
            for block in first["teaching"]
        )
        for required in ("Cargo", "rustc", "crate", "fn main", "println!"):
            self.assertIn(required, teaching_text)

    def test_phase_ids_match_capstone_subsystem_milestones(self):
        phase_ids = {phase["id"] for phase in self.phases}
        for subsystem in self.capstone["subsystems"]:
            self.assertIn(subsystem["built_during"], phase_ids)
            self.assertTrue(subsystem["deliverables"])

    def test_grading_contract_has_five_dimensions(self):
        dimensions = self.curriculum["grading"]["dimensions"]
        self.assertEqual(len(dimensions), 5)
        self.assertEqual(len({item["id"] for item in dimensions}), 5)

    def test_every_lesson_has_all_six_practice_categories_at_required_depth(self):
        all_question_ids = set()
        for lesson in self.lessons:
            bank = build_practice_bank(lesson)
            self.assertEqual(len(bank["categories"]), 6)
            expected = 10 if bank["intensity"] == "high" else 4
            self.assertEqual(bank["required_per_category"], expected)
            self.assertEqual(bank["total_questions"], expected * 6)
            for category in bank["categories"]:
                self.assertEqual(len(category["questions"]), expected)
                for question in category["questions"]:
                    self.assertTrue(question["prompt"].strip())
                    self.assertNotIn(question["id"], all_question_ids)
                    all_question_ids.add(question["id"])

    def test_high_intensity_dependency_topics_have_sixty_required_questions(self):
        for lesson_id in ("D08", "D10", "L19", "D13", "D16", "D17", "D19", "D25", "D26"):
            lesson = next(item for item in self.lessons if item["id"] == lesson_id)
            bank = build_practice_bank(lesson)
            self.assertEqual(bank["intensity"], "high")
            self.assertEqual(bank["total_questions"], 60)

    def test_dependency_lessons_require_version_current_concrete_fixtures(self):
        dependency_lessons = [lesson for lesson in self.lessons if lesson["id"].startswith("D")]
        self.assertEqual(len(dependency_lessons), 27)
        for lesson in dependency_lessons:
            self.assertEqual(lesson["practice_fixture_status"], "requires_preparation")
            self.assertFalse(dependency_practice_ready(lesson))

    def test_incorrect_recall_rolls_back_completed_sequence(self):
        state = {
            "current_phase_id": "P0",
            "current_lesson_id": "L03",
            "current_status": "ready",
            "next_action": "Continue",
            "lesson_progress": {
                "L00": {"status": "complete", "completed_on": "2026-08-01"},
                "L01": {"status": "complete", "completed_on": "2026-08-02"},
                "L02": {"status": "complete", "completed_on": "2026-08-03"},
            },
            "rollbacks": [],
        }
        result = rollback_to_lesson(state, self.curriculum, "L01", "R-L01-001")
        self.assertEqual(state["current_lesson_id"], "L01")
        self.assertEqual(state["lesson_progress"]["L00"]["status"], "complete")
        self.assertEqual(state["lesson_progress"]["L01"]["status"], "revalidation_required")
        self.assertEqual(state["lesson_progress"]["L02"]["status"], "revalidation_required")
        self.assertEqual(state["lesson_progress"]["L01"]["completed_on"], "2026-08-02")
        self.assertEqual(result["impacted_lesson_ids"], ["L01", "L02"])

    def test_later_failure_does_not_move_forward_from_an_earlier_rollback(self):
        state = {
            "current_phase_id": "P0",
            "current_lesson_id": "L01",
            "current_status": "revalidation_required",
            "next_action": "Revalidate",
            "lesson_progress": {
                "L01": {"status": "revalidation_required", "completed_on": "2026-08-01"},
                "L02": {"status": "complete", "completed_on": "2026-08-02"},
                "L03": {"status": "complete", "completed_on": "2026-08-03"},
            },
            "rollbacks": [],
        }
        result = rollback_to_lesson(state, self.curriculum, "L03", "evaluation-late")
        self.assertEqual(result["requested_source_lesson_id"], "L03")
        self.assertEqual(result["source_lesson_id"], "L01")
        self.assertEqual(state["current_lesson_id"], "L01")

    def test_rollback_preserves_an_earlier_unfinished_inserted_lesson(self):
        state = {
            "current_phase_id": "P2",
            "current_lesson_id": "D01",
            "current_status": "content_preparation_required",
            "next_action": "Prepare D01",
            "lesson_progress": {
                "D01": {"status": "content_preparation_required", "completed_on": None},
                "L11": {"status": "complete", "completed_on": "2026-08-02"},
                "D02": {"status": "complete", "completed_on": "2026-08-03"},
            },
            "rollbacks": [],
        }
        result = rollback_to_lesson(state, self.curriculum, "L11", "review-L11")
        self.assertEqual(result["source_lesson_id"], "D01")
        self.assertEqual(result["revalidation_source_lesson_id"], "L11")
        self.assertEqual(result["impacted_lesson_ids"], ["L11", "D02"])
        self.assertEqual(state["current_lesson_id"], "D01")
        self.assertEqual(state["lesson_progress"]["D01"]["status"], "content_preparation_required")

    def test_all_persisted_references_resolve(self):
        lesson_ids = {lesson["id"] for lesson in self.lessons}
        exercises_by_lesson = {
            lesson["id"]: {exercise["id"] for exercise in lesson.get("exercises", [])}
            for lesson in self.lessons
        }
        practice_by_lesson = {
            lesson["id"]: {
                question["id"]
                for category in build_practice_bank(lesson)["categories"]
                for question in category["questions"]
            }
            for lesson in self.lessons
        }
        submissions = load("submissions.json")
        evaluations = load("evaluations.json")
        sessions = load("practice_sessions.json")
        submission_ids = {submission["id"] for submission in submissions}
        evaluation_ids = {evaluation["id"] for evaluation in evaluations}
        submissions_by_id = {submission["id"]: submission for submission in submissions}
        evaluations_by_id = {evaluation["id"]: evaluation for evaluation in evaluations}
        session_ids = {session["id"] for session in sessions}
        self.assertTrue(set(self.state.get("lesson_progress", {})).issubset(lesson_ids))
        for review in load("reviews.json"):
            self.assertIn(review["source_lesson_id"], lesson_ids)
        for submission in submissions:
            self.assertIn(submission["lesson_id"], lesson_ids)
            if submission.get("kind", "lesson_mastery") == "lesson_mastery":
                self.assertIn(submission["exercise_id"], exercises_by_lesson[submission["lesson_id"]])
                self.assertTrue(
                    set(submission.get("practice_question_ids", [])).issubset(
                        practice_by_lesson[submission["lesson_id"]]
                    )
                )
                snapshots = submission.get("practice_question_snapshots", [])
                self.assertEqual(
                    {snapshot["id"] for snapshot in snapshots},
                    set(submission.get("practice_question_ids", [])),
                )
                for snapshot in snapshots:
                    self.assertEqual(
                        snapshot["digest"],
                        practice_prompt_digest(snapshot["id"], snapshot["prompt"]),
                    )
                if submission.get("evaluation_id"):
                    self.assertIn(submission["evaluation_id"], evaluation_ids)
                    self.assertEqual(
                        evaluations_by_id[submission["evaluation_id"]].get("submission_id"),
                        submission["id"],
                    )
            else:
                self.assertIn(submission["practice_session_id"], session_ids)
        for evaluation in evaluations:
            self.assertIn(evaluation["lesson_id"], lesson_ids)
            if evaluation.get("submission_id"):
                self.assertIn(evaluation["submission_id"], submission_ids)
        for event in self.state.get("lesson_completion_events", []):
            self.assertIn(event["lesson_id"], lesson_ids)
            if event.get("evaluation_id"):
                self.assertIn(event["evaluation_id"], evaluation_ids)
            if event.get("submission_id"):
                self.assertIn(event["submission_id"], submission_ids)
                self.assertEqual(
                    submissions_by_id[event["submission_id"]].get("evaluation_id"),
                    event.get("evaluation_id"),
                )
        for rollback in self.state.get("rollbacks", []):
            self.assertIn(rollback["source_lesson_id"], lesson_ids)
            if rollback.get("requested_source_lesson_id"):
                self.assertIn(rollback["requested_source_lesson_id"], lesson_ids)
            self.assertTrue(set(rollback.get("impacted_lesson_ids", [])).issubset(lesson_ids))
        all_session_question_ids = set()
        for session in sessions:
            self.assertIn(session["lesson_id"], lesson_ids)
            self.assertTrue(set(session.get("submission_ids", [])).issubset(submission_ids))
            if session.get("latest_evaluation_id"):
                self.assertIn(session["latest_evaluation_id"], evaluation_ids)
            question_ids = {
                question["id"]
                for category in session["categories"]
                for question in category["questions"]
            }
            self.assertTrue(question_ids.isdisjoint(all_session_question_ids))
            all_session_question_ids.update(question_ids)

    def test_legacy_position_migrates_to_earliest_inserted_incomplete_lesson(self):
        state = {
            "current_phase_id": "P2",
            "current_lesson_id": "L12",
            "current_status": "available",
            "next_action": "Begin L12",
            "lesson_progress": {
                lesson["id"]: {"status": "complete", "completed_on": "2026-08-01"}
                for lesson in self.lessons
                if lesson["id"] in {f"L{index:02d}" for index in range(12)}
            },
        }
        changed = dojo_server.reconcile_curriculum_position(state, self.curriculum)
        self.assertTrue(changed)
        self.assertEqual(state["current_lesson_id"], "D01")
        self.assertEqual(state["lesson_progress"]["L11"]["status"], "complete")
        self.assertEqual(state["lesson_progress"]["D01"]["status"], "content_preparation_required")


class PrivacyContractTests(unittest.TestCase):
    def test_expected_review_points_are_not_sent_before_attempt(self):
        private = [{
            "id": "R1",
            "prompt": "Explain a move",
            "expected_points": ["ownership transfers"],
        }]
        public = public_reviews(private)
        self.assertNotIn("expected_points", public[0])
        self.assertIn("prompt", public[0])

    def test_maintenance_expected_evidence_is_never_public(self):
        lesson = dojo_server.find_lesson(dojo_server.load_curriculum(), "L00")
        generated = build_maintenance_practice_set(lesson, 1, 1)
        session = {
            "id": "MPS-L00-000001",
            "lesson_id": "L00",
            "categories": generated["categories"],
        }
        public = public_practice_session(session)
        for category in public["categories"]:
            for question in category["questions"]:
                self.assertNotIn("expected_evidence", question)


class ApiWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.test_data = Path(cls.temporary.name)
        for source in DATA.glob("*.json"):
            shutil.copy2(source, cls.test_data / source.name)
        cls.original_data_dir = dojo_server.DATA_DIR
        dojo_server.DATA_DIR = cls.test_data
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), dojo_server.DojoHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        dojo_server.DATA_DIR = cls.original_data_dir
        cls.temporary.cleanup()

    def setUp(self):
        for source in DATA.glob("*.json"):
            shutil.copy2(source, self.test_data / source.name)

    def request_json(self, path: str, body: dict | None = None):
        encoded = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(
            self.base_url + path,
            data=encoded,
            headers={"Content-Type": "application/json"} if encoded else {},
        )
        with urlopen(request, timeout=2) as response:
            return response.status, json.load(response)

    def prepare_dependency_lesson(self, lesson_id: str):
        extension = load_from(self.test_data, "dependency_lessons.json")
        lesson = next(
            insertion["lesson"]
            for insertion in extension["insertions"]
            if insertion["lesson"]["id"] == lesson_id
        )
        count = 10 if lesson.get("practice_intensity") == "high" else 4
        lesson["practice_fixtures"] = {
            category_id: [
                f"{lesson_id} concrete {category_id} fixture {index}: inspect a pinned local crate API and record executable evidence."
                for index in range(1, count + 1)
            ]
            for category_id, _, _ in PRACTICE_CATEGORIES
        }
        lesson["practice_fixture_context"] = {
            "prepared_on": date.today().isoformat(),
            "rust_version": "test-toolchain",
            "dependency_versions": "test-lockfile",
        }
        dojo_server.write_json("dependency_lessons.json", extension)
        prepared = dojo_server.find_lesson(dojo_server.load_curriculum(), lesson_id)
        self.assertTrue(dependency_practice_ready(prepared))
        return prepared

    def store_mastery_evidence(
        self,
        lesson: dict,
        evaluation_id: str,
        correct_question_ids: list[str],
        *,
        mastery_epoch: int = 1,
        submitted_question_ids: list[str] | None = None,
    ) -> tuple[dict, dict]:
        question_ids = correct_question_ids if submitted_question_ids is None else submitted_question_ids
        submission_id = f"submission-{evaluation_id}"
        submission = {
            "id": submission_id,
            "kind": "lesson_mastery",
            "lesson_id": lesson["id"],
            "exercise_id": lesson["exercises"][0]["id"],
            "mastery_epoch": mastery_epoch,
            "practice_question_ids": sorted(set(question_ids)),
            "practice_question_snapshots": dojo_server.practice_question_snapshots(lesson, question_ids),
            "status": "evaluated",
            "evaluation_id": evaluation_id,
        }
        evaluation = {
            "id": evaluation_id,
            "kind": "lesson_mastery",
            "submission_id": submission_id,
            "lesson_id": lesson["id"],
            "exercise_id": lesson["exercises"][0]["id"],
            "outcome": "pass",
            "mastery_epoch": mastery_epoch,
            "correct_practice_question_ids": correct_question_ids,
        }
        dojo_server.write_json("submissions.json", [submission])
        dojo_server.write_json("evaluations.json", [evaluation])
        return submission, evaluation

    def test_health_and_dashboard(self):
        initial_state = load_from(self.test_data, "state.json")
        status, health = self.request_json("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        status, dashboard = self.request_json("/api/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(dashboard["current_lesson"]["id"], "L00")
        self.assertIn("pacing", dashboard)
        self.assertEqual(len(dashboard["activity"]["days"]) // 7, 52)
        after = load_from(self.test_data, "state.json")
        self.assertEqual(after["current_status"], initial_state["current_status"])
        self.assertEqual(after["next_action"], initial_state["next_action"])

    def test_data_transaction_restores_an_interrupted_multi_file_write(self):
        original_state = load_from(self.test_data, "state.json")
        original_sessions = load_from(self.test_data, "practice_sessions.json")
        with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
            with dojo_server.data_transaction("state.json", "practice_sessions.json"):
                changed_state = dict(original_state)
                changed_state["current_lesson_id"] = "broken"
                dojo_server.write_json("state.json", changed_state)
                dojo_server.write_json("practice_sessions.json", [{"id": "partial"}])
                raise RuntimeError("simulated interruption")
        self.assertEqual(load_from(self.test_data, "state.json"), original_state)
        self.assertEqual(load_from(self.test_data, "practice_sessions.json"), original_sessions)
        self.assertFalse((self.test_data / ".transaction-journal.json").exists())

    def test_read_api_recovers_a_prepared_transaction_before_returning_data(self):
        original = load_from(self.test_data, "evaluations.json")
        dojo_server.write_json(
            ".transaction-journal.json",
            {"status": "prepared", "snapshots": {"evaluations.json": original}},
        )
        dojo_server.write_json("evaluations.json", [{"id": "partial-write"}])
        _, evaluations = self.request_json("/api/evaluations")
        self.assertEqual(evaluations, original)
        self.assertFalse((self.test_data / ".transaction-journal.json").exists())

    def test_invalid_maintenance_history_pagination_is_a_bad_request(self):
        for query in ("offset=not-a-number", "offset=-1", "limit=0", "limit=51"):
            try:
                self.request_json(f"/api/maintenance-practice?{query}")
            except HTTPError as error:
                self.assertEqual(error.code, 400)
                error.close()
            else:
                self.fail(f"invalid pagination must be rejected: {query}")

    def test_practice_api_exposes_twenty_four_current_lesson_questions(self):
        status, practice = self.request_json("/api/practice/L00")
        self.assertEqual(status, 200)
        self.assertEqual(practice["total_questions"], 24)
        self.assertEqual([len(item["questions"]) for item in practice["categories"]], [4] * 6)

    def test_submission_is_validated_and_persisted(self):
        status, submission = self.request_json(
            "/api/submissions",
            {
                "lesson_id": "L00",
                "exercise_id": "L00-E1",
                "path": "exercises/00-greeting",
                "command_results": "All four required commands succeeded.",
                "explanation": "Cargo orchestrates the package; rustc compiles the crate.",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(submission["status"], "pending")
        self.assertEqual(submission["mastery_epoch"], 1)
        self.assertEqual(submission["practice_question_snapshots"], [])
        stored = load_from(self.test_data, "submissions.json")
        self.assertTrue(any(item["id"] == submission["id"] for item in stored))

        try:
            self.request_json(
                "/api/submissions",
                {
                    "lesson_id": "L00",
                    "exercise_id": "not-real",
                    "path": "../outside",
                    "command_results": "none",
                    "explanation": "none",
                },
            )
        except HTTPError as error:
            self.assertEqual(error.code, 400)
            error.close()
        else:
            self.fail("invalid exercise and traversal path should be rejected")

    def make_completed_l00(self, *, pacing_blocked: bool = False):
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "L01"
        state["current_status"] = "available"
        state["lesson_progress"]["L00"] = {
            "status": "complete",
            "attempts": 1,
            "best_score_percent": 90,
            "completed_on": "2026-08-01",
            "mastery_epoch": 1,
        }
        state["lesson_progress"]["L01"] = {
            "status": "available",
            "attempts": 0,
            "best_score_percent": None,
            "completed_on": None,
        }
        if pacing_blocked:
            today = date.today().isoformat()
            state["lesson_completion_events"] = [
                {"id": "completion-000001", "date": today, "lesson_id": "L00", "mode": "initial"},
                {"id": "completion-000002", "date": today, "lesson_id": "L01", "mode": "initial"},
            ]
        dojo_server.write_json("state.json", state)

    def create_maintenance_session(self, questions_per_category: int = 1):
        self.make_completed_l00()
        status, session = self.request_json(
            "/api/maintenance-practice",
            {"lesson_id": "L00", "questions_per_category": questions_per_category},
        )
        self.assertEqual(status, 201)
        return session

    def maintenance_answers(self, session: dict):
        return {
            question["id"]: f"Constructed evidence for {question['id']}"
            for category in session["categories"]
            for question in category["questions"]
        }

    def test_maintenance_practice_requires_a_completed_lesson(self):
        _, payload = self.request_json("/api/maintenance-practice")
        self.assertEqual(payload["eligible_lessons"], [])
        try:
            self.request_json(
                "/api/maintenance-practice",
                {"lesson_id": "L00", "questions_per_category": 1},
            )
        except HTTPError as error:
            self.assertEqual(error.code, 400)
            error.close()
        else:
            self.fail("an incomplete lesson must not generate maintenance practice")

    def test_maintenance_practice_ignores_completion_quota_and_hides_evidence(self):
        self.make_completed_l00(pacing_blocked=True)
        before = load_from(self.test_data, "state.json")["lesson_completion_events"]
        status, session = self.request_json(
            "/api/maintenance-practice",
            {"lesson_id": "L00", "questions_per_category": 2},
        )
        self.assertEqual(status, 201)
        self.assertEqual(session["total_questions"], 12)
        self.assertEqual(before, load_from(self.test_data, "state.json")["lesson_completion_events"])
        for category in session["categories"]:
            for question in category["questions"]:
                self.assertNotIn("expected_evidence", question)
        _, payload = self.request_json("/api/maintenance-practice")
        self.assertFalse(payload["pacing"]["can_complete_lesson"])
        self.assertEqual(payload["eligible_lessons"][0]["id"], "L00")

    def test_only_one_active_maintenance_round_exists_per_lesson(self):
        session = self.create_maintenance_session()
        try:
            self.request_json(
                "/api/maintenance-practice",
                {"lesson_id": "L00", "questions_per_category": 1},
            )
        except HTTPError as error:
            self.assertEqual(error.code, 400)
            error.close()
        else:
            self.fail("a second active round for one lesson must be rejected")
        _, payload = self.request_json("/api/maintenance-practice?offset=999&limit=1")
        self.assertEqual([item["id"] for item in payload["active_sessions"]], [session["id"]])
        self.assertEqual(payload["sessions"], [])

    def test_maintenance_submission_requires_exact_question_coverage(self):
        session = self.create_maintenance_session()
        answers = self.maintenance_answers(session)
        omitted_id = next(iter(answers))
        incomplete = dict(answers)
        incomplete.pop(omitted_id)
        try:
            self.request_json(
                "/api/submissions",
                {
                    "kind": "maintenance",
                    "practice_session_id": session["id"],
                    "lesson_id": "L00",
                    "path": "",
                    "command_results": "No command was needed for this fixture.",
                    "explanation": "Attempted from memory.",
                    "answers": incomplete,
                },
            )
        except HTTPError as error:
            self.assertEqual(error.code, 400)
            error.close()
        else:
            self.fail("partial maintenance answers must be rejected")

        status, submission = self.request_json(
            "/api/submissions",
            {
                "kind": "maintenance",
                "practice_session_id": session["id"],
                "lesson_id": "L00",
                "path": "",
                "command_results": "No command was needed for this fixture.",
                "explanation": "Attempted from memory.",
                "answers": answers,
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(submission["kind"], "maintenance")
        stored_session = load_from(self.test_data, "practice_sessions.json")[0]
        self.assertEqual(stored_session["status"], "pending")

    def test_stale_maintenance_submission_durably_supersedes_its_session(self):
        session = self.create_maintenance_session()
        state = load_from(self.test_data, "state.json")
        state["lesson_progress"]["L00"]["mastery_epoch"] = 2
        dojo_server.write_json("state.json", state)
        try:
            self.request_json(
                "/api/submissions",
                {
                    "kind": "maintenance",
                    "practice_session_id": session["id"],
                    "lesson_id": "L00",
                    "path": "",
                    "command_results": "Stale round.",
                    "explanation": "Stale round.",
                    "answers": self.maintenance_answers(session),
                },
            )
        except HTTPError as error:
            self.assertEqual(error.code, 400)
            error.close()
        else:
            self.fail("stale maintenance evidence must be rejected")
        stored = load_from(self.test_data, "practice_sessions.json")[0]
        self.assertEqual(stored["status"], "superseded")
        self.assertIn("superseded_at", stored)

    def test_correct_maintenance_evaluation_does_not_advance_or_consume_quota(self):
        session = self.create_maintenance_session()
        _, submission = self.request_json(
            "/api/submissions",
            {
                "kind": "maintenance",
                "practice_session_id": session["id"],
                "lesson_id": "L00",
                "path": "",
                "command_results": "All relevant checks passed.",
                "explanation": "Constructed without hints.",
                "answers": self.maintenance_answers(session),
            },
        )
        before = load_from(self.test_data, "state.json")
        evaluation = {
            "id": "evaluation-maintenance-correct",
            "kind": "maintenance",
            "submission_id": submission["id"],
            "practice_session_id": session["id"],
            "lesson_id": "L00",
            "question_results": [
                {"question_id": question_id, "result": "correct", "evidence": "Adequate evidence"}
                for question_id in submission["practice_question_ids"]
            ],
        }
        dojo_server.write_json("evaluations.json", [evaluation])
        dojo_admin.apply_maintenance_evaluation(evaluation["id"])
        after = load_from(self.test_data, "state.json")
        self.assertEqual(after["current_lesson_id"], before["current_lesson_id"])
        self.assertEqual(after["lesson_completion_events"], before["lesson_completion_events"])
        self.assertEqual(load_from(self.test_data, "practice_sessions.json")[0]["status"], "secure")
        dojo_admin.apply_maintenance_evaluation(evaluation["id"])
        replay = dict(evaluation)
        replay["id"] = "evaluation-maintenance-replay"
        replay.pop("applied_at", None)
        replay.pop("applied_outcome", None)
        stored_evaluations = load_from(self.test_data, "evaluations.json")
        stored_evaluations.append(replay)
        dojo_server.write_json("evaluations.json", stored_evaluations)
        with self.assertRaisesRegex(ValueError, "already been evaluated"):
            dojo_admin.apply_maintenance_evaluation(replay["id"])

    def test_incorrect_maintenance_evaluation_rolls_back_and_stale_epoch_does_not(self):
        session = self.create_maintenance_session()
        _, submission = self.request_json(
            "/api/submissions",
            {
                "kind": "maintenance",
                "practice_session_id": session["id"],
                "lesson_id": "L00",
                "path": "",
                "command_results": "A behavioral check failed.",
                "explanation": "The mistake is retained as evidence.",
                "answers": self.maintenance_answers(session),
            },
        )
        results = [
            {"question_id": question_id, "result": "correct", "evidence": "Correct"}
            for question_id in submission["practice_question_ids"]
        ]
        results[0]["result"] = "incorrect"
        evaluation = {
            "id": "evaluation-maintenance-wrong",
            "kind": "maintenance",
            "submission_id": submission["id"],
            "practice_session_id": session["id"],
            "lesson_id": "L00",
            "question_results": results,
        }
        dojo_server.write_json("evaluations.json", [evaluation])
        dojo_admin.apply_maintenance_evaluation(evaluation["id"])
        state = load_from(self.test_data, "state.json")
        self.assertEqual(state["current_lesson_id"], "L00")
        self.assertEqual(state["lesson_progress"]["L00"]["status"], "revalidation_required")

        self.setUp()
        newer_session = self.create_maintenance_session()
        _, newer_submission = self.request_json(
            "/api/submissions",
            {
                "kind": "maintenance",
                "practice_session_id": newer_session["id"],
                "lesson_id": "L00",
                "path": "",
                "command_results": "Recorded before revalidation.",
                "explanation": "Pending historical evidence.",
                "answers": self.maintenance_answers(newer_session),
            },
        )
        state = load_from(self.test_data, "state.json")
        state["lesson_progress"]["L00"]["mastery_epoch"] = 2
        dojo_server.write_json("state.json", state)
        stale_evaluation = {
            "id": "evaluation-maintenance-stale",
            "kind": "maintenance",
            "submission_id": newer_submission["id"],
            "practice_session_id": newer_session["id"],
            "lesson_id": "L00",
            "question_results": [
                {"question_id": question_id, "result": "incorrect", "evidence": "Old error"}
                for question_id in newer_submission["practice_question_ids"]
            ],
        }
        dojo_server.write_json("evaluations.json", [stale_evaluation])
        dojo_admin.apply_maintenance_evaluation(stale_evaluation["id"])
        unchanged = load_from(self.test_data, "state.json")
        self.assertEqual(unchanged["current_lesson_id"], "L01")
        self.assertEqual(unchanged["lesson_progress"]["L00"]["status"], "complete")
        self.assertEqual(load_from(self.test_data, "practice_sessions.json")[0]["status"], "superseded")

    def test_review_answer_is_hidden_then_scheduled(self):
        reviews = [{
            "id": "R-CARGO-001",
            "concept_id": "cargo-workflow",
            "concept_name": "Cargo workflow",
            "prompt": "Distinguish Cargo from rustc.",
            "expected_points": [
                "Cargo orchestrates package workflows.",
                "rustc compiles a crate.",
            ],
            "source_lesson_id": "L00",
            "stage": 0,
            "due_on": "2026-08-17",
            "last_reviewed_on": None,
            "active": True,
            "history": [],
        }]
        dojo_server.write_json("reviews.json", reviews)

        _, public = self.request_json("/api/reviews")
        self.assertNotIn("expected_points", public[0])
        status, attempt = self.request_json(
            "/api/review-attempts",
            {"review_id": "R-CARGO-001", "response": "Cargo drives builds; rustc is the compiler."},
        )
        self.assertEqual(status, 201)
        self.assertEqual(len(attempt["expected_points"]), 2)
        status, scheduled = self.request_json(
            f"/api/review-attempts/{attempt['attempt_id']}/rate",
            {"rating": "good"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(scheduled["stage"], 1)
        expected_due = next_review(0, "good", date.today())[1].isoformat()
        self.assertEqual(scheduled["due_on"], expected_due)

    def test_incorrect_review_triggers_state_rollback(self):
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "L02"
        state["lesson_progress"].update(
            {
                "L00": {"status": "complete", "attempts": 1, "best_score_percent": 90, "completed_on": "2026-08-01"},
                "L01": {"status": "complete", "attempts": 1, "best_score_percent": 85, "completed_on": "2026-08-02"},
            }
        )
        dojo_server.write_json("state.json", state)
        dojo_server.write_json(
            "reviews.json",
            [{
                "id": "R-L00-001",
                "concept_id": "cargo-workflow",
                "concept_name": "Cargo workflow",
                "prompt": "Explain Cargo and rustc.",
                "expected_points": ["Cargo orchestrates", "rustc compiles"],
                "source_lesson_id": "L00",
                "stage": 2,
                "due_on": date.today().isoformat(),
                "last_reviewed_on": None,
                "active": True,
                "history": [],
            }],
        )
        _, attempt = self.request_json(
            "/api/review-attempts",
            {"review_id": "R-L00-001", "response": "I could not recall it."},
        )
        _, result = self.request_json(
            f"/api/review-attempts/{attempt['attempt_id']}/rate",
            {"rating": "again"},
        )
        self.assertEqual(result["stage"], 0)
        self.assertEqual(result["rollback"]["source_lesson_id"], "L00")
        rolled_back = load_from(self.test_data, "state.json")
        self.assertEqual(rolled_back["current_lesson_id"], "L00")
        self.assertEqual(rolled_back["lesson_progress"]["L01"]["status"], "revalidation_required")

    def test_activity_calendar_counts_real_events(self):
        state = load_from(self.test_data, "state.json")
        payload = activity_payload(state, [], [], [])
        recorded_date = state["session_log"][-1]["date"]
        recorded_day = next(item for item in payload["days"] if item["date"] == recorded_date)
        self.assertGreaterEqual(recorded_day["count"], 1)
        self.assertGreaterEqual(payload["active_days"], 1)

    def test_protected_completion_requires_all_practice_and_advances_in_order(self):
        curriculum = load_from(self.test_data, "curriculum.json")
        lesson = next(item for phase in curriculum["phases"] for item in phase["lessons"] if item["id"] == "L00")
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        _, evaluation = self.store_mastery_evidence(
            lesson,
            "evaluation-L00",
            [],
            submitted_question_ids=required,
        )
        with self.assertRaisesRegex(ValueError, "unmastered practice"):
            dojo_admin.complete_lesson("L00", "evaluation-L00", "initial")

        evaluation["correct_practice_question_ids"] = required
        dojo_server.write_json("evaluations.json", [evaluation])
        dojo_admin.complete_lesson("L00", "evaluation-L00", "initial")
        state = load_from(self.test_data, "state.json")
        self.assertEqual(state["lesson_progress"]["L00"]["status"], "complete")
        self.assertEqual(state["current_lesson_id"], "L01")
        self.assertEqual(len(state["lesson_completion_events"]), 1)
        self.assertEqual(state["lesson_completion_events"][0]["submission_id"], "submission-evaluation-L00")

    def test_completion_rejects_a_broken_evaluation_submission_link(self):
        lesson = dojo_server.find_lesson(dojo_server.load_curriculum(), "L00")
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        submission, evaluation = self.store_mastery_evidence(lesson, "evaluation-link", required)
        submission["evaluation_id"] = "different-evaluation"
        dojo_server.write_json("submissions.json", [submission])
        dojo_server.write_json("evaluations.json", [evaluation])
        with self.assertRaisesRegex(ValueError, "exactly linked"):
            dojo_admin.complete_lesson("L00", evaluation["id"], "initial")

    def test_dependency_assignment_waits_for_concrete_versioned_fixtures(self):
        curriculum = dojo_server.load_curriculum()
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "D01"
        state["current_phase_id"] = "P2"
        for prior in dojo_server.all_lessons(curriculum):
            if prior["id"] == "D01":
                break
            state["lesson_progress"][prior["id"]] = {
                "status": "complete",
                "completed_on": "2026-08-01",
                "mastery_epoch": 1,
            }
        state["lesson_progress"]["D01"] = {"status": "available", "completed_on": None}
        dojo_server.write_json("state.json", state)
        _, blocked = self.request_json("/api/state")
        self.assertEqual(blocked["current_status"], "content_preparation_required")

        lesson = self.prepare_dependency_lesson("D01")
        bank = build_practice_bank(lesson)
        self.assertTrue(bank["categories"][0]["questions"][0]["prompt"].startswith("D01 concrete"))
        duplicate_fixture = json.loads(json.dumps(lesson))
        duplicate_fixture["practice_fixtures"]["coding"][0] = duplicate_fixture["practice_fixtures"]["conceptual"][0]
        self.assertFalse(dependency_practice_ready(duplicate_fixture))
        stale_fixture = json.loads(json.dumps(lesson))
        stale_fixture["practice_fixture_context"]["prepared_on"] = "2020-01-01"
        self.assertFalse(dependency_practice_ready(stale_fixture))
        future_fixture = json.loads(json.dumps(lesson))
        future_fixture["practice_fixture_context"]["prepared_on"] = "2999-01-01"
        self.assertFalse(dependency_practice_ready(future_fixture))
        _, ready = self.request_json("/api/state")
        self.assertEqual(ready["current_status"], "available")

    def test_prompt_content_change_invalidates_old_mastery_credit(self):
        lesson = self.prepare_dependency_lesson("D01")
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        _, evaluation = self.store_mastery_evidence(lesson, "evaluation-D01-snapshot", required)
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "D01"
        state["current_phase_id"] = "P2"
        for prior in dojo_server.all_lessons(dojo_server.load_curriculum()):
            if prior["id"] == "D01":
                break
            state["lesson_progress"][prior["id"]] = {
                "status": "complete",
                "completed_on": "2026-08-01",
                "mastery_epoch": 1,
            }
        state["lesson_progress"]["D01"] = {"status": "available", "completed_on": None}
        dojo_server.write_json("state.json", state)

        extension = load_from(self.test_data, "dependency_lessons.json")
        stored_lesson = next(
            insertion["lesson"]
            for insertion in extension["insertions"]
            if insertion["lesson"]["id"] == "D01"
        )
        stored_lesson["practice_fixtures"]["conceptual"][0] += " Changed meaning."
        dojo_server.write_json("dependency_lessons.json", extension)
        with self.assertRaisesRegex(ValueError, "immutable prompt snapshots"):
            dojo_admin.complete_lesson("D01", evaluation["id"], "initial")

    def test_dependency_context_change_invalidates_old_mastery_credit(self):
        lesson = self.prepare_dependency_lesson("D01")
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        _, evaluation = self.store_mastery_evidence(lesson, "evaluation-D01-context", required)
        curriculum = dojo_server.load_curriculum()
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "D01"
        state["current_phase_id"] = "P2"
        for prior in dojo_server.all_lessons(curriculum):
            if prior["id"] == "D01":
                break
            state["lesson_progress"][prior["id"]] = {
                "status": "complete",
                "completed_on": "2026-08-01",
                "mastery_epoch": 1,
            }
        state["lesson_progress"]["D01"] = {"status": "available", "completed_on": None}
        dojo_server.write_json("state.json", state)

        extension = load_from(self.test_data, "dependency_lessons.json")
        stored_lesson = next(
            insertion["lesson"]
            for insertion in extension["insertions"]
            if insertion["lesson"]["id"] == "D01"
        )
        stored_lesson["practice_fixture_context"]["dependency_versions"] = "different-test-lockfile"
        dojo_server.write_json("dependency_lessons.json", extension)
        with self.assertRaisesRegex(ValueError, "immutable prompt snapshots"):
            dojo_admin.complete_lesson("D01", evaluation["id"], "initial")

    def test_unprepared_dependency_revalidation_is_visibly_blocked(self):
        curriculum = dojo_server.load_curriculum()
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "D01"
        state["current_phase_id"] = "P2"
        for prior in dojo_server.all_lessons(curriculum):
            if prior["id"] == "D01":
                break
            state["lesson_progress"][prior["id"]] = {
                "status": "complete",
                "completed_on": "2026-08-01",
                "mastery_epoch": 1,
            }
        state["lesson_progress"]["D01"] = {
            "status": "revalidation_required",
            "completed_on": "2026-08-02",
            "mastery_epoch": 1,
        }
        dojo_server.write_json("state.json", state)
        _, blocked = self.request_json("/api/state")
        self.assertEqual(blocked["current_status"], "revalidation_preparation_required")
        self.assertEqual(blocked["lesson_progress"]["D01"]["status"], "revalidation_preparation_required")

        self.prepare_dependency_lesson("D01")
        _, ready = self.request_json("/api/state")
        self.assertEqual(ready["current_status"], "revalidation_required")

    def test_completion_rejects_unmet_prerequisites_and_maintenance_credits(self):
        lesson = self.prepare_dependency_lesson("D01")
        curriculum = dojo_server.load_curriculum()
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "D01"
        state["current_phase_id"] = "P2"
        state["lesson_progress"]["D01"] = {
            "status": "available",
            "attempts": 0,
            "best_score_percent": None,
            "completed_on": None,
        }
        dojo_server.write_json("state.json", state)
        evaluation = {
            "id": "evaluation-D01-maintenance",
            "kind": "maintenance",
            "lesson_id": "D01",
            "outcome": "pass",
            "correct_practice_question_ids": required,
        }
        dojo_server.write_json("evaluations.json", [evaluation])
        with self.assertRaisesRegex(ValueError, "not the current assigned lesson"):
            dojo_admin.complete_lesson("D01", evaluation["id"], "initial")
        migrated = load_from(self.test_data, "state.json")
        self.assertEqual(migrated["current_lesson_id"], "L00")

        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "D01"
        state["current_phase_id"] = "P2"
        for prior in dojo_server.all_lessons(curriculum):
            if prior["id"] == "D01":
                break
            state["lesson_progress"][prior["id"]] = {
                "status": "complete",
                "completed_on": "2026-08-01",
                "mastery_epoch": 1,
            }
        state["lesson_progress"]["D01"] = {"status": "available", "completed_on": None}
        dojo_server.write_json("state.json", state)
        with self.assertRaisesRegex(ValueError, "maintenance-practice"):
            dojo_admin.complete_lesson("D01", evaluation["id"], "initial")

    def test_advancement_skips_already_completed_legacy_lessons(self):
        lesson = self.prepare_dependency_lesson("D01")
        curriculum = dojo_server.load_curriculum()
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "D01"
        state["current_phase_id"] = "P2"
        for prior in dojo_server.all_lessons(curriculum):
            if prior["id"] == "D01":
                break
            state["lesson_progress"][prior["id"]] = {
                "status": "complete",
                "completed_on": "2026-08-01",
                "mastery_epoch": 1,
            }
        state["lesson_progress"].update({
            "D01": {"status": "available", "completed_on": None},
            "L11": {"status": "complete", "completed_on": "2026-08-02", "mastery_epoch": 1},
        })
        dojo_server.write_json("state.json", state)
        _, evaluation = self.store_mastery_evidence(lesson, "evaluation-D01-pass", required)
        dojo_admin.complete_lesson("D01", evaluation["id"], "initial")
        advanced = load_from(self.test_data, "state.json")
        self.assertEqual(advanced["current_lesson_id"], "D02")

    def test_revalidation_requires_fresh_evidence_for_the_next_mastery_epoch(self):
        curriculum = dojo_server.load_curriculum()
        lesson = dojo_server.find_lesson(curriculum, "L00")
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = "L00"
        state["current_phase_id"] = "P0"
        state["current_status"] = "revalidation_required"
        state["lesson_progress"]["L00"] = {
            "status": "revalidation_required",
            "completed_on": "2026-08-01",
            "mastery_epoch": 1,
        }
        dojo_server.write_json("state.json", state)
        old_evaluation = {
            "id": "evaluation-L00-old",
            "kind": "lesson_mastery",
            "lesson_id": "L00",
            "exercise_id": "L00-E1",
            "outcome": "pass",
            "mastery_epoch": 1,
            "correct_practice_question_ids": required,
        }
        dojo_server.write_json("evaluations.json", [old_evaluation])
        with self.assertRaisesRegex(ValueError, "older mastery epoch"):
            dojo_admin.complete_lesson("L00", old_evaluation["id"], "revalidation")

        new_evaluation = dict(old_evaluation)
        new_evaluation["id"] = "evaluation-L00-revalidated"
        new_evaluation["mastery_epoch"] = 2
        new_evaluation["submission_id"] = "submission-L00-revalidated"
        dojo_server.write_json(
            "submissions.json",
            [{
                "id": "submission-L00-revalidated",
                "kind": "lesson_mastery",
                "lesson_id": "L00",
                "exercise_id": "L00-E1",
                "mastery_epoch": 2,
                "practice_question_ids": required,
                "practice_question_snapshots": dojo_server.practice_question_snapshots(lesson, required),
                "status": "evaluated",
                "evaluation_id": "evaluation-L00-revalidated",
            }],
        )
        dojo_server.write_json("evaluations.json", [old_evaluation, new_evaluation])
        dojo_admin.complete_lesson("L00", new_evaluation["id"], "revalidation")
        revalidated = load_from(self.test_data, "state.json")
        self.assertEqual(revalidated["lesson_progress"]["L00"]["mastery_epoch"], 2)

    def test_completed_final_lesson_cannot_be_completed_again_as_initial(self):
        curriculum = dojo_server.load_curriculum()
        lessons = dojo_server.all_lessons(curriculum)
        lesson = lessons[-1]
        self.assertEqual(lesson["id"], "L35")
        required = [
            question["id"]
            for category in build_practice_bank(lesson)["categories"]
            for question in category["questions"]
        ]
        state = load_from(self.test_data, "state.json")
        state["current_lesson_id"] = lesson["id"]
        state["current_phase_id"] = "P6"
        state["lesson_progress"] = {
            prior["id"]: {
                "status": "complete",
                "completed_on": "2026-08-01",
                "mastery_epoch": 1,
            }
            for prior in lessons[:-1]
        }
        state["lesson_progress"][lesson["id"]] = {"status": "available", "completed_on": None}
        state["lesson_completion_events"] = []
        dojo_server.write_json("state.json", state)
        first_submission, first_evaluation = self.store_mastery_evidence(
            lesson,
            "evaluation-L35-first",
            required,
        )
        dojo_admin.complete_lesson(lesson["id"], first_evaluation["id"], "initial")
        completed = load_from(self.test_data, "state.json")
        self.assertEqual(completed["current_status"], "curriculum_complete")

        second_submission = dict(first_submission)
        second_submission["id"] = "submission-evaluation-L35-second"
        second_submission["mastery_epoch"] = 2
        second_submission["evaluation_id"] = "evaluation-L35-second"
        second_evaluation = dict(first_evaluation)
        second_evaluation["id"] = "evaluation-L35-second"
        second_evaluation["submission_id"] = second_submission["id"]
        second_evaluation["mastery_epoch"] = 2
        dojo_server.write_json("submissions.json", [first_submission, second_submission])
        dojo_server.write_json("evaluations.json", [first_evaluation, second_evaluation])
        with self.assertRaisesRegex(ValueError, "cannot be completed"):
            dojo_admin.complete_lesson(lesson["id"], second_evaluation["id"], "initial")


def load_from(directory: Path, name: str):
    with (directory / name).open(encoding="utf-8") as source:
        return json.load(source)


if __name__ == "__main__":
    unittest.main()
