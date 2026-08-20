from __future__ import annotations

import copy
import datetime as dt
import json
import re
import shutil
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dojo_platform.core import CATEGORIES, context_digest, prompt_digest, validate_relative_path
from dojo_platform.server import DojoHTTPServer
from dojo_platform.service import DojoService

ROOT = Path(__file__).resolve().parents[1]
DOJO_NAMES = ("linux-sysadmin", "networking", "containerization", "databases", "continuous-deployment", "infra-as-code", "distributed-infra", "ml-ops", "security-engineering", "deployment-operations")
LEDGERS = ("reviews.json", "review_attempts.json", "submissions.json", "evaluations.json", "practice_sessions.json")


def lessons(curriculum):
    return [lesson for phase in curriculum["phases"] for lesson in phase["lessons"]]


class DeploymentDojoTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.roots = {}
        for name in DOJO_NAMES:
            target = Path(self.temp.name) / name
            shutil.copytree(ROOT / name, target)
            self.roots[name] = target

    def tearDown(self):
        self.temp.cleanup()

    def service(self, name="linux-sysadmin"):
        return DojoService(self.roots[name])

    def fresh_service(self, name="linux-sysadmin", suffix="fresh"):
        target = Path(self.temp.name) / f"{name}-{suffix}"
        shutil.copytree(ROOT / name, target)
        return DojoService(target)

    def lesson(self, service, index=0):
        return lessons(service.bootstrap()["curriculum"])[index]

    def question_map(self, service, lesson):
        return {q["id"]: q for c in service.practice(lesson["id"])["categories"] for q in c["questions"]}

    def submission(self, service, lesson, ids=None, kind="lesson_mastery", session=None):
        questions = self.question_map(service, lesson)
        selected = list(ids or questions)
        payload = {"lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"], "practice_question_ids": selected, "answers": {item: "evidence" for item in selected}, "path": "artifacts/result.txt", "command_results": "checks passed", "explanation": "The evidence explains behavior, failure handling, and transfer."}
        if kind == "maintenance":
            payload.update({"kind": kind, "practice_session_id": session["id"]})
        return service.create_submission(payload)

    def evaluation(self, service, lesson, submission, ids=None, **overrides):
        selected = ids or [item["id"] for item in submission.get("practice_question_snapshots", [])]
        dimension_ids = [
            item["id"]
            for item in service.bootstrap()["curriculum"]["grading"]["dimensions"]
        ]
        payload = {"lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"], "submission_id": submission["id"], "score_percent": 100, "checks_passed": True, "critical_misconception": False, "correct_practice_question_ids": selected, "dimension_scores": {item: 4 for item in dimension_ids}, "private_notes": "trainer-only note"}
        payload.update(overrides)
        return service.record_evaluation(payload)

    def complete(self, service, index=0, mode="initial"):
        lesson = self.lesson(service, index)
        submission = self.submission(service, lesson)
        evaluation = self.evaluation(service, lesson, submission)
        return service.complete_lesson(lesson["id"], evaluation["id"], mode)

    def complete_first(self, service):
        self.complete(service)
        return self.lesson(service)

    def preparation_context(self, lesson, version="current"):
        count = 10 if lesson["practice_intensity"] == "high" else 4
        return {"tool_versions": {"fixture-tool": version}, "fixtures": {category: [f"{version}-{category}-{n}" for n in range(count)] for category, _, _ in CATEGORIES}, "platform": "test platform", "provenance": "local synthetic fixture"}


