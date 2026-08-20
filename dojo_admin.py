#!/usr/bin/env python3
"""Trainer-only state transitions with pacing and practice enforcement."""

from __future__ import annotations

import argparse
from functools import wraps
from datetime import date, datetime

from dojo_core import build_practice_bank, dependency_practice_ready, record_lesson_completion
from dojo_server import (
    all_lessons,
    credited_mastery_question_ids,
    data_transaction,
    find_lesson,
    lesson_assignment_status,
    load_curriculum,
    normalize_mastery_epochs,
    read_json,
    reconcile_curriculum_position,
    rollback_to_lesson,
    supersede_stale_practice_sessions,
    write_json,
)


def protected_transition(*files: str):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            with data_transaction(*files):
                return function(*args, **kwargs)

        return wrapped

    return decorate


def next_required_lesson(curriculum: dict, state: dict, completed_lesson_id: str) -> dict | None:
    """Return the first later lesson still needing initial or revalidation work."""

    lessons = all_lessons(curriculum)
    completed_index = next(index for index, lesson in enumerate(lessons) if lesson["id"] == completed_lesson_id)
    for lesson in lessons[completed_index + 1 :]:
        status = state.get("lesson_progress", {}).get(lesson["id"], {}).get("status")
        if status != "complete":
            return lesson
    return None


@protected_transition("state.json", "submissions.json", "evaluations.json")
def _complete_lesson(lesson_id: str, evaluation_id: str, mode: str) -> None:
    state = read_json("state.json")
    normalize_mastery_epochs(state)
    curriculum = load_curriculum()
    evaluations = read_json("evaluations.json")
    lesson = find_lesson(curriculum, lesson_id)
    if lesson is None:
        raise ValueError(f"unknown lesson {lesson_id}")
    if state["current_lesson_id"] != lesson_id:
        raise ValueError(f"{lesson_id} is not the current assigned lesson")
    progress_status = state["lesson_progress"].get(lesson_id, {}).get("status")
    if progress_status not in {"available", "revalidation_required"}:
        raise ValueError(f"{lesson_id} cannot be completed while its status is {progress_status!r}")
    requires_revalidation = progress_status == "revalidation_required"
    expected_mode = "revalidation" if requires_revalidation else "initial"
    if mode != expected_mode:
        raise ValueError(f"{lesson_id} requires completion mode {expected_mode}")
    unmet_prerequisites = [
        prerequisite_id
        for prerequisite_id in lesson["prerequisites"]
        if state.get("lesson_progress", {}).get(prerequisite_id, {}).get("status") != "complete"
    ]
    if unmet_prerequisites:
        raise ValueError(f"unmet lesson prerequisites: {', '.join(unmet_prerequisites)}")

    evaluation = next((item for item in evaluations if item.get("id") == evaluation_id), None)
    if evaluation is None:
        raise ValueError(f"unknown evaluation {evaluation_id}")
    if evaluation.get("kind", "lesson_mastery") != "lesson_mastery":
        raise ValueError("maintenance-practice evaluations cannot complete a lesson")
    if evaluation.get("lesson_id") != lesson_id or evaluation.get("outcome") != "pass":
        raise ValueError("evaluation must be a passing evaluation for this lesson")
    if not dependency_practice_ready(lesson):
        raise ValueError("dependency lesson practice fixtures must be prepared for current crate APIs first")
    target_epoch = state["lesson_progress"].get(lesson_id, {}).get("mastery_epoch", 0) + 1
    if evaluation.get("mastery_epoch", 1) != target_epoch:
        raise ValueError(f"evaluation belongs to an older mastery epoch; {lesson_id} requires epoch {target_epoch}")
    if any(event.get("evaluation_id") == evaluation_id for event in state.get("lesson_completion_events", [])):
        raise ValueError("evaluation has already been used for a lesson completion")

    bank = build_practice_bank(lesson)
    required = {
        question["id"]
        for category in bank["categories"]
        for question in category["questions"]
    }
    submissions = read_json("submissions.json")
    submission_id = evaluation.get("submission_id")
    submission = next((item for item in submissions if item.get("id") == submission_id), None)
    if (
        not isinstance(submission_id, str)
        or submission is None
        or submission.get("kind", "lesson_mastery") != "lesson_mastery"
        or submission.get("lesson_id") != lesson_id
        or submission.get("mastery_epoch") != target_epoch
        or submission.get("status") != "evaluated"
        or submission.get("evaluation_id") != evaluation_id
        or submission.get("exercise_id") != evaluation.get("exercise_id")
    ):
        raise ValueError("completion requires an exactly linked evaluated submission from the current mastery epoch")
    if any(event.get("submission_id") == submission_id for event in state.get("lesson_completion_events", [])):
        raise ValueError("submission has already been used for a lesson completion")
    raw_credits = evaluation.get("correct_practice_question_ids", [])
    if not isinstance(raw_credits, list) or any(not isinstance(question_id, str) for question_id in raw_credits):
        raise ValueError("evaluation practice credits must be a list of question IDs")
    selected_credits = set(raw_credits)
    raw_snapshots = submission.get("practice_question_snapshots", [])
    if not isinstance(raw_snapshots, list):
        raise ValueError("linked submission is missing immutable practice prompt snapshots")
    selected_snapshots = {
        snapshot.get("id")
        for snapshot in raw_snapshots
        if isinstance(snapshot, dict)
    }
    if not selected_credits.issubset(selected_snapshots):
        raise ValueError("evaluation credits must come from exact questions in its linked submission")
    demonstrated = credited_mastery_question_ids(lesson, submissions, evaluations, target_epoch)
    if not selected_credits.issubset(demonstrated):
        raise ValueError("evaluation credits do not match the current immutable prompt snapshots")
    missing = sorted(required - demonstrated)
    if missing:
        raise ValueError(
            f"lesson still has {len(missing)} unmastered practice questions; first missing: {missing[0]}"
        )

    completion_event = record_lesson_completion(state, lesson_id, date.today(), mode)
    completion_event["evaluation_id"] = evaluation_id
    completion_event["submission_id"] = submission_id
    next_lesson = next_required_lesson(curriculum, state, lesson_id)
    if next_lesson is None:
        state["current_status"] = "curriculum_complete"
        state["next_action"] = "Maintain recall and continue capstone refinement."
    else:
        next_progress = state["lesson_progress"].setdefault(
            next_lesson["id"],
            {"status": "available", "attempts": 0, "best_score_percent": None, "completed_on": None},
        )
        next_progress["status"] = lesson_assignment_status(next_lesson, next_progress.get("status"))
        next_phase = next(
            phase for phase in curriculum["phases"] if any(item["id"] == next_lesson["id"] for item in phase["lessons"])
        )
        state["current_lesson_id"] = next_lesson["id"]
        state["current_phase_id"] = next_phase["id"]
        state["current_status"] = next_progress["status"]
        state["next_action"] = (
            f"Begin {next_lesson['id']}: {next_lesson['title']}."
            if next_progress["status"] not in {"content_preparation_required", "revalidation_preparation_required"}
            else f"Trainer preparation is required before {next_lesson['id']}: {next_lesson['title']} can begin."
        )
    state.setdefault("session_log", []).append(
        {
            "date": date.today().isoformat(),
            "activity": f"{lesson_id} {'revalidated' if mode == 'revalidation' else 'completed'}",
            "result": f"Passed via {evaluation_id}",
            "follow_up": state["next_action"],
        }
    )
    write_json("state.json", state)


