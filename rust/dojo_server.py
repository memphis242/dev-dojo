#!/usr/bin/env python3
"""Dependency-free local web server for the Rust Dojo."""

from __future__ import annotations

import argparse
import fcntl
import json
import mimetypes
import os
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

if __package__:
    from . import dojo_core
else:
    import dojo_core



ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
SHARED_WEB_DIR = ROOT.parent / "web_shared"
DATA_DIR = ROOT / "data"
MAX_BODY_BYTES = 256 * 1024
DATA_LOCK = threading.Lock()
TRANSACTION_FILES = {
    "state.json",
    "reviews.json",
    "review_attempts.json",
    "submissions.json",
    "evaluations.json",
    "practice_sessions.json",
}


def read_json(name: str):
    with (DATA_DIR / name).open(encoding="utf-8") as source:
        return json.load(source)


def write_json(name: str, value) -> None:
    target = DATA_DIR / name
    temporary = target.with_suffix(target.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as destination:
        json.dump(value, destination, indent=2, ensure_ascii=False)
        destination.write("\n")
        destination.flush()
        os.fsync(destination.fileno())
    temporary.replace(target)


def fsync_data_directory() -> None:
    descriptor = os.open(DATA_DIR, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def recover_interrupted_transaction() -> None:
    journal_path = DATA_DIR / ".transaction-journal.json"
    if not journal_path.exists():
        return
    journal = read_json(".transaction-journal.json")
    if journal.get("status") == "prepared":
        snapshots = journal.get("snapshots")
        if not isinstance(snapshots, dict):
            raise ValueError("transaction journal is missing snapshots")
        for name, value in snapshots.items():
            if name not in TRANSACTION_FILES:
                raise ValueError("transaction journal contains an unknown data file")
            write_json(name, value)
    journal_path.unlink()
    fsync_data_directory()


@contextmanager
def data_transaction(*names: str):
    """Serialize and recover a mutation spanning one or more JSON ledgers."""

    touched = tuple(dict.fromkeys(names))
    if not touched or any(name not in TRANSACTION_FILES for name in touched):
        raise ValueError("transaction must name known mutable data files")
    with DATA_LOCK:
        lock_path = DATA_DIR / ".dojo-data.lock"
        with lock_path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            recover_interrupted_transaction()
            journal = {
                "status": "prepared",
                "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "snapshots": {name: read_json(name) for name in touched},
            }
            write_json(".transaction-journal.json", journal)
            fsync_data_directory()
            try:
                yield
            except BaseException:
                for name, value in journal["snapshots"].items():
                    write_json(name, value)
                (DATA_DIR / ".transaction-journal.json").unlink()
                fsync_data_directory()
                raise
            else:
                journal["status"] = "committed"
                write_json(".transaction-journal.json", journal)
                fsync_data_directory()
                (DATA_DIR / ".transaction-journal.json").unlink()
                fsync_data_directory()
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def read_data_snapshot(*names: str) -> dict[str, object]:
    """Recover if needed and read related mutable ledgers under one process-wide lock."""

    requested = tuple(dict.fromkeys(names))
    if not requested or any(name not in TRANSACTION_FILES for name in requested):
        raise ValueError("snapshot must name known mutable data files")
    with DATA_LOCK:
        lock_path = DATA_DIR / ".dojo-data.lock"
        with lock_path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                recover_interrupted_transaction()
                return {name: read_json(name) for name in requested}
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def load_curriculum() -> dict:
    """Load the base curriculum plus stable dependency-lesson insertions."""

    curriculum = read_json("curriculum.json")
    extension_path = DATA_DIR / "dependency_lessons.json"
    if not extension_path.exists():
        raise ValueError("required dependency curriculum data/dependency_lessons.json is missing")
    extension = read_json("dependency_lessons.json")
    if extension.get("schema_version") != 1 or extension.get("practice_id_version") != 1:
        raise ValueError("unsupported dependency curriculum schema or practice ID version")
    curriculum["dependency_selection_policy"] = extension["selection_policy"]
    lessons_by_phase = {phase["id"]: phase["lessons"] for phase in curriculum["phases"]}
    for insertion in extension["insertions"]:
        phase_lessons = lessons_by_phase[insertion["phase_id"]]
        anchor_index = next(
            (index for index, lesson in enumerate(phase_lessons) if lesson["id"] == insertion["after_lesson_id"]),
            None,
        )
        if anchor_index is None:
            raise ValueError(f"dependency lesson anchor not found: {insertion['after_lesson_id']}")
        lesson = insertion["lesson"]
        lesson.setdefault("practice_id_version", extension["practice_id_version"])
        lesson["teaching"] = [*lesson["teaching"], *(dict(block) for block in extension["teaching_protocol"])]
        if any(candidate["id"] == lesson["id"] for candidate in all_lessons(curriculum)):
            raise ValueError(f"duplicate dependency lesson ID: {lesson['id']}")
        phase_lessons.insert(anchor_index + 1, lesson)
    for lesson_id, prerequisites in extension.get("prerequisite_overrides", {}).items():
        lesson = find_lesson(curriculum, lesson_id)
        if lesson is None:
            raise ValueError(f"prerequisite override lesson not found: {lesson_id}")
        lesson["prerequisites"] = prerequisites
    for lesson_id, metadata in extension.get("lesson_metadata_overrides", {}).items():
        lesson = find_lesson(curriculum, lesson_id)
        if lesson is None:
            raise ValueError(f"metadata override lesson not found: {lesson_id}")
        for key, value in metadata.items():
            if key == "mastery_gate_additions":
                if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
                    raise ValueError(f"invalid mastery gate additions for {lesson_id}")
                lesson["mastery_gate"] = [*lesson["mastery_gate"], *value]
            elif key == "practice_intensity":
                lesson[key] = value
            else:
                raise ValueError(f"unsupported curriculum metadata override: {key}")
    for lesson in all_lessons(curriculum):
        if lesson.get("practice_id_version") is not None:
            lesson["practice_fixture_status"] = (
                "ready" if dojo_core.dependency_practice_ready(lesson) else "requires_preparation"
            )
    validate_curriculum(curriculum)
    return curriculum


def all_lessons(curriculum: dict) -> list[dict]:
    return [lesson for phase in curriculum["phases"] for lesson in phase["lessons"]]


def find_lesson(curriculum: dict, lesson_id: str) -> dict | None:
    return next((item for item in all_lessons(curriculum) if item["id"] == lesson_id), None)


def validate_curriculum(curriculum: dict) -> None:
    """Assert the runtime ordering and identity contract for the effective curriculum."""

    lessons = all_lessons(curriculum)
    if not lessons:
        raise ValueError("curriculum must contain lessons")
    seen_lessons: set[str] = set()
    seen_exercises: set[str] = set()
    required_fields = {
        "id",
        "title",
        "duration",
        "prerequisites",
        "objectives",
        "topics",
        "backend_connection",
        "exercises",
        "mastery_gate",
    }
    previous_lesson_id = None
    for lesson in lessons:
        missing_fields = required_fields - set(lesson)
        if missing_fields:
            raise ValueError(f"{lesson.get('id', 'unknown lesson')} is missing fields: {sorted(missing_fields)}")
        lesson_id = lesson["id"]
        if lesson_id in seen_lessons:
            raise ValueError(f"duplicate lesson ID: {lesson_id}")
        if not set(lesson["prerequisites"]).issubset(seen_lessons):
            raise ValueError(f"{lesson_id} has a missing or forward prerequisite")
        if previous_lesson_id is not None and previous_lesson_id not in lesson["prerequisites"]:
            raise ValueError(f"{lesson_id} can bypass the immediately preceding lesson {previous_lesson_id}")
        if not lesson["objectives"] or not lesson["topics"] or not lesson["exercises"]:
            raise ValueError(f"{lesson_id} has empty required teaching content")
        if lesson.get("practice_id_version") is not None and not lesson.get("teaching"):
            raise ValueError(f"versioned dependency lesson {lesson_id} must include teaching material")
        if lesson.get("practice_fixture_status") == "ready" and not dojo_core.dependency_practice_ready(lesson):
            raise ValueError(f"versioned dependency lesson {lesson_id} has invalid practice fixtures")
        for exercise in lesson["exercises"]:
            exercise_id = exercise.get("id")
            if not exercise_id or exercise_id in seen_exercises:
                raise ValueError(f"missing or duplicate exercise ID in {lesson_id}")
            seen_exercises.add(exercise_id)
        seen_lessons.add(lesson_id)
        previous_lesson_id = lesson_id


def normalize_mastery_epochs(state: dict) -> bool:
    """Give legacy completed lessons an explicit first mastery epoch."""

    changed = False
    for progress in state.get("lesson_progress", {}).values():
        if (progress.get("status") == "complete" or progress.get("completed_on")) and "mastery_epoch" not in progress:
            progress["mastery_epoch"] = 1
            changed = True
    return changed


def lesson_assignment_status(lesson: dict, previous_status: str | None = None) -> str:
    """Return the actionable or preparation-blocked status for one required lesson."""

    revalidation = previous_status in {"revalidation_required", "revalidation_preparation_required"}
    if revalidation:
        return "revalidation_required" if dojo_core.dependency_practice_ready(lesson) else "revalidation_preparation_required"
    return "available" if dojo_core.dependency_practice_ready(lesson) else "content_preparation_required"


def reconcile_curriculum_position(state: dict, curriculum: dict) -> bool:
    """Move a legacy state to the earliest newly required lesson, preserving history."""

    changed = normalize_mastery_epochs(state)
    lessons = all_lessons(curriculum)
    lesson_ids = [lesson["id"] for lesson in lessons]
    current_lesson_id = state.get("current_lesson_id")
    current_index = lesson_ids.index(current_lesson_id) if current_lesson_id in lesson_ids else len(lessons) - 1
    required = next(
        (
            lesson
            for lesson in lessons[: current_index + 1]
            if state.get("lesson_progress", {}).get(lesson["id"], {}).get("status") != "complete"
        ),
        None,
    )
    if required is None:
        return changed
    progress = state.setdefault("lesson_progress", {}).setdefault(
        required["id"],
        {
            "status": "available",
            "attempts": 0,
            "best_score_percent": None,
            "completed_on": None,
        },
    )
    assigned_status = lesson_assignment_status(required, progress.get("status"))
    if progress.get("status") != assigned_status:
        progress["status"] = assigned_status
        changed = True
    if required["id"] == current_lesson_id:
        preserve_ready_action = (
            progress["status"] == "available"
            and state.get("current_status") == "ready"
            and isinstance(state.get("next_action"), str)
            and bool(state["next_action"].strip())
        )
        if preserve_ready_action:
            if changed:
                state["last_updated"] = date.today().isoformat()
            return changed
        if state.get("current_status") != progress["status"]:
            state["current_status"] = progress["status"]
            changed = True
        desired_action = (
            f"Begin {required['id']}: {required['title']}."
            if progress["status"] not in {"content_preparation_required", "revalidation_preparation_required"}
            else f"Trainer preparation is required before {required['id']}: {required['title']} can begin."
        )
        if state.get("next_action") != desired_action:
            state["next_action"] = desired_action
            changed = True
        if changed:
            state["last_updated"] = date.today().isoformat()
        return changed
    phase = next(
        phase for phase in curriculum["phases"] if any(lesson["id"] == required["id"] for lesson in phase["lessons"])
    )
    previous_lesson_id = current_lesson_id
    state["current_lesson_id"] = required["id"]
    state["current_phase_id"] = phase["id"]
    state["current_status"] = progress["status"]
    state["next_action"] = (
        f"Complete newly required {required['id']}: {required['title']}, then resume {previous_lesson_id}."
        if progress["status"] not in {"content_preparation_required", "revalidation_preparation_required"}
        else f"Trainer preparation is required before newly required {required['id']}: {required['title']} can begin."
    )
    state["last_updated"] = date.today().isoformat()
    return True


def reconciled_state(curriculum: dict) -> dict:
    with data_transaction("state.json"):
        state = read_json("state.json")
        if reconcile_curriculum_position(state, curriculum):
            write_json("state.json", state)
        return state


def public_reviews(reviews: list[dict]) -> list[dict]:
    return [{key: value for key, value in review.items() if key != "expected_points"} for review in reviews]


def public_practice_session(session: dict) -> dict:
    """Return an immutable maintenance-practice snapshot without trainer evidence."""

    public_fields = {
        "id",
        "kind",
        "lesson_id",
        "mastery_epoch",
        "sequence",
        "generator_version",
        "created_at",
        "status",
        "questions_per_category",
        "total_questions",
        "latest_evaluation_id",
        "superseded_at",
    }
    public = {key: value for key, value in session.items() if key in public_fields}
    public["categories"] = []
    for category in session["categories"]:
        public_category = {
            key: value for key, value in category.items() if key in {"id", "title", "description"}
        }
        public_category["questions"] = [
            {
                key: value
                for key, value in question.items()
                if key in {"id", "category", "prompt", "concept_ids"}
            }
            for question in category["questions"]
        ]
        public["categories"].append(public_category)
    return public


def practice_question_snapshots(lesson: dict, question_ids: list[str]) -> list[dict]:
    """Capture the immutable meaning of mastery questions selected in one submission."""

    questions = {
        question["id"]: question
        for category in dojo_core.build_practice_bank(lesson)["categories"]
        for question in category["questions"]
    }
    unique_ids = sorted(set(question_ids))
    if not set(unique_ids).issubset(questions):
        raise ValueError("unknown practice question for this lesson")
    return [
        {
            "id": question_id,
            "category": questions[question_id]["category"],
            "prompt": questions[question_id]["prompt"],
            "digest": dojo_core.practice_prompt_digest(question_id, questions[question_id]["prompt"]),
            "fixture_context_digest": dojo_core.dependency_fixture_context_digest(lesson),
        }
        for question_id in unique_ids
    ]


def credited_mastery_question_ids(
    lesson: dict,
    submissions: list[dict],
    evaluations: list[dict],
    mastery_epoch: int,
) -> set[str]:
    """Return only credits backed by an exact current prompt snapshot and ownership chain."""

    current_questions = {
        question["id"]: question
        for category in dojo_core.build_practice_bank(lesson)["categories"]
        for question in category["questions"]
    }
    submissions_by_id = {submission.get("id"): submission for submission in submissions}
    current_context_digest = dojo_core.dependency_fixture_context_digest(lesson)
    credited: set[str] = set()
    for evaluation in evaluations:
        if (
            evaluation.get("lesson_id") != lesson["id"]
            or evaluation.get("kind", "lesson_mastery") != "lesson_mastery"
            or evaluation.get("mastery_epoch", 1) != mastery_epoch
        ):
            continue
        submission = submissions_by_id.get(evaluation.get("submission_id"))
        if (
            submission is None
            or submission.get("kind", "lesson_mastery") != "lesson_mastery"
            or submission.get("lesson_id") != lesson["id"]
            or submission.get("mastery_epoch") != mastery_epoch
            or submission.get("status") != "evaluated"
            or submission.get("evaluation_id") != evaluation.get("id")
            or submission.get("exercise_id") != evaluation.get("exercise_id")
        ):
            continue
        snapshots = submission.get("practice_question_snapshots")
        credits = evaluation.get("correct_practice_question_ids", [])
        if (
            not isinstance(snapshots, list)
            or not isinstance(credits, list)
            or any(not isinstance(question_id, str) for question_id in credits)
        ):
            continue
        exact_snapshot_ids = {
            snapshot.get("id")
            for snapshot in snapshots
            if isinstance(snapshot, dict)
            and isinstance(snapshot.get("id"), str)
            and snapshot.get("id") in current_questions
            and snapshot.get("prompt") == current_questions[snapshot["id"]]["prompt"]
            and snapshot.get("digest")
            == dojo_core.practice_prompt_digest(snapshot["id"], current_questions[snapshot["id"]]["prompt"])
            and snapshot.get("fixture_context_digest") == current_context_digest
        }
        credited.update(set(credits) & exact_snapshot_ids)
    return credited


def maintenance_practice_payload(offset: int = 0, limit: int = 12) -> dict:
    if offset < 0 or limit < 1 or limit > 50:
        raise ValueError("maintenance history offset or limit is out of range")
    curriculum = load_curriculum()
    reconciled_state(curriculum)
    snapshot = read_data_snapshot("state.json", "practice_sessions.json")
    state = snapshot["state.json"]
    sessions = snapshot["practice_sessions.json"]
    active_statuses = {"open", "pending", "needs_evidence"}
    active_sessions = [session for session in reversed(sessions) if session.get("status") in active_statuses]
    active_lesson_ids = {session["lesson_id"] for session in active_sessions}
    eligible = [
        {
            "id": lesson["id"],
            "title": lesson["title"],
            "has_active_session": lesson["id"] in active_lesson_ids,
        }
        for lesson in all_lessons(curriculum)
        if state.get("lesson_progress", {}).get(lesson["id"], {}).get("status") == "complete"
    ]
    closed_sessions = [session for session in reversed(sessions) if session.get("status") not in active_statuses]
    return {
        "eligible_lessons": eligible,
        "active_sessions": [public_practice_session(session) for session in active_sessions],
        "sessions": [
            public_practice_session(session)
            for session in closed_sessions[offset : offset + limit]
        ],
        "active_session_count": len(active_sessions),
        "session_count": len(closed_sessions),
        "history_offset": offset,
        "history_limit": limit,
        "has_more_sessions": offset + limit < len(closed_sessions),
        "pacing": dojo_core.lesson_pacing(state, date.today()),
        "policy": {
            "counts_toward_completion_quota": False,
            "can_unlock_lessons": False,
            "retention_failure_triggers_rollback": True,
        },
    }


def supersede_stale_practice_sessions(impacted_lesson_ids: list[str]) -> None:
    """Close maintenance sessions whose source mastery has been revoked."""

    sessions = read_json("practice_sessions.json")
    changed = False
    for session in sessions:
        if session["lesson_id"] in impacted_lesson_ids and session["status"] in {
            "open",
            "pending",
            "needs_evidence",
        }:
            session["status"] = "superseded"
            session["superseded_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            changed = True
    if changed:
        write_json("practice_sessions.json", sessions)


def activity_payload(state: dict, submissions: list[dict], evaluations: list[dict], attempts: list[dict]) -> dict:
    """Aggregate actual dojo activity into a 53-week calendar."""

    counts: dict[str, int] = {}

    def record(raw_date: str | None) -> None:
        if not raw_date:
            return
        try:
            day = date.fromisoformat(raw_date[:10]).isoformat()
        except ValueError:
            return
        counts[day] = counts.get(day, 0) + 1

    for entry in state.get("session_log", []):
        record(entry.get("date"))
    for entry in state.get("lesson_completion_events", []):
        record(entry.get("date"))
    for entry in submissions:
        record(entry.get("submitted_at"))
    for entry in evaluations:
        record(entry.get("evaluated_at"))
    for entry in attempts:
        record(entry.get("attempted_at"))

    today = date.today()
    days_since_sunday = (today.weekday() + 1) % 7
    start = today - timedelta(days=days_since_sunday + 52 * 7)
    days = []
    cursor = start
    while cursor <= today:
        count = counts.get(cursor.isoformat(), 0)
        level = 0 if count == 0 else 1 if count == 1 else 2 if count == 2 else 3 if count <= 4 else 4
        days.append({"date": cursor.isoformat(), "count": count, "level": level})
        cursor += timedelta(days=1)

    streak = 0
    cursor = today
    while counts.get(cursor.isoformat(), 0) > 0:
        streak += 1
        cursor -= timedelta(days=1)

    return {
        "days": days,
        "total_events": sum(counts.get(item["date"], 0) for item in days),
        "active_days": sum(1 for item in days if item["count"] > 0),
        "current_streak": streak,
    }


def rollback_to_lesson(state: dict, curriculum: dict, lesson_id: str, review_id: str) -> dict:
    """Revoke forward progression after an incorrect recall."""

    normalize_mastery_epochs(state)
    lessons = all_lessons(curriculum)
    lesson_ids = [lesson["id"] for lesson in lessons]
    if lesson_id not in lesson_ids:
        raise ValueError("review source lesson no longer exists")
    requested_index = lesson_ids.index(lesson_id)
    active_indices = [
        index
        for index, candidate in enumerate(lessons)
        if state.get("lesson_progress", {}).get(candidate["id"], {}).get("status")
        in {"revalidation_required", "revalidation_preparation_required"}
    ]
    revalidation_index = min([requested_index, *active_indices]) if active_indices else requested_index
    revalidation_lesson_id = lesson_ids[revalidation_index]
    impacted = []
    for candidate in lessons[revalidation_index:]:
        progress = state.get("lesson_progress", {}).get(candidate["id"])
        if progress and (progress.get("status") == "complete" or progress.get("completed_on")):
            progress["status"] = lesson_assignment_status(candidate, "revalidation_required")
            progress["revalidation_reason"] = f"Incorrect recall on {review_id}"
            impacted.append(candidate["id"])

    revalidation_progress = state.get("lesson_progress", {}).get(revalidation_lesson_id)
    if revalidation_progress is None or not revalidation_progress.get("completed_on"):
        raise ValueError("review rollback source must have prior completion evidence")
    revalidation_progress["status"] = lesson_assignment_status(
        lessons[revalidation_index],
        "revalidation_required",
    )
    revalidation_progress["revalidation_reason"] = f"Incorrect recall on {review_id}"
    if revalidation_lesson_id not in impacted:
        impacted.insert(0, revalidation_lesson_id)

    position_index = revalidation_index
    current_lesson_id = state.get("current_lesson_id")
    if current_lesson_id in lesson_ids:
        current_index = lesson_ids.index(current_lesson_id)
        current_progress = state.get("lesson_progress", {}).get(current_lesson_id, {})
        current_is_unfinished = current_progress.get("status") not in {
            "complete",
            "revalidation_required",
            "revalidation_preparation_required",
        }
        if current_is_unfinished and current_index < position_index:
            position_index = current_index
    effective_lesson_id = lesson_ids[position_index]
    effective_progress = state.get("lesson_progress", {}).get(effective_lesson_id, {})

    phase = next(
        phase
        for phase in curriculum["phases"]
        if any(item["id"] == effective_lesson_id for item in phase["lessons"])
    )
    state["current_phase_id"] = phase["id"]
    state["current_lesson_id"] = effective_lesson_id
    state["current_status"] = effective_progress.get("status", "revalidation_required")
    state["next_action"] = (
        f"Revalidate {effective_lesson_id} after an incorrect review, then revalidate each affected later lesson in order."
        if position_index == revalidation_index
        else f"Complete {effective_lesson_id} before revalidating {revalidation_lesson_id} and each affected later lesson."
    )
    rollback = {
        "date": date.today().isoformat(),
        "review_id": review_id,
        "source_lesson_id": effective_lesson_id,
        "requested_source_lesson_id": lesson_id,
        "revalidation_source_lesson_id": revalidation_lesson_id,
        "impacted_lesson_ids": impacted,
    }
    state.setdefault("rollbacks", []).append(rollback)
    state["last_updated"] = date.today().isoformat()
    return rollback


def dashboard_payload() -> dict:
    curriculum = load_curriculum()
    reconciled_state(curriculum)
    snapshot = read_data_snapshot(
        "state.json",
        "reviews.json",
        "submissions.json",
        "evaluations.json",
        "review_attempts.json",
        "practice_sessions.json",
    )
    state = snapshot["state.json"]
    reviews = snapshot["reviews.json"]
    submissions = snapshot["submissions.json"]
    evaluations = snapshot["evaluations.json"]
    attempts = snapshot["review_attempts.json"]
    sessions = snapshot["practice_sessions.json"]
    today = date.today().isoformat()
    current = find_lesson(curriculum, state["current_lesson_id"])
    due = [item for item in reviews if item["active"] and item["due_on"] <= today]
    upcoming = [item for item in reviews if item["active"] and item["due_on"] > today]
    return {
        "today": today,
        "state": state,
        "current_lesson": current,
        "due_reviews": public_reviews(due),
        "upcoming_review_count": len(upcoming),
        "pending_submissions": [item for item in submissions if item["status"] == "pending"],
        "latest_evaluations": evaluations[-3:][::-1],
        "pacing": dojo_core.lesson_pacing(state, date.today()),
        "activity": activity_payload(state, submissions, evaluations, attempts),
        "maintenance_practice": {
            "eligible_lesson_count": sum(
                1
                for progress in state.get("lesson_progress", {}).values()
                if progress.get("status") == "complete"
            ),
            "pending_session_count": sum(
                1
                for session in sessions
                if session.get("status") in {"open", "pending", "needs_evidence"}
            ),
        },
    }


class DojoHandler(BaseHTTPRequestHandler):
    server_version = "RustDojo/1.0"

    def log_message(self, format_string: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] {format_string % args}")

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
        )
        super().end_headers()

    def send_json(self, value, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def send_error_json(self, status: HTTPStatus, message: str) -> None:
        self.send_json({"error": message}, status)

    def read_body(self) -> dict:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ValueError("Content-Length is required")
        length = int(raw_length)
        if length > MAX_BODY_BYTES:
            raise ValueError("request body is too large")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/health":
                self.send_json({"status": "ok", "date": date.today().isoformat()})
            elif path == "/api/dashboard":
                self.send_json(dashboard_payload())
            elif path == "/api/curriculum":
                self.send_json(load_curriculum())
            elif path == "/api/state":
                curriculum = load_curriculum()
                self.send_json(reconciled_state(curriculum))
            elif path == "/api/capstone":
                self.send_json(read_json("capstone.json"))
            elif path == "/api/maintenance-practice":
                try:
                    query = parse_qs(parsed.query)
                    offset = int(query.get("offset", ["0"])[0])
                    limit = int(query.get("limit", ["12"])[0])
                    payload = maintenance_practice_payload(offset, limit)
                except ValueError as error:
                    self.send_error_json(HTTPStatus.BAD_REQUEST, str(error))
                    return
                self.send_json(payload)
            elif path.startswith("/api/maintenance-practice/"):
                session_id = unquote(path.removeprefix("/api/maintenance-practice/"))
                session = next(
                    (
                        item
                        for item in read_data_snapshot("practice_sessions.json")["practice_sessions.json"]
                        if item["id"] == session_id
                    ),
                    None,
                )
                if session is None:
                    self.send_error_json(HTTPStatus.NOT_FOUND, "practice session not found")
                else:
                    self.send_json(public_practice_session(session))
            elif path.startswith("/api/practice/"):
                lesson_id = unquote(path.removeprefix("/api/practice/"))
                curriculum = load_curriculum()
                lesson = find_lesson(curriculum, lesson_id)
                if lesson is None:
                    self.send_error_json(HTTPStatus.NOT_FOUND, "lesson not found")
                else:
                    bank = dojo_core.build_practice_bank(lesson)
                    snapshot = read_data_snapshot("state.json", "submissions.json", "evaluations.json")
                    state = snapshot["state.json"]
                    progress = state.get("lesson_progress", {}).get(lesson_id, {})
                    evidence_epoch = (
                        progress.get("mastery_epoch", 1)
                        if progress.get("status") == "complete"
                        else progress.get("mastery_epoch", 0) + 1
                    )
                    mastered = credited_mastery_question_ids(
                        lesson,
                        snapshot["submissions.json"],
                        snapshot["evaluations.json"],
                        evidence_epoch,
                    )
                    for category in bank["categories"]:
                        for question in category["questions"]:
                            question["mastered"] = question["id"] in mastered
                        category["mastered_count"] = sum(
                            1 for question in category["questions"] if question["mastered"]
                        )
                    bank["mastered_total"] = sum(
                        category["mastered_count"] for category in bank["categories"]
                    )
                    self.send_json(bank)
            elif path == "/api/reviews":
                reviews = read_data_snapshot("reviews.json")["reviews.json"]
                self.send_json(public_reviews(reviews))
            elif path == "/api/evaluation-workflow":
                snapshot = read_data_snapshot("submissions.json", "evaluations.json")
                self.send_json(
                    {
                        "submissions": snapshot["submissions.json"],
                        "evaluations": snapshot["evaluations.json"],
                    }
                )
            elif path == "/api/submissions":
                self.send_json(read_data_snapshot("submissions.json")["submissions.json"])
            elif path == "/api/evaluations":
                self.send_json(read_data_snapshot("evaluations.json")["evaluations.json"])
            elif path.startswith("/api/"):
                self.send_error_json(HTTPStatus.NOT_FOUND, "API route not found")
            else:
                self.serve_static(path)
        except (OSError, json.JSONDecodeError, ValueError) as error:
            self.send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(error))

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self.read_body()
            if path == "/api/submissions":
                self.create_submission(body)
            elif path == "/api/maintenance-practice":
                self.create_maintenance_practice(body)
            elif path == "/api/review-attempts":
                self.create_review_attempt(body)
            elif path.startswith("/api/review-attempts/") and path.endswith("/rate"):
                attempt_id = path.removeprefix("/api/review-attempts/").removesuffix("/rate")
                self.rate_review_attempt(attempt_id, body)
            else:
                self.send_error_json(HTTPStatus.NOT_FOUND, "API route not found")
        except (json.JSONDecodeError, TypeError, ValueError) as error:
            self.send_error_json(HTTPStatus.BAD_REQUEST, str(error))
        except OSError as error:
            self.send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(error))

    def create_submission(self, body: dict) -> None:
        kind = body.get("kind", "lesson_mastery")
        if kind == "maintenance":
            self.create_maintenance_submission(body)
            return
        if kind != "lesson_mastery":
            raise ValueError("kind must be lesson_mastery or maintenance")
        lesson_id = require_text(body, "lesson_id", 32)
        exercise_id = require_text(body, "exercise_id", 64)
        path = require_text(body, "path", 240)
        command_results = require_text(body, "command_results", 12_000)
        explanation = require_text(body, "explanation", 24_000)
        practice_question_ids = body.get("practice_question_ids", [])
        if not isinstance(practice_question_ids, list) or any(not isinstance(item, str) for item in practice_question_ids):
            raise ValueError("practice_question_ids must be a list of strings")
        if Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError("path must be a repository-relative path")

        curriculum = load_curriculum()
        lesson = find_lesson(curriculum, lesson_id)
        if lesson is None:
            raise ValueError("unknown lesson")
        if not dojo_core.dependency_practice_ready(lesson):
            raise ValueError("dependency lesson practice fixtures must be prepared for current crate APIs first")
        valid_exercises = {item["id"] for item in lesson.get("exercises", [])}
        if exercise_id not in valid_exercises:
            raise ValueError("unknown exercise for this lesson")
        snapshots = practice_question_snapshots(lesson, practice_question_ids)

        with data_transaction("state.json", "submissions.json"):
            state = read_json("state.json")
            progress = state.get("lesson_progress", {}).get(lesson_id, {})
            if state.get("current_lesson_id") != lesson_id or progress.get("status") not in {
                "available",
                "revalidation_required",
            }:
                raise ValueError("lesson mastery submissions are limited to the current assigned lesson")
            now = datetime.now().astimezone().isoformat(timespec="seconds")
            submission = {
                "id": f"submission-{uuid.uuid4().hex[:12]}",
                "kind": "lesson_mastery",
                "mastery_epoch": progress.get("mastery_epoch", 0) + 1,
                "lesson_id": lesson_id,
                "exercise_id": exercise_id,
                "path": path,
                "command_results": command_results,
                "explanation": explanation,
                "practice_question_ids": sorted(set(practice_question_ids)),
                "practice_question_snapshots": snapshots,
                "submitted_at": now,
                "status": "pending",
            }
            submissions = read_json("submissions.json")
            submissions.append(submission)
            write_json("submissions.json", submissions)
        self.send_json(submission, HTTPStatus.CREATED)

    def create_maintenance_practice(self, body: dict) -> None:
        lesson_id = require_text(body, "lesson_id", 32)
        questions_per_category = body.get("questions_per_category", 1)
        if not isinstance(questions_per_category, int) or isinstance(questions_per_category, bool):
            raise ValueError("questions_per_category must be an integer")
        curriculum = load_curriculum()
        lesson = find_lesson(curriculum, lesson_id)
        if lesson is None:
            raise ValueError("unknown lesson")
        with data_transaction("state.json", "practice_sessions.json"):
            state = read_json("state.json")
            progress = state.get("lesson_progress", {}).get(lesson_id, {})
            if progress.get("status") != "complete":
                raise ValueError("fresh practice is available only for currently completed lessons")
            if normalize_mastery_epochs(state):
                write_json("state.json", state)
                progress = state["lesson_progress"][lesson_id]
            sessions = read_json("practice_sessions.json")
            if any(
                session["lesson_id"] == lesson_id
                and session.get("status") in {"open", "pending", "needs_evidence"}
                for session in sessions
            ):
                raise ValueError("finish the active practice round for this lesson before generating another")
            sequence = 1 + max(
                (session.get("sequence", 0) for session in sessions if session["lesson_id"] == lesson_id),
                default=0,
            )
            generated = dojo_core.build_maintenance_practice_set(lesson, sequence, questions_per_category)
            fixed_prompts = {
                question["prompt"].strip().casefold()
                for category in dojo_core.build_practice_bank(lesson)["categories"]
                for question in category["questions"]
            }
            historical_prompts = {
                question["prompt"].strip().casefold()
                for session in sessions
                if session["lesson_id"] == lesson_id
                for category in session["categories"]
                for question in category["questions"]
            }
            generated_prompts = {
                question["prompt"].strip().casefold()
                for category in generated["categories"]
                for question in category["questions"]
            }
            assert len(generated_prompts) == generated["total_questions"]
            if generated_prompts & (fixed_prompts | historical_prompts):
                raise ValueError("fresh-practice generator produced a repeated prompt")
            now = datetime.now().astimezone().isoformat(timespec="seconds")
            session = {
                "id": f"MPS-{lesson_id}-{sequence:06d}",
                "kind": "maintenance",
                "lesson_id": lesson_id,
                "mastery_epoch": progress["mastery_epoch"],
                "sequence": sequence,
                "generator_version": generated["generator_version"],
                "created_at": now,
                "status": "open",
                "questions_per_category": questions_per_category,
                "total_questions": generated["total_questions"],
                "categories": generated["categories"],
                "submission_ids": [],
                "latest_evaluation_id": None,
            }
            sessions.append(session)
            write_json("practice_sessions.json", sessions)
        self.send_json(public_practice_session(session), HTTPStatus.CREATED)

    def create_maintenance_submission(self, body: dict) -> None:
        session_id = require_text(body, "practice_session_id", 80)
        lesson_id = require_text(body, "lesson_id", 32)
        explanation = require_text(body, "explanation", 48_000)
        command_results = require_text(body, "command_results", 12_000)
        raw_path = body.get("path", "")
        if not isinstance(raw_path, str) or len(raw_path) > 240:
            raise ValueError("path must be text no longer than 240 characters")
        path = raw_path.strip()
        if path and (Path(path).is_absolute() or ".." in Path(path).parts):
            raise ValueError("path must be a repository-relative path")
        answers = body.get("answers")
        if not isinstance(answers, dict) or any(
            not isinstance(question_id, str) or not isinstance(answer, str) or not answer.strip()
            for question_id, answer in answers.items()
        ):
            raise ValueError("answers must map every question ID to a non-empty text answer")
        stale_message = None
        submission = None
        with data_transaction("state.json", "submissions.json", "practice_sessions.json"):
            sessions = read_json("practice_sessions.json")
            session = next((item for item in sessions if item["id"] == session_id), None)
            if session is None or session["lesson_id"] != lesson_id:
                raise ValueError("unknown practice session for this lesson")
            if session["status"] not in {"open", "needs_evidence"}:
                raise ValueError("practice session is not open for a submission")
            state = read_json("state.json")
            if normalize_mastery_epochs(state):
                write_json("state.json", state)
            progress = state.get("lesson_progress", {}).get(lesson_id, {})
            if (
                progress.get("status") != "complete"
                or progress.get("mastery_epoch") != session["mastery_epoch"]
            ):
                session["status"] = "superseded"
                session["superseded_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                write_json("practice_sessions.json", sessions)
                stale_message = "practice session belongs to mastery evidence that is no longer current"
            else:
                expected_ids = {
                    question["id"]
                    for category in session["categories"]
                    for question in category["questions"]
                }
                if set(answers) != expected_ids:
                    raise ValueError("answers must cover exactly the questions in this practice session")
                now = datetime.now().astimezone().isoformat(timespec="seconds")
                submission = {
                    "id": f"submission-{uuid.uuid4().hex[:12]}",
                    "kind": "maintenance",
                    "practice_session_id": session_id,
                    "mastery_epoch": session["mastery_epoch"],
                    "lesson_id": lesson_id,
                    "exercise_id": session_id,
                    "path": path,
                    "command_results": command_results,
                    "explanation": explanation,
                    "answers": {question_id: answers[question_id].strip() for question_id in sorted(answers)},
                    "practice_question_ids": sorted(expected_ids),
                    "submitted_at": now,
                    "status": "pending",
                }
                submissions = read_json("submissions.json")
                submissions.append(submission)
                session["submission_ids"].append(submission["id"])
                session["status"] = "pending"
                write_json("submissions.json", submissions)
                write_json("practice_sessions.json", sessions)
        if stale_message is not None:
            raise ValueError(stale_message)
        assert submission is not None
        self.send_json(submission, HTTPStatus.CREATED)

    def create_review_attempt(self, body: dict) -> None:
        review_id = require_text(body, "review_id", 64)
        response = require_text(body, "response", 12_000)
        with data_transaction("review_attempts.json"):
            reviews = read_json("reviews.json")
            review = next((item for item in reviews if item["id"] == review_id and item["active"]), None)
            if review is None:
                raise ValueError("unknown or inactive review item")
            attempt = {
                "id": f"review-attempt-{uuid.uuid4().hex[:12]}",
                "review_id": review_id,
                "response": response,
                "attempted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "rating": None,
            }
            attempts = read_json("review_attempts.json")
            attempts.append(attempt)
            write_json("review_attempts.json", attempts)
        self.send_json(
            {"attempt_id": attempt["id"], "expected_points": review["expected_points"]},
            HTTPStatus.CREATED,
        )

    def rate_review_attempt(self, attempt_id: str, body: dict) -> None:
        rating = require_text(body, "rating", 16)
        if rating not in dojo_core.RATINGS:
            raise ValueError(f"rating must be one of {sorted(dojo_core.RATINGS)}")
        with data_transaction(
            "review_attempts.json",
            "reviews.json",
            "state.json",
            "practice_sessions.json",
        ):
            attempts = read_json("review_attempts.json")
            attempt = next((item for item in attempts if item["id"] == attempt_id), None)
            if attempt is None:
                raise ValueError("unknown review attempt")
            if attempt["rating"] is not None:
                raise ValueError("review attempt has already been rated")
            reviews = read_json("reviews.json")
            review = next((item for item in reviews if item["id"] == attempt["review_id"]), None)
            if review is None:
                raise ValueError("review item no longer exists")
            new_stage, due_on = dojo_core.next_review(review["stage"], rating, date.today())
            attempt["rating"] = rating
            review["stage"] = new_stage
            review["due_on"] = due_on.isoformat()
            review["last_reviewed_on"] = date.today().isoformat()
            review.setdefault("history", []).append(
                {"date": date.today().isoformat(), "rating": rating, "stage": new_stage}
            )
            rollback = None
            if rating == "again":
                source_lesson_id = review.get("source_lesson_id")
                if not source_lesson_id:
                    raise ValueError("review item is missing its source lesson")
                state = read_json("state.json")
                curriculum = load_curriculum()
                rollback = rollback_to_lesson(state, curriculum, source_lesson_id, review["id"])
                reconcile_curriculum_position(state, curriculum)
                write_json("state.json", state)
                supersede_stale_practice_sessions(rollback["impacted_lesson_ids"])
            write_json("review_attempts.json", attempts)
            write_json("reviews.json", reviews)
        self.send_json(
            {"review_id": review["id"], "stage": new_stage, "due_on": due_on.isoformat(), "rollback": rollback}
        )

    def serve_static(self, request_path: str) -> None:
        relative = "index.html" if request_path == "/" else unquote(request_path.lstrip("/"))
        target = resolve_web_asset(relative)
        if target is None:
            self.send_error_json(HTTPStatus.NOT_FOUND, "file not found")
            return
        content = target.read_bytes()
        mime_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(content)


def resolve_web_asset(relative: str) -> Path | None:
    """Resolve a static request against this dojo's web root, then the shared theme.

    Each candidate is confined to its own root so an encoded traversal segment
    cannot escape either directory.
    """
    if relative.startswith("/") or any(part in ("", ".", "..") for part in relative.split("/")):
        return None
    for root in (WEB_DIR, SHARED_WEB_DIR):
        resolved_root = root.resolve()
        candidate = (resolved_root / relative).resolve()
        try:
            candidate.relative_to(resolved_root)
        except ValueError:
            continue
        if candidate.is_file():
            return candidate
    return None


def require_text(body: dict, key: str, maximum: int) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be non-empty text")
    if len(value) > maximum:
        raise ValueError(f"{key} exceeds {maximum} characters")
    return value.strip()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the local Rust Dojo web application")
    parser.add_argument("--host", default="127.0.0.1", help="bind address (default: 127.0.0.1)")
    parser.add_argument("--port", default=8000, type=int, help="port (default: 8000)")
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    read_data_snapshot("state.json")
    server = ThreadingHTTPServer((arguments.host, arguments.port), DojoHandler)
    print(f"Rust Dojo is running at http://{arguments.host}:{arguments.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Rust Dojo.")
    finally:
        server.server_close()
