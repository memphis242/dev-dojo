from __future__ import annotations

import datetime as dt
import json
import shutil
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from dojo_platform.core import CATEGORIES
from dojo_platform.server import DojoHTTPServer, MAX_BODY_BYTES
from dojo_platform.service import DojoService


ROOT = Path(__file__).resolve().parents[1]


def lessons(service: DojoService) -> list[dict]:
    return [lesson for phase in service.bootstrap()["curriculum"]["phases"] for lesson in phase["lessons"]]


class WebContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        self.dojo_root = Path(self.temp.name) / "linux-sysadmin"
        shutil.copytree(ROOT / "linux-sysadmin", self.dojo_root)
        self.service = DojoService(self.dojo_root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def first_lesson(self) -> dict:
        return lessons(self.service)[0]

    def question_ids(self, lesson: dict) -> list[str]:
        return [
            question["id"]
            for category in self.service.practice(lesson["id"])["categories"]
            for question in category["questions"]
        ]

    def complete_first_lesson(self) -> dict:
        lesson = self.first_lesson()
        ids = self.question_ids(lesson)
        submission = self.service.create_submission(
            {
                "lesson_id": lesson["id"],
                "exercise_id": lesson["exercises"][0]["id"],
                "practice_question_ids": ids,
                "answers": {question_id: "evidence" for question_id in ids},
                "path": "artifacts/result.txt",
                "command_results": "checks passed",
                "explanation": "Operational evidence and transfer are recorded.",
            }
        )
        dimensions = {item["id"]: 4 for item in self.service.bootstrap()["curriculum"]["grading"]["dimensions"]}
        evaluation = self.service.record_evaluation(
            {
                "lesson_id": lesson["id"],
                "exercise_id": lesson["exercises"][0]["id"],
                "submission_id": submission["id"],
                "score_percent": 100,
                "checks_passed": True,
                "critical_misconception": False,
                "correct_practice_question_ids": ids,
                "dimension_scores": dimensions,
                "private_notes": "trainer-only note",
            }
        )
        self.service.complete_lesson(lesson["id"], evaluation["id"], "initial")
        return lesson

    def test_bootstrap_includes_capstone_and_redacts_private_fields(self):
        lesson = self.complete_first_lesson()
        session = self.service.create_maintenance({"lesson_id": lesson["id"], "questions_per_category": 1})

        payload = self.service.bootstrap()
        serialized = json.dumps(payload)
        self.assertEqual(self.service.store.read("capstone.json")["title"], payload["capstone"]["title"])
        preparations = [
            lesson.get("preparation", {})
            for phase in payload["curriculum"]["phases"]
            for lesson in phase["lessons"]
        ]
        self.assertTrue(all("context" not in preparation for preparation in preparations))
        self.assertNotIn("expected_evidence", serialized)
        self.assertNotIn("expected_points", serialized)
        self.assertNotIn("private_notes", serialized)
        self.assertNotIn("trainer-only note", serialized)
        self.assertNotIn("expected_evidence", json.dumps(session))

    def test_stale_current_version_sensitive_lesson_is_blocked_without_get_mutation(self):
        curriculum_path = self.dojo_root / "data" / "curriculum.json"
        state_path = self.dojo_root / "data" / "state.json"
        curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        lesson = next(item for item in lessons(self.service) if item["version_sensitive"])
        stored_lesson = next(item for phase in curriculum["phases"] for item in phase["lessons"] if item["id"] == lesson["id"])
        stored_lesson["preparation"]["prepared_on"] = (dt.date.today() - dt.timedelta(days=91)).isoformat()
        state["current_lesson_id"] = lesson["id"]
        state["lesson_progress"][lesson["id"]]["status"] = "available"
        curriculum_path.write_text(json.dumps(curriculum), encoding="utf-8")
        state_path.write_text(json.dumps(state), encoding="utf-8")
        before = {path: path.read_bytes() for path in (curriculum_path, state_path)}

        payload = self.service.bootstrap()

        self.assertEqual("content_preparation_required", payload["state"]["current_status"])
        self.assertEqual("content_preparation_required", payload["state"]["lesson_progress"][lesson["id"]]["status"])
        self.assertEqual(lesson["id"], payload["current_lesson"]["id"])
        self.assertEqual(before, {path: path.read_bytes() for path in before})

    def test_maintenance_questions_are_fresh_categorized_and_public(self):
        lesson = self.complete_first_lesson()
        original = self.service.practice(lesson["id"])
        original_prompts = {question["prompt"] for category in original["categories"] for question in category["questions"]}
        session = self.service.create_maintenance({"lesson_id": lesson["id"], "questions_per_category": 1})

        questions = [question for category in session["categories"] for question in category["questions"]]
        self.assertEqual(len(CATEGORIES), len(questions))
        self.assertEqual({category[0] for category in CATEGORIES}, {question["category"] for question in questions})
        self.assertTrue(all(question["id"].startswith(f"{lesson['id']}-XP-") for question in questions))
        self.assertTrue(all(question["prompt"] not in original_prompts for question in questions))
        self.assertNotIn("expected_evidence", json.dumps(session))
        public = self.service.maintenance_payload()["active_sessions"][0]
        self.assertNotIn("expected_evidence", json.dumps(public))
        self.assertTrue(all("expected_evidence" not in question for category in public["categories"] for question in category["questions"]))

    def test_http_server_is_loopback_only_and_json_posts_are_bounded(self):
        with self.assertRaises(ValueError):
            DojoHTTPServer(("0.0.0.0", 0), self.dojo_root)

        server = DojoHTTPServer(("127.0.0.1", 0), self.dojo_root)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"

        def post(headers: dict[str, str], body: bytes) -> urllib.error.HTTPError | None:
            request = urllib.request.Request(base + "/api/maintenance", data=body, headers=headers, method="POST")
            try:
                urllib.request.urlopen(request)
            except urllib.error.HTTPError as error:
                return error
            return None

        try:
            missing_type = post({"Content-Length": "2"}, b"{}")
            self.assertIsNotNone(missing_type)
            self.assertEqual(400, missing_type.code)
            missing_type.close()
            oversized = post({"Content-Type": "application/json", "Content-Length": str(MAX_BODY_BYTES + 1)}, b"{}")
            self.assertIsNotNone(oversized)
            self.assertEqual(400, oversized.code)
            oversized.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_static_app_declares_safe_views_and_exact_maintenance_submission_contract(self):
        source = (ROOT / "dojo_platform" / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn(".flat(Infinity)", source)
        for view in ("dashboard", "lesson", "curriculum", "reviews", "maintenance", "submissions", "progress", "calendar", "evaluations", "capstone"):
            self.assertIn(view, source)
        for unsafe_sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(unsafe_sink, source)
        self.assertIn('practice_question_ids: questions.map((question) => question.id)', source)
        self.assertIn('command_results: data.get("command_results")', source)
        self.assertIn('explanation: data.get("explanation")', source)
        self.assertIn('Object.fromEntries(questions.map((question) => [question.id, data.get(`answer-${question.id}`)]))', source)

    def test_one_shared_stylesheet_serves_every_dojo(self):
        shared = ROOT / "web_shared" / "styles.css"
        self.assertTrue(shared.is_file(), "the shared dark theme must exist")
        for forked in (ROOT / "dojo_platform" / "web" / "styles.css", ROOT / "rust" / "web" / "styles.css"):
            self.assertFalse(forked.exists(), f"{forked} would fork the shared theme")

        server = DojoHTTPServer(("127.0.0.1", 0), self.dojo_root)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/styles.css") as response:
                self.assertEqual(shared.read_bytes(), response.read())
            for traversal in ("/../web_shared/styles.css", "/%2e%2e/AGENTS.md"):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(base + traversal)
                self.assertEqual(404, caught.exception.code)
                caught.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_learner_pages_declare_the_shared_shell(self):
        for page in (ROOT / "dojo_platform" / "web" / "index.html", ROOT / "rust" / "web" / "index.html"):
            markup = page.read_text(encoding="utf-8")
            with self.subTest(page=page.name):
                self.assertIn('href="/styles.css"', markup)
                for marker in ('class="shell"', 'class="sidebar"', 'class="topbar"', 'skip-link'):
                    self.assertIn(marker, markup)
                self.assertNotIn("<style", markup)


if __name__ == "__main__":
    unittest.main()