def complete_lesson(lesson_id: str, evaluation_id: str, mode: str) -> None:
    curriculum = load_curriculum()
    with data_transaction("state.json"):
        state = read_json("state.json")
        migrated = reconcile_curriculum_position(state, curriculum)
        assigned_lesson_id = state.get("current_lesson_id")
        if migrated:
            write_json("state.json", state)
    if assigned_lesson_id != lesson_id:
        raise ValueError(f"{lesson_id} is not the current assigned lesson")
    _complete_lesson(lesson_id, evaluation_id, mode)


@protected_transition("state.json", "practice_sessions.json")
def rollback(lesson_id: str, review_id: str) -> None:
    state = read_json("state.json")
    normalize_mastery_epochs(state)
    curriculum = load_curriculum()
    result = rollback_to_lesson(state, curriculum, lesson_id, review_id)
    reconcile_curriculum_position(state, curriculum)
    write_json("state.json", state)
    supersede_stale_practice_sessions(result["impacted_lesson_ids"])
    print(f"Rolled back to {result['source_lesson_id']}; affected: {', '.join(result['impacted_lesson_ids'])}")


@protected_transition("state.json", "practice_sessions.json", "submissions.json", "evaluations.json")
def apply_maintenance_evaluation(evaluation_id: str) -> None:
    """Apply one trainer-authored maintenance result exactly once."""

    evaluations = read_json("evaluations.json")
    evaluation = next((item for item in evaluations if item.get("id") == evaluation_id), None)
    if evaluation is None:
        raise ValueError(f"unknown evaluation {evaluation_id}")
    if evaluation.get("kind") != "maintenance":
        raise ValueError("evaluation is not maintenance practice")
    if evaluation.get("applied_at"):
        return
    session_id = evaluation.get("practice_session_id")
    submission_id = evaluation.get("submission_id")
    if not isinstance(session_id, str) or not isinstance(submission_id, str):
        raise ValueError("maintenance evaluation must identify its session and submission")

    sessions = read_json("practice_sessions.json")
    session = next((item for item in sessions if item["id"] == session_id), None)
    submissions = read_json("submissions.json")
    submission = next((item for item in submissions if item["id"] == submission_id), None)
    if session is None or submission is None:
        raise ValueError("maintenance session or submission no longer exists")
    if submission.get("kind") != "maintenance" or submission.get("practice_session_id") != session_id:
        raise ValueError("submission does not belong to this maintenance session")
    if submission_id not in session["submission_ids"]:
        raise ValueError("session does not reference the evaluated submission")
    if submission.get("mastery_epoch") != session["mastery_epoch"]:
        raise ValueError("submission mastery epoch does not match its session")
    if session["submission_ids"][-1] != submission_id:
        raise ValueError("evaluation must target the latest session submission")
    if evaluation.get("lesson_id") != session["lesson_id"]:
        raise ValueError("evaluation lesson does not match its session")

    expected_ids = {
        question["id"]
        for category in session["categories"]
        for question in category["questions"]
    }
    results = evaluation.get("question_results")
    if not isinstance(results, list) or len(results) != len(expected_ids):
        raise ValueError("question_results must contain one result per session question")
    result_ids = [result.get("question_id") for result in results]
    if set(result_ids) != expected_ids or len(result_ids) != len(set(result_ids)):
        raise ValueError("question_results must cover every session question exactly once")
    allowed = {"correct", "incorrect", "unanswered", "trainer_invalid"}
    if any(result.get("result") not in allowed for result in results):
        raise ValueError(f"maintenance results must be one of {sorted(allowed)}")

    state = read_json("state.json")
    normalized_state = normalize_mastery_epochs(state)
    progress = state.get("lesson_progress", {}).get(session["lesson_id"], {})
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    stale = (
        progress.get("status") != "complete"
        or progress.get("mastery_epoch") != session["mastery_epoch"]
    )
    if submission.get("status") != "pending":
        raise ValueError("maintenance submission has already been evaluated")
    if not stale and session.get("status") != "pending":
        raise ValueError("maintenance session is not awaiting evaluation")
    rollback_result = None
    graded_results = [result for result in results if result["result"] != "trainer_invalid"]
    if stale:
        session["status"] = "superseded"
        session["superseded_at"] = now
    elif not graded_results:
        session["status"] = "needs_replacement"
    elif any(result["result"] == "incorrect" for result in graded_results):
        session["status"] = "retention_failure"
        curriculum = load_curriculum()
        rollback_result = rollback_to_lesson(
            state,
            curriculum,
            session["lesson_id"],
            evaluation_id,
        )
        reconcile_curriculum_position(state, curriculum)
        write_json("state.json", state)
    elif any(result["result"] == "unanswered" for result in graded_results):
        session["status"] = "needs_evidence"
    else:
        session["status"] = "secure"
    session["latest_evaluation_id"] = evaluation_id
    submission["status"] = "evaluated"
    submission["evaluation_id"] = evaluation_id
    evaluation["applied_at"] = now
    evaluation.setdefault("evaluated_at", now)
    evaluation["applied_outcome"] = session["status"]
    if rollback_result:
        evaluation["rollback"] = rollback_result

    write_json("practice_sessions.json", sessions)
    write_json("submissions.json", submissions)
    write_json("evaluations.json", evaluations)
    if normalized_state and not rollback_result:
        write_json("state.json", state)
    if rollback_result:
        supersede_stale_practice_sessions(rollback_result["impacted_lesson_ids"])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Apply protected Rust Dojo trainer transitions")
    commands = parser.add_subparsers(dest="command", required=True)
    complete = commands.add_parser("complete", help="record a paced, fully evaluated lesson completion")
    complete.add_argument("lesson_id")
    complete.add_argument("--evaluation-id", required=True)
    complete.add_argument("--mode", choices=("initial", "revalidation"), required=True)
    rollback_command = commands.add_parser("rollback", help="return to a lesson after an incorrect review")
    rollback_command.add_argument("lesson_id")
    rollback_command.add_argument("--review-id", required=True)
    maintenance = commands.add_parser(
        "apply-maintenance-evaluation",
        help="apply a trainer-authored completed-lesson practice evaluation",
    )
    maintenance.add_argument("evaluation_id")
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    try:
        if arguments.command == "complete":
            complete_lesson(arguments.lesson_id, arguments.evaluation_id, arguments.mode)
        elif arguments.command == "rollback":
            rollback(arguments.lesson_id, arguments.review_id)
        else:
            apply_maintenance_evaluation(arguments.evaluation_id)
    except ValueError as error:
        raise SystemExit(str(error)) from error