class CurriculumContractTests(DeploymentDojoTestCase):
    def test_all_ten_curricula_have_clean_ledgers_and_practice_depth(self):
        for name in DOJO_NAMES:
            with self.subTest(dojo=name):
                service = self.service(name)
                boot = service.bootstrap()
                curriculum, state = boot["curriculum"], boot["state"]
                ordered = lessons(curriculum)
                self.assertEqual(1, curriculum["schema_version"])
                self.assertTrue(ordered)
                self.assertEqual(len(ordered), len({x["id"] for x in ordered}))
                self.assertEqual([], ordered[0]["prerequisites"])
                self.assertEqual("available", state["lesson_progress"][ordered[0]["id"]]["status"])
                self.assertEqual(0, sum(x.get("mastery_epoch", 0) for x in state["lesson_progress"].values()))
                for prior, current in zip(ordered, ordered[1:]):
                    self.assertIn(prior["id"], current["prerequisites"])
                for ledger in LEDGERS:
                    value = json.loads((self.roots[name] / "data" / ledger).read_text())
                    self.assertEqual(1, value["schema_version"])
                    self.assertEqual(name, value["dojo_id"])
                    self.assertEqual([], value["items"])
                for lesson in ordered:
                    bank = service.practice(lesson["id"])
                    per_category = 10 if lesson["practice_intensity"] == "high" else 4
                    self.assertEqual(per_category * 6, bank["total_questions"])
                    self.assertEqual({x[0] for x in CATEGORIES}, {x["id"] for x in bank["categories"]})
                    self.assertTrue(all(len(x["questions"]) == per_category for x in bank["categories"]))

    def test_first_lesson_is_concrete_and_grading_has_five_dimensions(self):
        for name in DOJO_NAMES:
            with self.subTest(dojo=name):
                boot = self.service(name).bootstrap()
                first = lessons(boot["curriculum"])[0]
                self.assertTrue(first["teaching"])
                self.assertTrue(first["exercises"])
                self.assertTrue(first["required_checks"])
                self.assertEqual(5, len(boot["curriculum"]["grading"]["dimensions"]))

    def test_practice_categories_are_not_label_substitutions(self):
        removable = {
            "conceptual",
            "implementation",
            "behavior_debug",
            "behavior debug",
            "execution_repair",
            "execution repair",
            "static_analysis",
            "static analysis",
            "application",
        }

        def semantic_signature(prompt):
            value = prompt if isinstance(prompt, str) else prompt["prompt"]
            normalized = value.casefold()
            for label in removable:
                normalized = normalized.replace(label, " ")
            normalized = re.sub(r"\b(prompt|exercise|evidence|scenario|variation)\b", " ", normalized)
            normalized = re.sub(r"\d+", " ", normalized)
            return " ".join(normalized.split())

        for name in DOJO_NAMES:
            curriculum = self.service(name).bootstrap()["curriculum"]
            for lesson in lessons(curriculum):
                count = 10 if lesson["practice_intensity"] == "high" else 4
                for category, _, _ in CATEGORIES:
                    self.assertEqual(
                        count,
                        len(lesson["practice_prompts"][category]),
                        f"{name} {lesson['id']} {category} prompt count",
                    )
                for index in range(count):
                    signatures = {
                        semantic_signature(lesson["practice_prompts"][category][index])
                        for category, _, _ in CATEGORIES
                    }
                    self.assertEqual(
                        len(CATEGORIES),
                        len(signatures),
                        f"{name} {lesson['id']} prompt {index + 1} clones categories",
                    )

    def test_capstone_subsystems_have_distinct_evidence_contracts(self):
        for name in DOJO_NAMES:
            boot = self.service(name).bootstrap()
            phase_ids = {phase["id"] for phase in boot["curriculum"]["phases"]}
            subsystems = boot["capstone"]["subsystems"]
            self.assertTrue(
                all(isinstance(item.get("evidence"), str) for item in subsystems),
                f"{name} capstone evidence must be text",
            )
            evidence = [item["evidence"].strip() for item in subsystems]
            self.assertTrue(all(item["phase_id"] in phase_ids for item in subsystems))
            self.assertTrue(all(len(item) >= 100 for item in evidence), name)
            self.assertEqual(len(evidence), len({item.casefold() for item in evidence}), name)
            for lesson in lessons(boot["curriculum"]):
                self.assertEqual(
                    len(lesson["topics"]),
                    len(set(lesson["topics"])),
                    f"{name} {lesson['id']} has duplicate topics",
                )

    def test_preparation_required_digest_and_stale_context_are_rejected(self):
        service = self.service("networking")
        ordered = lessons(service.bootstrap()["curriculum"])
        lesson = next(x for x in ordered if x["version_sensitive"])
        target_index = ordered.index(lesson)
        with self.assertRaises(ValueError):
            service.prepare_lesson(lesson["id"], self.preparation_context(lesson))
        current_day = [dt.date.today()]

        class ClockDate:
            @classmethod
            def today(cls):
                return current_day[0]

        with patch("dojo_platform.service.date", new=ClockDate):
            for index in range(target_index):
                self.complete(service, index)
                current_day[0] += dt.timedelta(days=7)
            lesson = self.lesson(service, target_index)
            self.assertEqual(lesson["id"], service.bootstrap()["state"]["current_lesson_id"])
        self.assertEqual("required", lesson["preparation"]["status"])
        with self.assertRaises(ValueError):
            self.submission(service, lesson)
        context = self.preparation_context(lesson)
        prepared = service.prepare_lesson(lesson["id"], context)
        self.assertEqual(context_digest(context), prepared["context_digest"])
        stale_path = self.roots["networking"] / "data/curriculum.json"
        stale = json.loads(stale_path.read_text())
        stale_lesson = next(x for x in lessons(stale) if x["id"] == lesson["id"])
        stale_lesson["preparation"]["prepared_on"] = (dt.date.today() - dt.timedelta(days=91)).isoformat()
        stale_path.write_text(json.dumps(stale))
        with self.assertRaises(ValueError):
            self.submission(service, stale_lesson)


