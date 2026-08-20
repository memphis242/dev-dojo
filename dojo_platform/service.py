"""Protected state transitions for the deployment dojos."""

from __future__ import annotations

import copy
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .core import (
    RATINGS,
    activity_payload,
    all_lessons,
    assignment_status,
    canonical_digest,
    find_lesson,
    next_review,
    pacing,
    preparation_ready,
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
        if lesson.get("version_sensitive") and not preparation_ready(lesson, date.today()):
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
        if not isinstance(ids, list) or not ids or any(not isinstance(item, str) for item in ids):
            raise ValueError("practice_question_ids must be a non-empty list of strings")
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
        snapshot = self._snapshot("curriculum.json", "state.json", "reviews.json", "review_attempts.json", "submissions.json", "evaluations.json", "practice_sessions.json", "capstone.json")
        curriculum, stored_state = snapshot["curriculum.json"], snapshot["state.json"]
        state = copy.deepcopy(stored_state)
        reviews, attempts = _items(snapshot["reviews.json"]), _items(snapshot["review_attempts.json"])
        submissions, evaluations = _items(snapshot["submissions.json"]), _items(snapshot["evaluations.json"])
        safe_curriculum = public_curriculum(curriculum)
        current = find_lesson(safe_curriculum, state.get("current_lesson_id"))
        source_current = find_lesson(curriculum, state.get("current_lesson_id"))
        if current is not None and source_current is not None:
            progress = self._progress(state, current["id"])
            if progress.get("status") != "complete":
                effective_status = assignment_status(
                    source_current,
                    progress.get("status"),
                    date.today(),
                )
                progress["status"] = effective_status
                state["current_status"] = effective_status
                if "preparation" in effective_status:
                    state["next_action"] = (
                        f"Trainer preparation is required before {current['id']}: "
                        f"{current['title']} can begin."
                    )
        return {"today": date.today().isoformat(), "curriculum": safe_curriculum, "state": state, "current_lesson": copy.deepcopy(current), "due_reviews": [public_review(x) for x in reviews if x.get("active", True) and x.get("due_on", "") <= date.today().isoformat()], "reviews": [public_review(x) for x in reviews], "submissions": [public_submission(x) for x in submissions], "evaluations": [public_evaluation(x) for x in evaluations], "capstone": copy.deepcopy(snapshot["capstone.json"]), "activity": activity_payload(state, submissions, evaluations, attempts, date.today()), "pacing": pacing(state, date.today())}

    def practice(self, lesson_id: str) -> dict[str, Any]:
        lesson = self._lesson(self._curriculum(), lesson_id)
        return practice_bank(lesson, on_date=date.today(), require_ready=False)

    def prepare_lesson(self, lesson_id: str, context: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(context, dict):
            raise ValueError("preparation context must be an object")
        preparation = {"status": "ready", "prepared_on": date.today().isoformat(), "max_age_days": 90, "context": copy.deepcopy(context), "context_digest": canonical_digest(context)}
        with self.store.transaction(
            "curriculum.json",
            "state.json",
            "practice_sessions.json",
        ) as records:
            target = self._lesson(records["curriculum.json"], lesson_id)
            if not target.get("version_sensitive"):
                raise ValueError("only version-sensitive lessons require preparation")
            candidate = copy.deepcopy(target)
            candidate["preparation"] = preparation
            validate_prepared_context(candidate)
            target["preparation"] = preparation
            state = records["state.json"]
            progress = self._progress(state, lesson_id)
            was_complete = progress.get("status") == "complete" or progress.get("completed_on") is not None
            if not was_complete and state.get("current_lesson_id") != lesson_id:
                raise ValueError("lesson preparation is limited to the current assigned lesson")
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
            with self.store.transaction("curriculum.json", "state.json", "practice_sessions.json", "submissions.json") as records:
                lesson = self._lesson(records["curriculum.json"], body.get("lesson_id"))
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
        path = validate_relative_path(body.get("path"), allow_empty=False)
        for key, maximum in (("command_results", 12000), ("explanation", 24000)):
            if not isinstance(body.get(key), str) or not body[key].strip() or len(body[key]) > maximum:
                raise ValueError(f"{key} must be non-empty text")
        answers = body.get("answers")
        fields, marker = redact_fields({"path": path, "command_results": body["command_results"], "explanation": body["explanation"], "answers": body.get("answers", {})})
        with self.store.transaction("curriculum.json", "state.json", "submissions.json") as records:
            lesson = self._lesson(records["curriculum.json"], body.get("lesson_id"))
            exercise_id = body.get("exercise_id")
            if not isinstance(exercise_id, str) or exercise_id not in {x.get("id") for x in lesson.get("exercises", [])}:
                raise ValueError("unknown exercise for this lesson")
            snapshots = self._question_snapshots(lesson, body.get("practice_question_ids", []))
            if not isinstance(answers, dict) or set(answers) != {item["id"] for item in snapshots} or any(not isinstance(value, str) or not value.strip() for value in answers.values()):
                raise ValueError("answers must be non-empty text for exactly every selected question")
            state = records["state.json"]; progress = self._assigned(state, lesson)
            submission = {"id": f"submission-{uuid.uuid4().hex[:12]}", "kind": "lesson_mastery", "mastery_epoch": progress.get("mastery_epoch", 0), "lesson_id": lesson["id"], "exercise_id": exercise_id, "path": fields["path"], "command_results": fields["command_results"], "explanation": fields["explanation"], "practice_question_ids": [x["id"] for x in snapshots], "practice_question_snapshots": snapshots, "answers": fields["answers"], "submitted_at": _now(), "status": "pending", "redaction": marker}
            _items(records["submissions.json"]).append(submission)
        return public_submission(submission)

    def record_evaluation(self, body: dict[str, Any]) -> dict[str, Any]:
        kind = body.get("kind", "lesson_mastery")
        if kind == "maintenance":
            with self.store.transaction("curriculum.json", "state.json", "practice_sessions.json", "submissions.json", "evaluations.json") as records:
                sessions = _items(records["practice_sessions.json"]); submissions = _items(records["submissions.json"]); evaluations = _items(records["evaluations.json"])
                session = next((item for item in sessions if item.get("id") == body.get("practice_session_id")), None)
                submission = next((item for item in submissions if item.get("id") == body.get("submission_id")), None)
                results = body.get("question_results")
                expected = {question.get("id") for category in session.get("categories", []) for question in category.get("questions", [])} if session else set()
                if session is None or submission is None or session.get("submission_id") != submission.get("id") or not session.get("submission_ids") or session["submission_ids"][-1] != submission.get("id") or session.get("lesson_id") != body.get("lesson_id") or submission.get("kind") != "maintenance" or submission.get("lesson_id") != session.get("lesson_id") or submission.get("practice_session_id") != session.get("id") or submission.get("mastery_epoch") != session.get("mastery_epoch") or session.get("status") not in {"pending", "superseded"} or submission.get("status") != "pending" or submission.get("evaluation_id") is not None:
                    raise ValueError("maintenance submission and session ownership is invalid")
                if not isinstance(results, list) or len(results) != len(expected) or any(not isinstance(item, dict) or not {"question_id", "result"}.issubset(item) or set(item) - {"question_id", "result", "evidence"} or item.get("question_id") not in expected or item.get("result") not in {"correct", "incorrect", "unanswered", "trainer_invalid"} or ("evidence" in item and (not isinstance(item["evidence"], str) or not item["evidence"].strip() or len(item["evidence"]) > 4000)) for item in results) or len({item["question_id"] for item in results}) != len(results):
                    raise ValueError("maintenance results must exactly cover session questions")
                safe_results, marker = redact_fields({"question_results": results})
                evaluation = {"id": f"evaluation-{uuid.uuid4().hex[:12]}", "kind": "maintenance", "lesson_id": session["lesson_id"], "submission_id": submission["id"], "practice_session_id": session["id"], "mastery_epoch": session["mastery_epoch"], "question_results": safe_results["question_results"], "evaluated_at": _now(), "redaction": marker}
                evaluations.append(evaluation); submission["status"] = "evaluated"; submission["evaluation_id"] = evaluation["id"]; session["latest_evaluation_id"] = evaluation["id"]
            return public_evaluation(evaluation)
        if kind != "lesson_mastery":
            raise ValueError("invalid evaluation kind")
        dimensions = body.get("dimension_scores")
        correct = body.get("correct_practice_question_ids", [])
        if not isinstance(correct, list) or any(not isinstance(x, str) for x in correct):
            raise ValueError("correct_practice_question_ids must be a list")
        with self.store.transaction("curriculum.json", "state.json", "submissions.json", "evaluations.json") as records:
            curriculum = records["curriculum.json"]
            lesson = self._lesson(curriculum, body.get("lesson_id"))
            dimension_ids = {item.get("id") for item in curriculum.get("grading", {}).get("dimensions", [])}
            if not isinstance(dimensions, dict) or set(dimensions) != dimension_ids or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 4 for v in dimensions.values()):
                raise ValueError("dimension_scores must exactly match curriculum grading dimensions")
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
            passed = evaluation["score_percent"] >= 70 and evaluation["checks_passed"] and not evaluation["critical_misconception"]
            outcome = "pass" if passed else "retry"
            if body.get("outcome", outcome) != outcome:
                raise ValueError("evaluation outcome does not match its grading gates")
            narrative = {}
            for key in ("evidence", "strengths", "corrections"):
                value = body.get(key, [])
                if not isinstance(value, list) or len(value) > 100 or any(not isinstance(item, str) or not item.strip() or len(item) > 4000 for item in value):
                    raise ValueError(f"{key} must be an array of bounded non-empty text values")
                narrative[key] = value
            next_action = body.get(
                "next_action",
                "Apply protected completion after all required practice coverage is secure."
                if passed
                else "Address the recorded corrections and submit a new immutable evidence snapshot.",
            )
            if not isinstance(next_action, str) or not next_action.strip() or len(next_action) > 4000:
                raise ValueError("next_action must be bounded non-empty text")
            safe_narrative, _ = redact_fields(
                {
                    **narrative,
                    "next_action": next_action,
                    "private_notes": body.get("private_notes", ""),
                }
            )
            evaluation.update(
                outcome=outcome,
                evidence=safe_narrative["evidence"],
                strengths=safe_narrative["strengths"],
                corrections=safe_narrative["corrections"],
                next_action=safe_narrative["next_action"],
                private_notes=safe_narrative["private_notes"],
            )
            submission["status"] = "evaluated"; submission["evaluation_id"] = evaluation["id"]; _items(records["evaluations.json"]).append(evaluation)
        return public_evaluation(evaluation)

    def complete_lesson(self, lesson_id: str, evaluation_id: str, mode: str) -> dict[str, Any]:
        if mode not in {"initial", "revalidation"}: raise ValueError("invalid completion mode")
        with self.store.transaction("curriculum.json", "state.json", "submissions.json", "evaluations.json", "reviews.json") as records:
            curriculum = records["curriculum.json"]
            lesson = self._lesson(curriculum, lesson_id)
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
                _items(records["reviews.json"]).append({"id": f"review-{uuid.uuid4().hex[:12]}", "source_lesson_id": lesson_id, "concept_id": concept, "concept_name": concept, "prompt": f"Explain {concept}, predict one relevant failure, and describe the safe diagnostic boundary.", "stage": 0, "due_on": (date.today() + timedelta(days=1)).isoformat(), "last_reviewed_on": None, "active": True, "expected_points": ["Explain the governing mental model.", "Predict a realistic failure.", "Name a safe diagnostic or recovery boundary."]})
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
        with self.store.transaction("curriculum.json", "review_attempts.json", "reviews.json", "state.json", "practice_sessions.json") as records:
            curriculum = records["curriculum.json"]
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
        with self.store.transaction("curriculum.json", "state.json", "practice_sessions.json") as records: result = self._rollback_records(records, lesson_id, review_id, records["curriculum.json"])
        return result

    def maintenance_payload(self, offset: int = 0, limit: int = 12) -> dict[str, Any]:
        if offset < 0 or limit < 1 or limit > 50: raise ValueError("maintenance history offset or limit is out of range")
        snapshot = self._snapshot("curriculum.json", "state.json", "practice_sessions.json"); curriculum = snapshot["curriculum.json"]; state = snapshot["state.json"]; sessions = _items(snapshot["practice_sessions.json"]); active = [x for x in sessions if x.get("status") in {"open", "pending", "needs_evidence"}]
        from .core import public_maintenance
        return {"eligible_lessons": [{"id": x["id"], "title": x["title"], "has_active_session": any(s.get("lesson_id") == x["id"] for s in active)} for x in all_lessons(curriculum) if self._progress(state, x["id"]).get("status") == "complete" and preparation_ready(x, date.today())], "active_sessions": [public_maintenance(x) for x in active], "sessions": [public_maintenance(x) for x in sessions if x not in active][offset:offset + limit], "active_session_count": len(active), "session_count": len(sessions) - len(active), "history_offset": offset, "history_limit": limit, "has_more_sessions": offset + limit < len(sessions) - len(active), "pacing": pacing(state, date.today()), "policy": {"counts_toward_completion_quota": False, "can_unlock_lessons": False, "retention_failure_triggers_rollback": True}}

    def create_maintenance(self, body: dict[str, Any]) -> dict[str, Any]:
        size = body.get("questions_per_category")
        if isinstance(size, bool) or size not in {1, 2, 4}: raise ValueError("questions_per_category must be 1, 2, or 4")
        with self.store.transaction("curriculum.json", "state.json", "practice_sessions.json") as records:
            lesson = self._lesson(records["curriculum.json"], body.get("lesson_id"))
            if not preparation_ready(lesson, date.today()):
                raise ValueError("lesson requires current prepared content")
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
        with self.store.transaction("curriculum.json", "state.json", "practice_sessions.json", "submissions.json", "evaluations.json") as records:
            curriculum = records["curriculum.json"]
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
        from .core import ACTIVE_MAINTENANCE_STATUSES, CATEGORIES, CURRENT_STATUSES, MAINTENANCE_RESULTS, MAINTENANCE_STATUSES, PROGRESS_STATUSES

        errors: list[str] = []
        try:
            snapshot = self._snapshot(*DATA_FILES)
        except (OSError, TypeError, ValueError) as exc:
            return {"ok": False, "errors": [f"store: {exc}"]}

        def error(message: str) -> None:
            if message not in errors:
                errors.append(message)

        def ids(items: Any, label: str) -> dict[str, dict[str, Any]]:
            result: dict[str, dict[str, Any]] = {}
            if not isinstance(items, list):
                error(f"{label}: items must be an array")
                return result
            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    error(f"{label}[{index}]: item must be an object")
                    continue
                value = item.get("id")
                if not isinstance(value, str) or not value:
                    error(f"{label}[{index}]: missing stable id")
                elif value in result:
                    error(f"{label}: duplicate stable id {value}")
                else:
                    result[value] = item
            return result

        for name in DATA_FILES:
            record = snapshot.get(name)
            if not isinstance(record, dict):
                error(f"{name}: record must be an object")
                continue
            if record.get("schema_version") != 1:
                error(f"{name}: schema version must be 1")

        curriculum = snapshot.get("curriculum.json", {})
        dojo = curriculum.get("dojo") if isinstance(curriculum, dict) else None
        dojo_id = dojo.get("id") if isinstance(dojo, dict) else None
        if not isinstance(dojo_id, str) or not dojo_id:
            error("curriculum: dojo id is invalid")
            dojo_id = ""
        for name in DATA_FILES:
            if name != "curriculum.json" and snapshot.get(name, {}).get("dojo_id") != dojo_id:
                error(f"{name}: dojo mismatch")

        phases = curriculum.get("phases") if isinstance(curriculum, dict) else None
        phase_map: dict[str, dict[str, Any]] = {}
        lessons: list[dict[str, Any]] = []
        lesson_map: dict[str, dict[str, Any]] = {}
        lesson_phase_map: dict[str, str] = {}
        if not isinstance(phases, list) or not phases:
            error("curriculum: phases must be a non-empty array")
            phases = []
        for phase_index, phase in enumerate(phases):
            if not isinstance(phase, dict):
                error(f"curriculum.phases[{phase_index}]: phase must be an object")
                continue
            phase_id = phase.get("id")
            if not isinstance(phase_id, str) or not phase_id:
                error(f"curriculum.phases[{phase_index}]: invalid phase id")
            elif phase_id in phase_map:
                error(f"curriculum: duplicate phase id {phase_id}")
            else:
                phase_map[phase_id] = phase
            phase_lessons = phase.get("lessons")
            if not isinstance(phase_lessons, list) or not phase_lessons:
                error(f"curriculum phase {phase_id}: lessons must be a non-empty array")
                continue
            for lesson_index, lesson in enumerate(phase_lessons):
                if not isinstance(lesson, dict):
                    error(f"curriculum {phase_id}[{lesson_index}]: lesson must be an object")
                    continue
                lesson_id = lesson.get("id")
                if not isinstance(lesson_id, str) or not lesson_id:
                    error(f"curriculum {phase_id}[{lesson_index}]: invalid lesson id")
                    continue
                if lesson_id in lesson_map:
                    error(f"curriculum: duplicate lesson id {lesson_id}")
                else:
                    lesson_map[lesson_id] = lesson
                    lessons.append(lesson)
                    lesson_phase_map[lesson_id] = phase_id if isinstance(phase_id, str) else ""
                prerequisites = lesson.get("prerequisites")
                if not isinstance(prerequisites, list) or len({item for item in prerequisites if isinstance(item, str)}) != len(prerequisites) or any(not isinstance(item, str) for item in prerequisites):
                    error(f"lesson {lesson_id}: prerequisite ids are invalid")
                elif any(item not in lesson_map for item in prerequisites):
                    error(f"lesson {lesson_id}: prerequisite is unknown or out of order")
                try:
                    bank = practice_bank(lesson, on_date=date.today(), require_ready=False)
                    expected = 10 if lesson.get("practice_intensity") == "high" else 4
                    if lesson.get("practice_intensity") not in {"standard", "high"} or bank.get("required_per_category") != expected or bank.get("total_questions") != expected * 6:
                        error(f"lesson {lesson_id}: practice count is invalid")
                    categories = bank.get("categories", [])
                    if [item.get("id") for item in categories] != [item[0] for item in CATEGORIES]:
                        error(f"lesson {lesson_id}: practice categories are invalid")
                except (KeyError, TypeError, ValueError) as exc:
                    error(f"lesson {lesson_id}: practice contract invalid ({exc})")
                exercise_ids = [item.get("id") for item in lesson.get("exercises", []) if isinstance(item, dict)] if isinstance(lesson.get("exercises"), list) else []
                if len(exercise_ids) != len(set(exercise_ids)):
                    error(f"lesson {lesson_id}: duplicate exercise id")

        lesson_ids = set(lesson_map)
        ordered_ids = [item.get("id") for item in lessons]
        for index, lesson_id in enumerate(ordered_ids):
            lesson = lesson_map[lesson_id]
            if any(item not in ordered_ids[:index] for item in lesson.get("prerequisites", []) if isinstance(item, str)):
                error(f"lesson {lesson_id}: prerequisite order is invalid")

        state = snapshot.get("state.json", {})
        progress = state.get("lesson_progress") if isinstance(state, dict) else None
        if not isinstance(progress, dict) or set(progress) != lesson_ids:
            error("state: lesson progress ids do not match curriculum")
        for lesson_id, item in (progress.items() if isinstance(progress, dict) else []):
            if not isinstance(item, dict):
                error(f"state progress {lesson_id}: record must be an object")
                continue
            if item.get("status") not in PROGRESS_STATUSES:
                error(f"state progress {lesson_id}: invalid status")
            epoch = item.get("mastery_epoch")
            if isinstance(epoch, bool) or not isinstance(epoch, int) or epoch < 0:
                error(f"state progress {lesson_id}: invalid mastery epoch")
            if item.get("status") == "complete" and not isinstance(item.get("completed_on"), str):
                error(f"state progress {lesson_id}: completed lesson lacks date")
            if item.get("status") not in {"complete", "revalidation_required", "revalidation_preparation_required"} and item.get("completed_on") is not None:
                error(f"state progress {lesson_id}: incomplete lesson has completion date")
        current_id = state.get("current_lesson_id") if isinstance(state, dict) else None
        current_phase = state.get("current_phase_id") if isinstance(state, dict) else None
        if current_id not in lesson_ids or current_phase != lesson_phase_map.get(current_id):
            error("state: current lesson and phase position is invalid")
        if state.get("current_status") not in CURRENT_STATUSES:
            error("state: current status is invalid")
        try:
            pacing(state, date.today())
        except (KeyError, TypeError, ValueError) as exc:
            error(f"state: pacing contract is invalid ({exc})")

        reviews = ids(snapshot.get("reviews.json", {}).get("items"), "reviews")
        attempts = ids(snapshot.get("review_attempts.json", {}).get("items"), "review_attempts")
        submissions = ids(snapshot.get("submissions.json", {}).get("items"), "submissions")
        evaluations = ids(snapshot.get("evaluations.json", {}).get("items"), "evaluations")
        sessions = ids(snapshot.get("practice_sessions.json", {}).get("items"), "practice_sessions")
        for review_id, review in reviews.items():
            source = review.get("source_lesson_id")
            if source not in lesson_ids:
                error(f"review {review_id}: unknown source lesson")
            if isinstance(review.get("stage"), bool) or not isinstance(review.get("stage"), int) or not 0 <= review.get("stage", -1) <= 5:
                error(f"review {review_id}: invalid stage")
            if not isinstance(review.get("due_on"), str):
                error(f"review {review_id}: invalid due date")
        for attempt_id, attempt in attempts.items():
            if attempt.get("review_id") not in reviews:
                error(f"review attempt {attempt_id}: unknown review")
            if attempt.get("rating") is not None and attempt.get("rating") not in RATINGS:
                error(f"review attempt {attempt_id}: invalid rating")

        for submission_id, submission in submissions.items():
            lesson_id = submission.get("lesson_id")
            if lesson_id not in lesson_ids:
                error(f"submission {submission_id}: unknown lesson")
            kind = submission.get("kind")
            if kind not in {"lesson_mastery", "maintenance"}:
                error(f"submission {submission_id}: invalid kind")
            question_ids = submission.get("practice_question_ids")
            snapshots = submission.get("practice_question_snapshots")
            if not isinstance(question_ids, list) or len({item for item in question_ids if isinstance(item, str)}) != len(question_ids) or not all(isinstance(item, str) for item in question_ids):
                error(f"submission {submission_id}: question ids are invalid")
            snapshot_ids = [item.get("id") for item in snapshots if isinstance(item, dict)] if isinstance(snapshots, list) else []
            if not isinstance(snapshots, list) or len(snapshot_ids) != len(set(snapshot_ids)) or len(question_ids) != len(set(question_ids)) or set(snapshot_ids) != set(question_ids):
                error(f"submission {submission_id}: question snapshot ids do not match")
            for item in snapshots if isinstance(snapshots, list) else []:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("prompt"), str) or item.get("digest") != prompt_digest(item.get("id", ""), item.get("prompt", "")):
                    error(f"submission {submission_id}: immutable prompt digest is invalid")
            context_digests = {
                item.get("fixture_context_digest")
                for item in snapshots
                if isinstance(item, dict)
            } if isinstance(snapshots, list) else set()
            lesson = lesson_map.get(lesson_id)
            if len(context_digests) != 1 or lesson is None:
                error(f"submission {submission_id}: fixture context snapshots are inconsistent")
            elif lesson.get("version_sensitive"):
                fixture_digest = next(iter(context_digests))
                if not isinstance(fixture_digest, str) or len(fixture_digest) != 64 or any(
                    character not in "0123456789abcdef" for character in fixture_digest
                ):
                    error(f"submission {submission_id}: version-sensitive fixture context digest is invalid")
            elif next(iter(context_digests)) != lesson.get("preparation", {}).get("context_digest"):
                error(f"submission {submission_id}: fixture context digest does not match its lesson")
            if kind == "maintenance" and submission.get("practice_session_id") not in sessions:
                error(f"submission {submission_id}: maintenance session is missing")

        for evaluation_id, evaluation in evaluations.items():
            submission = submissions.get(evaluation.get("submission_id"))
            if submission is None:
                error(f"evaluation {evaluation_id}: submission is missing")
                continue
            if evaluation.get("kind") not in {"lesson_mastery", "maintenance"} or evaluation.get("kind") != submission.get("kind"):
                error(f"evaluation {evaluation_id}: kind does not match submission")
            if evaluation.get("lesson_id") != submission.get("lesson_id") or submission.get("evaluation_id") != evaluation_id:
                error(f"evaluation {evaluation_id}: reciprocal submission ownership is invalid")
            if evaluation.get("mastery_epoch") != submission.get("mastery_epoch"):
                error(f"evaluation {evaluation_id}: mastery epoch does not match submission")
            if evaluation.get("kind") == "lesson_mastery" and not set(evaluation.get("correct_practice_question_ids", [])) <= set(submission.get("practice_question_ids", [])):
                error(f"evaluation {evaluation_id}: credited question is not in submission")
            if evaluation.get("kind") == "maintenance":
                session = sessions.get(evaluation.get("practice_session_id"))
                results = evaluation.get("question_results")
                expected = {q.get("id") for category in session.get("categories", []) for q in category.get("questions", [])} if isinstance(session, dict) else set()
                if session is None or session.get("lesson_id") != evaluation.get("lesson_id") or submission.get("practice_session_id") != session.get("id") or not isinstance(results, list) or {item.get("question_id") for item in results if isinstance(item, dict)} != expected or any(item.get("result") not in MAINTENANCE_RESULTS for item in results if isinstance(item, dict)):
                    error(f"evaluation {evaluation_id}: maintenance results or links are invalid")

        for session_id, session in sessions.items():
            if session.get("kind") != "maintenance" or session.get("lesson_id") not in lesson_ids or session.get("status") not in MAINTENANCE_STATUSES:
                error(f"practice session {session_id}: structure is invalid")
            size = session.get("questions_per_category")
            if isinstance(size, bool) or size not in {1, 2, 4} or session.get("total_questions") != size * 6:
                error(f"practice session {session_id}: question count is invalid")
            if not isinstance(session.get("categories"), list) or len(session.get("categories", [])) != 6:
                error(f"practice session {session_id}: categories are invalid")
            else:
                category_ids = [category.get("id") for category in session["categories"] if isinstance(category, dict)]
                if category_ids != [item[0] for item in CATEGORIES] or any(
                    not isinstance(category, dict)
                    or not isinstance(category.get("questions"), list)
                    or len(category["questions"]) != size
                    or len({question.get("id") for question in category["questions"] if isinstance(question, dict)}) != size
                    or any(
                        not isinstance(question, dict)
                        or question.get("category") != category.get("id")
                        or not isinstance(question.get("id"), str)
                        or not isinstance(question.get("prompt"), str)
                        or question.get("prompt_digest") != prompt_digest(question.get("id", ""), question.get("prompt", ""))
                        for question in category["questions"]
                    )
                    for category in session["categories"]
                ):
                    error(f"practice session {session_id}: question structure is invalid")
            epoch = session.get("mastery_epoch")
            lesson_progress = progress.get(session.get("lesson_id"), {}) if isinstance(progress, dict) else {}
            if isinstance(epoch, bool) or not isinstance(epoch, int) or epoch < 0:
                error(f"practice session {session_id}: mastery epoch is invalid")
            elif session.get("status") in ACTIVE_MAINTENANCE_STATUSES and epoch != lesson_progress.get("mastery_epoch"):
                error(f"practice session {session_id}: active mastery epoch is stale")
            linked_submission_ids = session.get("submission_ids", []) if isinstance(session.get("submission_ids"), list) else []
            if len(linked_submission_ids) != len({item for item in linked_submission_ids if isinstance(item, str)}):
                error(f"practice session {session_id}: duplicate submission link")
            for submission_id in linked_submission_ids:
                if submission_id not in submissions or submissions[submission_id].get("practice_session_id") != session_id:
                    error(f"practice session {session_id}: submission link is invalid")
            latest = session.get("latest_evaluation_id")
            if latest is not None and (latest not in evaluations or evaluations[latest].get("kind") != "maintenance" or evaluations[latest].get("practice_session_id") != session_id):
                error(f"practice session {session_id}: latest evaluation link is invalid")

        events = state.get("lesson_completion_events", []) if isinstance(state, dict) else []
        if not isinstance(events, list):
            error("state: lesson completion events must be an array")
            events = []
        event_ids: set[str] = set()
        event_evaluation_ids: set[str] = set()
        event_submission_ids: set[str] = set()
        daily_counts: dict[str, int] = {}
        weekly_counts: dict[tuple[int, int], int] = {}
        lesson_event_epochs: dict[str, list[int]] = {}
        lesson_event_dates: dict[str, list[str]] = {}
        for event in events:
            if not isinstance(event, dict):
                error("state: completion event must be an object")
                continue
            event_id = event.get("id")
            if not isinstance(event_id, str) or event_id in event_ids:
                error("state: completion event ids are not unique")
            elif event_id:
                event_ids.add(event_id)
            lesson_id = event.get("lesson_id")
            evaluation = evaluations.get(event.get("evaluation_id"))
            submission = submissions.get(event.get("submission_id"))
            if lesson_id not in lesson_ids or evaluation is None or submission is None:
                error("state: completion event link is invalid")
            elif (
                evaluation.get("kind") != "lesson_mastery"
                or submission.get("kind") != "lesson_mastery"
                or evaluation.get("lesson_id") != lesson_id
                or submission.get("lesson_id") != lesson_id
                or event.get("evaluation_id") != submission.get("evaluation_id")
                or evaluation.get("submission_id") != event.get("submission_id")
                or evaluation.get("completion_event_id") != event_id
                or submission.get("completion_event_id") != event_id
            ):
                error("state: completion event ownership is invalid")
            if event.get("evaluation_id") in event_evaluation_ids or event.get("submission_id") in event_submission_ids:
                error("state: completion links are not single-use")
            event_evaluation_ids.add(event.get("evaluation_id"))
            event_submission_ids.add(event.get("submission_id"))
            epoch = event.get("mastery_epoch")
            if (
                isinstance(epoch, bool)
                or not isinstance(epoch, int)
                or epoch < 1
                or evaluation is not None
                and epoch != evaluation.get("mastery_epoch", -1) + 1
            ):
                error("state: completion event epoch is invalid")
            elif isinstance(lesson_id, str):
                lesson_event_epochs.setdefault(lesson_id, []).append(epoch)
            if event.get("mode") not in {"initial", "revalidation"}:
                error("state: completion event mode is invalid")
            elif isinstance(epoch, int) and (
                (epoch == 1 and event.get("mode") != "initial")
                or (epoch > 1 and event.get("mode") != "revalidation")
            ):
                error("state: completion event mode does not match its epoch")
            raw_date = event.get("date")
            try:
                completed_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
            except (TypeError, ValueError):
                error("state: completion event date is invalid")
            else:
                if completed_date > date.today():
                    error("state: completion event date is in the future")
                daily_counts[raw_date] = daily_counts.get(raw_date, 0) + 1
                week = completed_date.isocalendar()[:2]
                weekly_counts[week] = weekly_counts.get(week, 0) + 1
                if isinstance(lesson_id, str):
                    lesson_event_dates.setdefault(lesson_id, []).append(raw_date)

        policy = state.get("pacing_policy", {}) if isinstance(state, dict) else {}
        daily_limit = policy.get("daily_lesson_limit")
        weekly_limit = policy.get("weekly_lesson_limit")
        if isinstance(daily_limit, int) and not isinstance(daily_limit, bool) and any(
            count > daily_limit for count in daily_counts.values()
        ):
            error("state: daily completion limit was exceeded")
        if isinstance(weekly_limit, int) and not isinstance(weekly_limit, bool) and any(
            count > weekly_limit for count in weekly_counts.values()
        ):
            error("state: weekly completion limit was exceeded")
        if isinstance(progress, dict):
            for lesson_id, lesson_progress in progress.items():
                epochs = sorted(lesson_event_epochs.get(lesson_id, []))
                current_epoch = lesson_progress.get("mastery_epoch")
                if isinstance(current_epoch, int) and current_epoch > 0 and not epochs:
                    error(f"state progress {lesson_id}: mastery epoch lacks completion evidence")
                if epochs and (
                    epochs != list(range(1, max(epochs) + 1))
                    or max(epochs) != current_epoch
                ):
                    error(f"state progress {lesson_id}: completion epochs are inconsistent")
                completed_on = lesson_progress.get("completed_on")
                if completed_on is not None:
                    try:
                        progress_date = datetime.strptime(completed_on, "%Y-%m-%d").date()
                    except (TypeError, ValueError):
                        error(f"state progress {lesson_id}: completion date is invalid")
                    else:
                        if progress_date > date.today():
                            error(f"state progress {lesson_id}: completion date is in the future")
                    dates = lesson_event_dates.get(lesson_id, [])
                    if dates != sorted(dates):
                        error(f"state progress {lesson_id}: completion dates are out of order")
                    if not dates or completed_on != dates[-1]:
                        error(f"state progress {lesson_id}: completion date lacks matching evidence")
        capstone = snapshot.get("capstone.json", {})
        subsystems = capstone.get("subsystems") if isinstance(capstone, dict) else None
        if not isinstance(subsystems, list):
            error("capstone: subsystems must be an array")
        else:
            capstone_ids: set[str] = set()
            for item in subsystems:
                phase_id = item.get("phase_id", item.get("id")) if isinstance(item, dict) else None
                if not isinstance(item, dict) or not isinstance(item.get("id"), str) or item.get("id") in capstone_ids or phase_id not in phase_map:
                    error("capstone: subsystem id or phase link is invalid")
                if isinstance(item, dict):
                    capstone_ids.add(item.get("id"))
        return {"ok": not errors, "errors": errors}
