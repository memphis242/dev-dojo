from __future__ import annotations

import datetime as dt
import shutil
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dojo_platform.core import CATEGORIES
from dojo_platform.service import DojoService


ROOT = Path(__file__).resolve().parents[1]


class ServiceConcurrencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        self.dojo_root = Path(self.temp.name) / "linux-sysadmin"
        shutil.copytree(ROOT / "linux-sysadmin", self.dojo_root)
        self.service = DojoService(self.dojo_root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def context(self, lesson: dict, version: str) -> dict:
        count = 10 if lesson["practice_intensity"] == "high" else 4
        return {
            "tool_versions": {"fixture-tool": version},
            "fixtures": {category: [f"{version}-{category}-{n}" for n in range(count)] for category, _, _ in CATEGORIES},
            "platform": "test platform",
            "provenance": "local synthetic fixture",
        }

    def complete_current(self, clock: object) -> None:
        lesson = self.service.bootstrap()["current_lesson"]
        questions = [q["id"] for c in self.service.practice(lesson["id"])["categories"] for q in c["questions"]]
        submission = self.service.create_submission({
            "lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"],
            "practice_question_ids": questions, "answers": {q: "evidence" for q in questions},
            "path": "artifacts/result.txt", "command_results": "checks passed", "explanation": "evidence",
        })
        dimensions = [d["id"] for d in self.service.bootstrap()["curriculum"]["grading"]["dimensions"]]
        evaluation = self.service.record_evaluation({
            "lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"],
            "submission_id": submission["id"], "score_percent": 100, "checks_passed": True,
            "critical_misconception": False, "correct_practice_question_ids": questions,
            "dimension_scores": {d: 4 for d in dimensions},
        })
        self.service.complete_lesson(lesson["id"], evaluation["id"], "initial")
        clock.current += dt.timedelta(days=1)

    def test_preparation_refresh_cannot_race_stale_evaluation(self) -> None:
        clock = type("Clock", (), {"current": dt.date.today()})()
        with patch("dojo_platform.service.date", new=type("ClockDate", (), {"today": lambda: clock.current})):
            for _ in range(4):
                self.complete_current(clock)
            lesson = self.service.bootstrap()["current_lesson"]
            self.service.prepare_lesson(lesson["id"], self.context(lesson, "v1"))
            questions = [q["id"] for c in self.service.practice(lesson["id"])["categories"] for q in c["questions"]]
            submission = self.service.create_submission({
                "lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"],
                "practice_question_ids": questions, "answers": {q: "evidence" for q in questions},
                "path": "artifacts/result.txt", "command_results": "checks passed", "explanation": "evidence",
            })
            dimensions = [d["id"] for d in self.service.bootstrap()["curriculum"]["grading"]["dimensions"]]
            body = {
                "lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"],
                "submission_id": submission["id"], "score_percent": 100, "checks_passed": True,
                "critical_misconception": False, "correct_practice_question_ids": questions,
                "dimension_scores": {d: 4 for d in dimensions},
            }
            evaluation_started = threading.Event()
            refresh_finished = threading.Event()
            original_transaction = self.service.store.transaction

            @contextmanager
            def gated_transaction(*names: str):
                if "evaluations.json" in names and "curriculum.json" in names:
                    evaluation_started.set()
                    self.assertTrue(refresh_finished.wait(timeout=5))
                with original_transaction(*names) as records:
                    yield records

            self.service.store.transaction = gated_transaction  # type: ignore[method-assign]
            result: list[BaseException] = []

            def evaluate() -> None:
                try:
                    self.service.record_evaluation(body)
                except BaseException as error:
                    result.append(error)

            thread = threading.Thread(target=evaluate)
            thread.start()
            self.assertTrue(evaluation_started.wait(timeout=5))
            self.service.prepare_lesson(lesson["id"], self.context(lesson, "v2"))
            refresh_finished.set()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(1, len(result))
            self.assertIsInstance(result[0], ValueError)
            self.assertIn("stale", str(result[0]))

    def test_service_preserves_transaction_nesting_guards(self) -> None:
        with self.service.store.transaction("state.json"):
            with self.assertRaisesRegex(RuntimeError, "read inside"):
                self.service.store.read("state.json")
            with self.assertRaisesRegex(RuntimeError, "nested write"):
                self.service.rollback("L00", "nested")


if __name__ == "__main__":
    unittest.main()