class EvidenceProgressionReviewTests(DeploymentDojoTestCase):
    def test_snapshots_context_prompt_digests_and_redacts_private_content(self):
        service = self.service()
        lesson = self.lesson(service)
        result = self.submission(service, lesson)
        for snapshot in result["practice_question_snapshots"]:
            self.assertEqual(prompt_digest(snapshot["id"], snapshot["prompt"]), snapshot["digest"])
        self.assertNotIn("expected_evidence", json.dumps(service.bootstrap()))
        self.assertNotIn("private", json.dumps(result))
        ids = list(self.question_map(service, lesson))
        secret = service.create_submission({"lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"], "practice_question_ids": ids, "answers": {item: "token: ghp_123456789012345678901234567890123456" for item in ids}, "path": "artifacts/secret.txt", "command_results": "password: hunter2", "explanation": "Bearer abcdefghijklmnop"})
        self.assertTrue(secret["redaction"]["applied"])
        self.assertNotIn("hunter2", json.dumps(secret))
        self.assertNotIn("abcdefghijklmnop", json.dumps(secret))
        with self.assertRaises(ValueError):
            validate_relative_path("../secret")
        with self.assertRaises(ValueError):
            service.create_submission({"lesson_id": lesson["id"], "exercise_id": lesson["exercises"][0]["id"], "answers": {}, "path": "../secret"})

    def test_accumulated_retry_coverage_ownership_and_all_completion_gates(self):
        service = self.service()
        lesson = self.lesson(service)
        ids = list(self.question_map(service, lesson))
        first = self.submission(service, lesson, ids[:len(ids) // 2])
        self.evaluation(service, lesson, first, ids[:len(ids) // 2], score_percent=50)
        second = self.submission(service, lesson, ids[len(ids) // 2:])
        good = self.evaluation(service, lesson, second, ids[len(ids) // 2:])
        service.complete_lesson(lesson["id"], good["id"], "initial")
        self.assertEqual(5, len(service.store.read("evaluations.json")["items"][-1]["dimension_scores"]))
        for index, overrides in enumerate(
            ({"score_percent": 69}, {"checks_passed": False}, {"critical_misconception": True}),
            1,
        ):
            isolated = self.fresh_service(suffix=str(index))
            l = self.lesson(isolated)
            s = self.submission(isolated, l)
            e = self.evaluation(isolated, l, s, **overrides)
            with self.assertRaises(ValueError):
                isolated.complete_lesson(l["id"], e["id"], "initial")

    def test_protected_assignment_pacing_review_seed_and_ordered_rollback(self):
        service = self.service()
        self.complete(service, 0)
        state = service.bootstrap()["state"]
        self.assertEqual("available", state["lesson_progress"][self.lesson(service, 1)["id"]]["status"])
        review = service.store.read("reviews.json")["items"][0]
        self.assertEqual(0, review["stage"])
        self.assertEqual((dt.date.today() + dt.timedelta(days=1)).isoformat(), review["due_on"])
        with self.assertRaises(ValueError):
            self.complete(service, 2)
        self.complete(service, 1)
        events = service.store.read("state.json")["lesson_completion_events"]
        result = service.rollback(self.lesson(service, 0)["id"], "review-failure")
        self.assertEqual(events, service.store.read("state.json")["lesson_completion_events"])
        self.assertEqual([self.lesson(service, 0)["id"], self.lesson(service, 1)["id"]], result["impacted_lesson_ids"])
        self.assertEqual("revalidation_required", service.store.read("state.json")["lesson_progress"][self.lesson(service, 0)["id"]]["status"])
        retry_submission = self.submission(service, self.lesson(service, 0))
        retry_evaluation = self.evaluation(service, self.lesson(service, 0), retry_submission)
        with self.assertRaises(ValueError):
            service.complete_lesson(self.lesson(service, 0)["id"], retry_evaluation["id"], "revalidation")

    def test_review_expected_evidence_is_private_and_incorrect_review_rolls_back(self):
        service = self.service()
        self.complete(service, 0)
        review = service.store.read("reviews.json")["items"][0]
        attempt = service.create_review_attempt({"review_id": review["id"], "response": "recall"})
        self.assertNotIn("expected_points", json.dumps(attempt))
        rated = service.rate_review_attempt(attempt["id"], {"rating": "again", "correct": False})
        self.assertEqual(0, rated["stage"])
        self.assertEqual("revalidation_required", service.store.read("state.json")["lesson_progress"][self.lesson(service, 0)["id"]]["status"])


class MaintenanceAndHTTPTests(DeploymentDojoTestCase):
    def maintenance_submission(self, service, session):
        lesson = self.lesson(service)
        ids = [q["id"] for c in session["categories"] for q in c["questions"]]
        return self.submission(service, lesson, ids, kind="maintenance", session=session)

    def test_maintenance_one_active_exact_answers_supported_evaluation_and_no_advancement(self):
        service = self.service()
        lesson = self.complete_first(service)
        session = service.create_maintenance({"lesson_id": lesson["id"], "questions_per_category": 1})
        self.assertNotIn("expected_evidence", json.dumps(session))
        with self.assertRaises(ValueError):
            service.create_maintenance({"lesson_id": lesson["id"], "questions_per_category": 1})
        submission = self.maintenance_submission(service, session)
        ids = [q["id"] for c in session["categories"] for q in c["questions"]]
        evaluation = service.record_evaluation({"kind": "maintenance", "lesson_id": lesson["id"], "submission_id": submission["id"], "practice_session_id": session["id"], "question_results": [{"question_id": i, "result": "correct"} for i in ids]})
        service.apply_maintenance_evaluation(evaluation["id"])
        self.assertEqual("complete", service.store.read("state.json")["lesson_progress"][lesson["id"]]["status"])
        self.assertEqual("secure", service.store.read("practice_sessions.json")["items"][0]["status"])

    def test_maintenance_exact_results_incorrect_rollback_and_stale_supersede(self):
        service = self.service()
        lesson = self.complete_first(service)
        session = service.create_maintenance({"lesson_id": lesson["id"], "questions_per_category": 1})
        with self.assertRaises(ValueError):
            service.create_submission({"kind": "maintenance", "lesson_id": lesson["id"], "practice_session_id": session["id"], "answers": {}})
        submission = self.maintenance_submission(service, session)
        ids = [q["id"] for c in session["categories"] for q in c["questions"]]
        evaluation = service.record_evaluation({"kind": "maintenance", "lesson_id": lesson["id"], "submission_id": submission["id"], "practice_session_id": session["id"], "question_results": [{"question_id": ids[0], "result": "incorrect"}] + [{"question_id": i, "result": "correct"} for i in ids[1:]]})
        service.apply_maintenance_evaluation(evaluation["id"])
        self.assertEqual("revalidation_required", service.store.read("state.json")["lesson_progress"][lesson["id"]]["status"])
        service = self.fresh_service(suffix="maintenance-stale")
        lesson = self.complete_first(service)
        session = service.create_maintenance({"lesson_id": lesson["id"], "questions_per_category": 1})
        submission = self.maintenance_submission(service, session)
        service.rollback(lesson["id"], "newer-revalidation")
        ids = [q["id"] for c in session["categories"] for q in c["questions"]]
        evaluation = service.record_evaluation({"kind": "maintenance", "lesson_id": lesson["id"], "submission_id": submission["id"], "practice_session_id": session["id"], "question_results": [{"question_id": i, "result": "incorrect"} for i in ids]})
        service.apply_maintenance_evaluation(evaluation["id"])
        self.assertEqual("superseded", service.store.read("practice_sessions.json")["items"][0]["status"])

    def test_integrity_http_loopback_body_static_4xx_and_privacy(self):
        service = self.service()
        self.assertTrue(service.check_integrity()["ok"])
        server = DojoHTTPServer(("127.0.0.1", 0), self.roots["linux-sysadmin"])
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"

        def request(path, data=None):
            body = None if data is None else json.dumps(data).encode()
            return urllib.request.urlopen(urllib.request.Request(base + path, data=body, headers={"Content-Type": "application/json"} if body else {}))

        try:
            health = request("/api/health")
            self.assertEqual(200, health.status)
            self.assertEqual("ok", json.loads(health.read())["status"])
            bootstrap = request("/api/bootstrap")
            body = bootstrap.read().decode()
            self.assertEqual("application/json; charset=utf-8", bootstrap.headers["Content-Type"])
            self.assertEqual("nosniff", bootstrap.headers["X-Content-Type-Options"])
            self.assertNotIn("expected_evidence", body)
            self.assertEqual(200, request("/").status)
            with self.assertRaises(urllib.error.HTTPError) as error:
                request("/api/unknown")
            self.assertEqual(404, error.exception.code)
            error.exception.close()
            with self.assertRaises(urllib.error.HTTPError) as error:
                request("/../../AGENTS.md")
            self.assertEqual(404, error.exception.code)
            error.exception.close()
            with self.assertRaises(urllib.error.HTTPError) as error:
                request("/api/submissions", {"lesson_id": "L00"})
            self.assertEqual(400, error.exception.code)
            error.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
