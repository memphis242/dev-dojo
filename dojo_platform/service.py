"""Protected state transitions for the deployment dojos."""

from __future__ import annotations

import copy
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .core import (
    CATEGORIES,
    RATINGS,
    activity_payload,
    all_lessons,
    assignment_status,
    canonical_digest,
    find_lesson,
    next_review,
    pacing,
    practice_bank,
    prompt_digest,
    public_curriculum,
    public_evaluation,
    public_review,
    public_submission,
    redact_fields,
    validate_prepared_context,
    validate_relative_path,
)
from .storage import DATA_FILES, JsonStore


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _items(record: dict[str, Any]) -> list[dict[str, Any]]:
    value = record.get("items")
    if not isinstance(value, list):
        raise ValueError("ledger items must be an array")
    return value


class DojoService:
    def __init__(self, dojo_root: str | Path):
        self.store = JsonStore(dojo_root)

    def _snapshot(self, *names: str) -> dict[str, dict[str, Any]]:
        return self.store.snapshot(*names)

    def _curriculum(self) -> dict[str, Any]:
        return self.store.read("curriculum.json")

    def _lesson(self, curriculum: dict[str, Any], lesson_id: str) -> dict[str, Any]:
        lesson = find_lesson(curriculum, lesson_id)
        if lesson is None:
            raise ValueError("unknown lesson")
        return lesson

    def _progress(self, state: dict[str, Any], lesson_id: str) -> dict[str, Any]:
        progress = state.get("lesson_progress", {}).get(lesson_id)
        if not isinstance(progress, dict):
            raise ValueError("lesson has no progress record")
        return progress

    def _assigned(self, state: dict[str, Any], lesson: dict[str, Any], *, completion: bool = False) -> dict[str, Any]:
        progress = self._progress(state, lesson["id"])
        if state.get("current_lesson_id") != lesson["id"]:
            raise ValueError("lesson mastery submissions are limited to the current assigned lesson")
        allowed = {"available", "revalidation_required"}
        if completion:
            allowed.add("revalidation_required")
        if progress.get("status") not in allowed:
            raise ValueError("lesson is not actionable")
        for prerequisite_id in lesson.get("prerequisites", []):
            if self._progress(state, prerequisite_id).get("status") != "complete":
                raise ValueError("lesson prerequisites are not complete")
        if lesson.get("version_sensitive"):
            from .core import preparation_ready
            if not preparation_ready(lesson, date.today()):
                raise ValueError("lesson requires current prepared content")
        return progress

    def _set_position(self, state: dict[str, Any], curriculum: dict[str, Any]) -> None:
        lessons = all_lessons(curriculum)
        for index, lesson in enumerate(lessons):
            progress = self._progress(state, lesson["id"])
            if progress.get("status") != "complete":
                status = assignment_status(lesson, progress.get("status"), date.today())
                progress["status"] = status
                state["current_lesson_id"] = lesson["id"]
                state["current_phase_id"] = next(p["id"] for p in curriculum["phases"] if any(x["id"] == lesson["id"] for x in p["lessons"]))
                state["current_status"] = status
                state["next_action"] = (
                    f"Trainer preparation is required before {lesson['id']}: {lesson['title']} can begin."
                    if "preparation" in status else f"Begin {lesson['id']}: {lesson['title']}."
                )
                return
            if index + 1 < len(lessons):
                continue
        state["current_status"] = "curriculum_complete"
        state["current_lesson_id"] = lessons[-1]["id"]
        state["current_phase_id"] = next(p["id"] for p in curriculum["phases"] if any(x["id"] == lessons[-1]["id"] for x in p["lessons"]))
        state["next_action"] = "Review the capstone and continue maintenance practice."

    def _question_snapshots(self, lesson: dict[str, Any], ids: Any) -> list[dict[str, Any]]:
        if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
            raise ValueError("practice_question_ids must be a list of strings")
        questions = {q["id"]: q for c in practice_bank(lesson, on_date=date.today(), require_ready=True)["categories"] for q in c["questions"]}
        if len(set(ids)) != len(ids) or not set(ids).issubset(questions):
            raise ValueError("unknown practice question for this lesson")
        return [{"id": qid, "category": questions[qid]["category"], "prompt": questions[qid]["prompt"], "digest": prompt_digest(qid, questions[qid]["prompt"]), "fixture_context_digest": lesson.get("preparation", {}).get("context_digest")} for qid in sorted(ids)]

    def _validate_submission_snapshots(self, lesson: dict[str, Any], submission: dict[str, Any]) -> None:
        current = {item["id"]: item for category in practice_bank(lesson, on_date=date.today(), require_ready=True)["categories"] for item in category["questions"]}
        snapshots = submission.get("practice_question_snapshots")
        if not isinstance(snapshots, list) or len(snapshots) != len(submission.get("practice_question_ids", [])):
            raise ValueError("submission question snapshots are invalid")
        context_digest = lesson.get("preparation", {}).get("context_digest")
        for snapshot in snapshots:
            if not isinstance(snapshot, dict) or snapshot.get("id") not in current:
                raise ValueError("submission contains an unknown question snapshot")
            question = current[snapshot["id"]]
            if snapshot.get("prompt") != question.get("prompt") or snapshot.get("digest") != prompt_digest(snapshot["id"], question["prompt"]):
                raise ValueError("submission question prompt snapshot is stale")
            if snapshot.get("fixture_context_digest") != context_digest:
                raise ValueError("submission fixture context snapshot is stale")

    def bootstrap(self) -> dict[str, Any]:
        snapshot = self._snapshot("curriculum.json", "state.json", "reviews.json", "review_attempts.json", "submissions.json", "evaluations.json", "practice_sessions.json")
        curriculum, state = snapshot["curriculum.json"], snapshot["state.json"]
        reviews, attempts = _items(snapshot["reviews.json"]), _items(snapshot["review_attempts.json"])
        submissions, evaluations = _items(snapshot["submissions.json"]), _items(snapshot["evaluations.json"])
        safe_curriculum = public_curriculum(curriculum)
        current = find_lesson(safe_curriculum, state.get("current_lesson_id"))
        return {"today": date.today().isoformat(), "curriculum": safe_curriculum, "state": state, "current_lesson": copy.deepcopy(current), "due_reviews": [public_review(x) for x in reviews if x.get("active", True) and x.get("due_on", "") <= date.today().isoformat()], "reviews": [public_review(x) for x in reviews], "submissions": [public_submission(x) for x in submissions], "evaluations": [public_evaluation(x) for x in evaluations], "activity": activity_payload(state, submissions, evaluations, attempts, date.today()), "pacing": pacing(state, date.today())}

    def practice(self, lesson_id: str) -> dict[str, Any]:
        lesson = self._lesson(self._curriculum(), lesson_id)
        return practice_bank(lesson, on_date=date.today(), require_ready=False)

    def prepare_lesson(self, lesson_id: str, context: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(context, dict):
            raise ValueError("preparation context must be an object")
        curriculum = self._curriculum()
        lesson = self._lesson(curriculum, lesson_id)
        if not lesson.get("version_sensitive"):
            raise ValueError("only version-sensitive lessons require preparation")
        preparation = {"status": "ready", "prepared_on": date.today().isoformat(), "max_age_days": 90, "context": copy.deepcopy(context), "context_digest": canonical_digest(context)}
        candidate = copy.deepcopy(lesson)
        candidate["preparation"] = preparation
        validate_prepared_context(candidate)
        with self.store.transaction(
            "curriculum.json",
            "state.json",
            "practice_sessions.json",
        ) as records:
            target = self._lesson(records["curriculum.json"], lesson_id)
            target["preparation"] = preparation
            state = records["state.json"]
            progress = self._progress(state, lesson_id)
            was_complete = progress.get("status") == "complete" or progress.get("completed_on") is not None
            if was_complete:
                self._rollback_records(
                    records,
                    lesson_id,
                    f"preparation-refresh-{preparation['context_digest'][:12]}",
                    records["curriculum.json"],
                    reason=f"Preparation refreshed for {lesson_id}",
                )
            else:
                progress["status"] = assignment_status(target, progress.get("status"), date.today())
            if state.get("current_lesson_id") == lesson_id:
                state["current_status"] = progress["status"]
        return {"lesson_id": lesson_id, "context_digest": preparation["context_digest"], "prepared_on": preparation["prepared_on"], "status": "ready"}

    def create_submission(self, body: dict[str, Any]) -> dict[str, Any]:
        kind = body.get("kind", "lesson_mastery")
        if kind == "maintenance":
            curriculum = self._curriculum(); lesson = self._lesson(curriculum, body.get("lesson_id"))
            answers = body.get("answers")
            ids = body.get("practice_question_ids")
            if not isinstance(answers, dict) or not isinstance(ids, list) or not ids or len(set(ids)) != len(ids) or set(answers) != set(ids) or any(not isinstance(key, str) or not isinstance(value, str) or not value.strip() for key, value in answers.items()):
                raise ValueError("maintenance answers must be non-empty text for exactly every question")
            path = validate_relative_path(body.get("path", ""))
            for key, maximum in (("command_results", 12000), ("explanation", 48000)):
                if not isinstance(body.get(key), str) or not body[key].strip() or len(body[key]) > maximum:
                    raise ValueError(f"{key} must be non-empty text")
            fields, marker = redact_fields(
                {
                    "path": path,
                    "command_results": body["command_results"],
                    "explanation": body["explanation"],
                    "answers": answers,
                }
            )
            with self.store.transaction("state.json", "practice_sessions.json", "submissions.json") as records:
                state = records["state.json"]; progress = self._progress(state, lesson["id"])
                if progress.get("status") != "complete":
                    raise ValueError("maintenance practice requires a completed lesson")
                sessions = _items(records["practice_sessions.json"])
                session = next((item for item in sessions if item.get("id") == body.get("practice_session_id")), None)
                questions = [question for category in session.get("categories", []) for question in category.get("questions", [])] if session else []
                owned = {question.get("id") for question in questions}
                if session is None or session.get("lesson_id") != lesson["id"] or session.get("kind") != "maintenance" or session.get("mastery_epoch") != progress.get("mastery_epoch") or session.get("status") not in {"open", "needs_evidence"} or set(ids) != owned:
                    raise ValueError("maintenance session does not belong to the current lesson epoch")
                submissions = _items(records["submissions.json"])
                if any(
                    item.get("practice_session_id") == session["id"]
                    and item.get("status") == "pending"
                    for item in submissions
                ):
                    raise ValueError("maintenance session already has a pending submission")
                submission = {"id": f"submission-{uuid.uuid4().hex[:12]}", "kind": "maintenance", "lesson_id": lesson["id"], "exercise_id": session["id"], "mastery_epoch": progress.get("mastery_epoch", 0), "practice_session_id": session["id"], "practice_question_ids": sorted(ids), "practice_question_snapshots": [{"id": question["id"], "category": question["category"], "prompt": question["prompt"], "digest": question["prompt_digest"], "fixture_context_digest": lesson.get("preparation", {}).get("context_digest")} for question in questions], "path": fields["path"], "command_results": fields["command_results"], "explanation": fields["explanation"], "answers": fields["answers"], "submitted_at": _now(), "status": "pending", "redaction": marker}
                submissions.append(submission); session["status"] = "pending"; session["submission_id"] = submission["id"]; session.setdefault("submission_ids", []).append(submission["id"])
            return public_submission(submission)
        if kind != "lesson_mastery":
            raise ValueError("invalid submission kind")
        curriculum = self._curriculum(); lesson = self._lesson(curriculum, body.get("lesson_id"))
        exercise_id = body.get("exercise_id")
        if not isinstance(exercise_id, str) or exercise_id not in {x.get("id") for x in lesson.get("exercises", [])}:
            raise ValueError("unknown exercise for this lesson")
        path = validate_relative_path(body.get("path"), allow_empty=False)
        for key, maximum in (("command_results", 12000), ("explanation", 24000)):
            if not isinstance(body.get(key), str) or not body[key].strip() or len(body[key]) > maximum:
                raise ValueError(f"{key} must be non-empty text")
        snapshots = self._question_snapshots(lesson, body.get("practice_question_ids", []))
        answers = body.get("answers")
        if not isinstance(answers, dict) or set(answers) != {item["id"] for item in snapshots} or any(not isinstance(value, str) or not value.strip() for value in answers.values()):
            raise ValueError("answers must be non-empty text for exactly every selected question")
        fields, marker = redact_fields({"path": path, "command_results": body["command_results"], "explanation": body["explanation"], "answers": body.get("answers", {})})
        with self.store.transaction("state.json", "submissions.json") as records:
            state = records["state.json"]; progress = self._assigned(state, lesson)
            submission = {"id": f"submission-{uuid.uuid4().hex[:12]}", "kind": "lesson_mastery", "mastery_epoch": progress.get("mastery_epoch", 0), "lesson_id": lesson["id"], "exercise_id": exercise_id, "path": fields["path"], "command_results": fields["command_results"], "explanation": fields["explanation"], "practice_question_ids": [x["id"] for x in snapshots], "practice_question_snapshots": snapshots, "answers": fields["answers"], "submitted_at": _now(), "status": "pending", "redaction": marker}
            _items(records["submissions.json"]).append(submission)
        return public_submission(submission)

    def record_evaluation(self, body: dict[str, Any]) -> dict[str, Any]:
        kind = body.get("kind", "lesson_mastery")
        if kind == "maintenance":
            with self.store.transaction("state.json", "practice_sessions.json", "submissions.json", "evaluations.json") as records:
                sessions = _items(records["practice_sessions.json"]); submissions = _items(records["submissions.json"]); evaluations = _items(records["evaluations.json"])
                session = next((item for item in sessions if item.get("id") == body.get("practice_session_id")), None)
                submission = next((item for item in submissions if item.get("id") == body.get("submission_id")), None)
                results = body.get("question_results")
                expected = {question.get("id") for category in session.get("categories", []) for question in category.get("questions", [])} if session else set()
                if session is None or submission is None or session.get("submission_id") != submission.get("id") or not session.get("submission_ids") or session["submission_ids"][-1] != submission.get("id") or session.get("lesson_id") != body.get("lesson_id") or submission.get("kind") != "maintenance" or submission.get("lesson_id") != session.get("lesson_id") or submission.get("practice_session_id") != session.get("id") or submission.get("mastery_epoch") != session.get("mastery_epoch") or session.get("status") not in {"pending", "superseded"} or submission.get("status") != "pending" or submission.get("evaluation_id") is not None:
                    raise ValueError("maintenance submission and session ownership is invalid")
                if not isinstance(results, list) or len(results) != len(expected) or any(not isinstance(item, dict) or set(item) != {"question_id", "result"} or item.get("question_id") not in expected or item.get("result") not in {"correct", "incorrect", "unanswered", "trainer_invalid"} for item in results) or len({item["question_id"] for item in results}) != len(results):
                    raise ValueError("maintenance results must exactly cover session questions")
                evaluation = {"id": f"evaluation-{uuid.uuid4().hex[:12]}", "kind": "maintenance", "lesson_id": session["lesson_id"], "submission_id": submission["id"], "practice_session_id": session["id"], "mastery_epoch": session["mastery_epoch"], "question_results": copy.deepcopy(results), "evaluated_at": _now()}
                evaluations.append(evaluation); submission["status"] = "evaluated"; submission["evaluation_id"] = evaluation["id"]; session["latest_evaluation_id"] = evaluation["id"]
            return public_evaluation(evaluation)
        if kind != "lesson_mastery":
            raise ValueError("invalid evaluation kind")
        curriculum = self._curriculum(); lesson = self._lesson(curriculum, body.get("lesson_id"))
        dimensions = body.get("dimension_scores")
        dimension_ids = {item.get("id") for item in curriculum.get("grading", {}).get("dimensions", [])}
        if not isinstance(dimensions, dict) or set(dimensions) != dimension_ids or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 4 for v in dimensions.values()):
            raise ValueError("dimension_scores must exactly match curriculum grading dimensions")
        correct = body.get("correct_practice_question_ids", [])
        if not isinstance(correct, list) or any(not isinstance(x, str) for x in correct):
            raise ValueError("correct_practice_question_ids must be a list")
        with self.store.transaction("state.json", "submissions.json", "evaluations.json") as records:
            state = records["state.json"]; progress = self._assigned(state, lesson)
            submissions = _items(records["submissions.json"]); submission = next((x for x in submissions if x.get("id") == body.get("submission_id")), None)
            if submission is None or submission.get("lesson_id") != lesson["id"] or submission.get("kind") != "lesson_mastery" or submission.get("status") != "pending" or submission.get("mastery_epoch") != progress.get("mastery_epoch"):
                raise ValueError("submission does not belong to the current mastery epoch")
            self._validate_submission_snapshots(lesson, submission)
            if submission.get("evaluation_id") is not None:
                raise ValueError("submission has already been evaluated")
            owned = set(submission.get("practice_question_ids", []))
            if not set(correct).issubset(owned):
                raise ValueError("evaluation credits a question not owned by the submission")
            evaluation = {"id": f"evaluation-{uuid.uuid4().hex[:12]}", "kind": "lesson_mastery", "lesson_id": lesson["id"], "exercise_id": body.get("exercise_id"), "submission_id": submission["id"], "mastery_epoch": progress.get("mastery_epoch", 0), "score_percent": body.get("score_percent"), "checks_passed": body.get("checks_passed"), "critical_misconception": body.get("critical_misconception"), "correct_practice_question_ids": sorted(set(correct)), "dimension_scores": copy.deepcopy(dimensions), "private_notes": body.get("private_notes", ""), "evaluated_at": _now()}
            if evaluation["exercise_id"] != submission.get("exercise_id") or isinstance(evaluation["score_percent"], bool) or not isinstance(evaluation["score_percent"], (int, float)) or not 0 <= evaluation["score_percent"] <= 100 or not isinstance(evaluation["checks_passed"], bool) or not isinstance(evaluation["critical_misconception"], bool):
                raise ValueError("evaluation fields are invalid or do not belong to the submission")
            submission["status"] = "evaluated"; submission["evaluation_id"] = evaluation["id"]; _items(records["evaluations.json"]).append(evaluation)
        return public_evaluation(evaluation)

    def complete_lesson(self, lesson_id: str, evaluation_id: str, mode: str) -> dict[str, Any]:
        if mode not in {"initial", "revalidation"}: raise ValueError("invalid completion mode")
        curriculum = self._curriculum(); lesson = self._lesson(curriculum, lesson_id)
        with self.store.transaction("state.json", "submissions.json", "evaluations.json", "reviews.json") as records:
            state = records["state.json"]; progress = self._assigned(state, lesson, completion=True)
            if (mode == "initial" and progress.get("status") != "available") or (mode == "revalidation" and progress.get("status") != "revalidation_required"):
                raise ValueError("completion mode does not match assignment")
            evaluations = _items(records["evaluations.json"]); evaluation = next((x for x in evaluations if x.get("id") == evaluation_id), None)
            submissions = _items(records["submissions.json"]); submission = next((x for x in submissions if x.get("id") == evaluation.get("submission_id")), None) if evaluation else None
            if not evaluation or not submission or evaluation.get("lesson_id") != lesson_id or evaluation.get("mastery_epoch") != progress.get("mastery_epoch") or submission.get("evaluation_id") != evaluation_id:
                raise ValueError("evaluation does not belong to the current lesson epoch")
            if any(
                event.get("evaluation_id") == evaluation_id
                or event.get("submission_id") == submission.get("id")
                for event in state.get("lesson_completion_events", [])
            ):
                raise ValueError("evaluation or submission has already completed a lesson")
            self._validate_submission_snapshots(lesson, submission)
            credited = set()
            for item in evaluations:
                sub = next((x for x in submissions if x.get("id") == item.get("submission_id")), None)
                if item.get("kind") == "lesson_mastery" and item.get("lesson_id") == lesson_id and item.get("mastery_epoch") == progress.get("mastery_epoch") and sub and sub.get("status") == "evaluated" and sub.get("evaluation_id") == item.get("id") and sub.get("exercise_id") == item.get("exercise_id"):
                    self._validate_submission_snapshots(lesson, sub)
                    item_credits = set(item.get("correct_practice_question_ids", []))
                    if not item_credits.issubset(sub.get("practice_question_ids", [])):
                        raise ValueError("evaluation credits do not belong to its submission")
                    credited.update(item_credits)
            required = {q["id"] for c in practice_bank(lesson, on_date=date.today(), require_ready=True)["categories"] for q in c["questions"]}
            if evaluation.get("score_percent", 0) < 70 or not evaluation.get("checks_passed") or evaluation.get("critical_misconception") or not required.issubset(credited):
                raise ValueError("mastery gates are not satisfied")
            if not pacing(state, date.today())["can_complete_lesson"]: raise ValueError("lesson completion pacing limit reached")
            today = date.today().isoformat()
            prior_best = progress.get("best_score_percent")
            best_score = evaluation["score_percent"] if prior_best is None else max(prior_best, evaluation["score_percent"])
            progress.update(status="complete", completed_on=today, best_score_percent=best_score, mastery_epoch=progress.get("mastery_epoch", 0) + 1, attempts=progress.get("attempts", 0) + 1)
            completion_event = {"id": f"completion-{uuid.uuid4().hex[:12]}", "lesson_id": lesson_id, "date": today, "evaluation_id": evaluation_id, "submission_id": submission["id"], "mode": mode, "mastery_epoch": progress["mastery_epoch"]}
            state.setdefault("lesson_completion_events", []).append(completion_event)
            evaluation["completion_event_id"] = completion_event["id"]
            submission["completion_event_id"] = completion_event["id"]
            if mode == "revalidation":
                for review in _items(records["reviews.json"]):
                    if review.get("source_lesson_id") == lesson_id and review.get("active", True):
                        review["active"] = False
                        review["retired_on"] = today
            for concept in lesson.get("topics", []):
                _items(records["reviews.json"]).append({"id": f"review-{uuid.uuid4().hex[:12]}", "source_lesson_id": lesson_id, "concept_id": concept, "stage": 0, "due_on": (date.today() + timedelta(days=1)).isoformat(), "last_reviewed_on": None, "active": True, "expected_points": ["Explain the concept and its failure boundary."]})
            self._set_position(state, curriculum)
        return self.bootstrap()["state"]

    def create_review_attempt(self, body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body.get("review_id"), str) or not isinstance(body.get("response"), str) or not body["response"].strip(): raise ValueError("review_id and response are required")
        fields, marker = redact_fields({"response": body["response"].strip()})
        with self.store.transaction("reviews.json", "review_attempts.json") as records:
            review = next((x for x in _items(records["reviews.json"]) if x.get("id") == body["review_id"] and x.get("active", True)), None)
            if review is None: raise ValueError("unknown or inactive review item")
            if any(x.get("review_id") == review["id"] and x.get("rating") is None for x in _items(records["review_attempts.json"])):
                raise ValueError("review already has a pending attempt")
            attempt = {"id": f"review-attempt-{uuid.uuid4().hex[:12]}", "review_id": review["id"], "response": fields["response"], "attempted_at": _now(), "rating": None, "correct": None, "redaction": marker}; _items(records["review_attempts.json"]).append(attempt)
        return {"id": attempt["id"], "attempt_id": attempt["id"], "review_id": attempt["review_id"], "rating": None}

    def rate_review_attempt(self, attempt_id: str, body: dict[str, Any]) -> dict[str, Any]:
        rating = body.get("rating")
        if rating not in RATINGS: raise ValueError("invalid review rating")
        if not isinstance(body.get("correct"), bool): raise ValueError("correct must be boolean")
        rollback = None
        curriculum = self._curriculum()
        with self.store.transaction("review_attempts.json", "reviews.json", "state.json", "practice_sessions.json") as records:
            attempt = next((x for x in _items(records["review_attempts.json"]) if x.get("id") == attempt_id), None)
            review = next((x for x in _items(records["reviews.json"]) if attempt and x.get("id") == attempt.get("review_id")), None)
            if attempt is None or review is None or attempt.get("rating") is not None: raise ValueError("review attempt is missing or already rated")
            schedule_rating = rating if body["correct"] else "again"
            stage, due = next_review(review["stage"], schedule_rating, date.today()); attempt.update(rating=rating, correct=body["correct"]); review.update(stage=stage, due_on=due.isoformat(), last_reviewed_on=date.today().isoformat()); review.setdefault("history", []).append({"date": date.today().isoformat(), "rating": rating, "correct": body["correct"], "stage": stage})
            if not body["correct"]: rollback = self._rollback_records(records, review["source_lesson_id"], review["id"], curriculum)
        return {"review_id": review["id"], "stage": stage, "due_on": due.isoformat(), "rollback": rollback}

    def _rollback_records(
        self,
        records: dict[str, dict[str, Any]],
        lesson_id: str,
        source_id: str,
        curriculum: dict[str, Any],
        *,
        reason: str | None = None,
    ) -> dict[str, Any]:
        lessons = all_lessons(curriculum); ids = [x["id"] for x in lessons]
        if lesson_id not in ids: raise ValueError("review source lesson no longer exists")
        start = ids.index(lesson_id); impacted = []
        rollback_reason = reason or f"Incorrect recall on {source_id}"
        for lesson in lessons[start:]:
            progress = self._progress(records["state.json"], lesson["id"])
            if progress.get("status") == "complete" or progress.get("completed_on"):
                progress["status"] = assignment_status(lesson, "revalidation_required", date.today()); progress["revalidation_reason"] = rollback_reason; impacted.append(lesson["id"])
        if not impacted: raise ValueError("review rollback source must have prior completion evidence")
        state = records["state.json"]; self._set_position(state, curriculum); state.setdefault("rollbacks", []).append({"date": date.today().isoformat(), "review_id": source_id, "source_lesson_id": lesson_id, "reason": rollback_reason, "impacted_lesson_ids": impacted})
        for session in _items(records["practice_sessions.json"]):
            if session.get("lesson_id") in impacted and session.get("status") in {"open", "pending", "needs_evidence"}: session["status"] = "superseded"; session["superseded_at"] = _now()
        return {"review_id": source_id, "source_lesson_id": lesson_id, "reason": rollback_reason, "impacted_lesson_ids": impacted}

    def rollback(self, lesson_id: str, review_id: str) -> dict[str, Any]:
        curriculum = self._curriculum()
        with self.store.transaction("state.json", "practice_sessions.json") as records: result = self._rollback_records(records, lesson_id, review_id, curriculum)
        return result

    def maintenance_payload(self, offset: int = 0, limit: int = 12) -> dict[str, Any]:
        if offset < 0 or limit < 1 or limit > 50: raise ValueError("maintenance history offset or limit is out of range")
        snapshot = self._snapshot("state.json", "practice_sessions.json"); state = snapshot["state.json"]; sessions = _items(snapshot["practice_sessions.json"]); active = [x for x in sessions if x.get("status") in {"open", "pending", "needs_evidence"}]
        from .core import public_maintenance
        return {"eligible_lessons": [{"id": x["id"], "title": x["title"], "has_active_session": any(s.get("lesson_id") == x["id"] for s in active)} for x in all_lessons(self._curriculum()) if self._progress(state, x["id"]).get("status") == "complete"], "active_sessions": [public_maintenance(x) for x in active], "sessions": [public_maintenance(x) for x in sessions if x not in active][offset:offset + limit], "active_session_count": len(active), "session_count": len(sessions) - len(active), "history_offset": offset, "history_limit": limit, "has_more_sessions": offset + limit < len(sessions) - len(active), "pacing": pacing(state, date.today()), "policy": {"counts_toward_completion_quota": False, "can_unlock_lessons": False, "retention_failure_triggers_rollback": True}}

    def create_maintenance(self, body: dict[str, Any]) -> dict[str, Any]:
        curriculum = self._curriculum(); lesson = self._lesson(curriculum, body.get("lesson_id")); size = body.get("questions_per_category")
        if isinstance(size, bool) or size not in {1, 2, 4}: raise ValueError("questions_per_category must be 1, 2, or 4")
        with self.store.transaction("state.json", "practice_sessions.json") as records:
            state = records["state.json"]; progress = self._progress(state, lesson["id"])
            if progress.get("status") != "complete": raise ValueError("maintenance practice requires a completed lesson")
            sessions = _items(records["practice_sessions.json"])
            if any(item.get("lesson_id") == lesson["id"] and item.get("status") in {"open", "pending", "needs_evidence"} for item in sessions):
                raise ValueError("lesson already has an active maintenance session")
            sequence = max((item.get("sequence", 0) for item in sessions if item.get("lesson_id") == lesson["id"] and isinstance(item.get("sequence"), int)), default=0) + 1
            from .core import maintenance_set
            generated = maintenance_set(lesson, sequence, size)
            session = {"id": f"practice-{uuid.uuid4().hex[:12]}", "kind": "maintenance", "lesson_id": lesson["id"], "mastery_epoch": progress.get("mastery_epoch", 0), "sequence": sequence, "generator_version": generated["generator_version"], "created_at": _now(), "status": "open", "questions_per_category": size, "total_questions": generated["total_questions"], "categories": generated["categories"], "submission_ids": [], "latest_evaluation_id": None}
            sessions.append(session)
        from .core import public_maintenance
        return public_maintenance(session)

    def apply_maintenance_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        curriculum = self._curriculum()
        with self.store.transaction("state.json", "practice_sessions.json", "submissions.json", "evaluations.json") as records:
            evaluations = _items(records["evaluations.json"]); sessions = _items(records["practice_sessions.json"]); submissions = _items(records["submissions.json"])
            evaluation = next((item for item in evaluations if item.get("id") == evaluation_id), None)
            session = next((item for item in sessions if item.get("id") == evaluation.get("practice_session_id")), None) if evaluation else None
            submission = next((item for item in submissions if item.get("id") == evaluation.get("submission_id")), None) if evaluation else None
            if evaluation is None or evaluation.get("kind") != "maintenance" or session is None or submission is None or session.get("latest_evaluation_id") != evaluation["id"] or submission.get("evaluation_id") != evaluation["id"] or submission.get("practice_session_id") != session.get("id"):
                raise ValueError("maintenance evaluation ownership is invalid")
            if evaluation.get("applied_at") is not None:
                return copy.deepcopy(evaluation.get("application_result", {"status": session.get("status")}))
            progress = self._progress(records["state.json"], session["lesson_id"])
            if evaluation.get("mastery_epoch") != session.get("mastery_epoch"):
                raise ValueError("maintenance evaluation epoch is invalid")
            if session.get("status") == "superseded" or progress.get("status") != "complete" or progress.get("mastery_epoch") != evaluation.get("mastery_epoch"):
                session.update(status="superseded", superseded_at=_now())
                result = {"evaluation_id": evaluation["id"], "status": "superseded", "rollback": None}
            else:
                result_values = {item["result"] for item in evaluation.get("question_results", [])}
                rollback = None
                if "incorrect" in result_values:
                    rollback = self._rollback_records(records, session["lesson_id"], evaluation["id"], curriculum)
                    session["status"] = "retention_failure"
                elif "trainer_invalid" in result_values:
                    session["status"] = "needs_replacement"
                elif "unanswered" in result_values:
                    session["status"] = "needs_evidence"
                else:
                    session["status"] = "secure"
                result = {"evaluation_id": evaluation["id"], "status": session["status"], "rollback": rollback}
            evaluation["applied_at"] = _now(); evaluation["application_result"] = copy.deepcopy(result)
            return result

    def check_integrity(self) -> dict[str, Any]:
        snapshot = self._snapshot(*DATA_FILES); curriculum = snapshot["curriculum.json"]; errors: list[str] = []
        try:
            lessons = all_lessons(curriculum); lesson_ids = {x["id"] for x in lessons}; dojo_id = curriculum["dojo"]["id"]
            for name in DATA_FILES:
                record = snapshot[name]
                if record.get("schema_version") != 1: errors.append(f"{name}: schema version")
                if name != "curriculum.json" and record.get("dojo_id") != dojo_id: errors.append(f"{name}: dojo mismatch")
            state = snapshot["state.json"]
            if set(state.get("lesson_progress", {})) != lesson_ids: errors.append("state: lesson progress mismatch")
            for item in _items(snapshot["reviews.json"]):
                if item.get("source_lesson_id") not in lesson_ids: errors.append("review: unknown source")
            submissions = _items(snapshot["submissions.json"]); evaluations = _items(snapshot["evaluations.json"])
            for item in submissions:
                if item.get("lesson_id") not in lesson_ids: errors.append("submission: unknown lesson")
            for item in evaluations:
                if not any(x.get("id") == item.get("submission_id") for x in submissions): errors.append("evaluation: missing submission")
        except (KeyError, TypeError, ValueError) as error: errors.append(str(error))
        return {"ok": not errors, "errors": errors}
