"""Pure mastery-kernel helpers shared by every deployment dojo."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import PurePosixPath
from typing import Any, Iterable


INTERVAL_DAYS = (1, 3, 7, 14, 30, 60)
RATINGS = frozenset({"again", "hard", "good", "easy"})
CATEGORIES = (
    ("conceptual", "Conceptual explanations", "Construct explanations, predictions, and analogy limits."),
    ("implementation", "Implementation", "Create a concrete artifact and verify its behavior."),
    ("behavior_debug", "Behavior debugging", "Diagnose a running artifact that behaves incorrectly."),
    ("execution_repair", "Execution repair", "Repair parser, build, startup, deployment, or command failures."),
    ("static_analysis", "Static and tool analysis", "Repair tests, lint, formatting, policy, or documentation failures."),
    ("application", "Application and transfer", "Apply the lesson to an unseen, realistic scenario."),
)
CATEGORY_IDS = tuple(item[0] for item in CATEGORIES)
# Keep the reference implementation's names available to dojo adapters.
PRACTICE_CATEGORIES = CATEGORIES
PROGRESS_STATUSES = frozenset(
    {
        "locked",
        "available",
        "content_preparation_required",
        "complete",
        "revalidation_required",
        "revalidation_preparation_required",
    }
)
CURRENT_STATUSES = PROGRESS_STATUSES | {"ready", "curriculum_complete"}
MAINTENANCE_STATUSES = frozenset(
    {
        "open",
        "pending",
        "needs_evidence",
        "secure",
        "retention_failure",
        "needs_replacement",
        "superseded",
    }
)
ACTIVE_MAINTENANCE_STATUSES = frozenset({"open", "pending", "needs_evidence"})
MAINTENANCE_RESULTS = frozenset({"correct", "incorrect", "unanswered", "trainer_invalid"})
PREPARATION_CONTEXT_KEYS = frozenset(
    {"tool_versions", "fixtures", "dependency_versions", "platform", "provenance", "notes"}
)

_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.IGNORECASE | re.DOTALL,
)
_NAMED_SECRET_RE = re.compile(
    r"(?i)\b(token|password|passwd|secret|private[-_ ]?key|api[-_ ]?key|cookie|"
    r"set-cookie|authorization|session[-_ ]?(?:id|token))\b(\s*[:=]\s*)"
    r"(\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;]+)"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{8,}=*")
_TOKEN_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|"
    r"AKIA[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b"
)


def canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def prompt_digest(question_id: str, prompt: str) -> str:
    return hashlib.sha256(f"{question_id}\0{prompt}".encode("utf-8")).hexdigest()


practice_prompt_digest = prompt_digest


def context_digest(context: Any) -> str:
    return canonical_digest(context)


dependency_fixture_context_digest = context_digest


def next_review(stage: int, rating: str, reviewed_on: date) -> tuple[int, date]:
    if isinstance(stage, bool) or not isinstance(stage, int) or not 0 <= stage < len(INTERVAL_DAYS):
        raise ValueError("review stage is invalid")
    if rating not in RATINGS:
        raise ValueError(f"rating must be one of {sorted(RATINGS)}")
    new_stage = {
        "again": 0,
        "hard": stage,
        "good": min(stage + 1, len(INTERVAL_DAYS) - 1),
        "easy": min(stage + 2, len(INTERVAL_DAYS) - 1),
    }[rating]
    return new_stage, reviewed_on + timedelta(days=INTERVAL_DAYS[new_stage])


def all_lessons(curriculum: dict[str, Any]) -> list[dict[str, Any]]:
    phases = curriculum.get("phases")
    if not isinstance(phases, list):
        raise ValueError("curriculum phases must be an array")
    lessons: list[dict[str, Any]] = []
    for phase in phases:
        if not isinstance(phase, dict) or not isinstance(phase.get("lessons"), list):
            raise ValueError("each curriculum phase must contain a lessons array")
        lessons.extend(phase["lessons"])
    return lessons


def find_lesson(curriculum: dict[str, Any], lesson_id: str) -> dict[str, Any] | None:
    return next((lesson for lesson in all_lessons(curriculum) if lesson.get("id") == lesson_id), None)


def lesson_phase(curriculum: dict[str, Any], lesson_id: str) -> dict[str, Any]:
    for phase in curriculum["phases"]:
        if any(lesson.get("id") == lesson_id for lesson in phase["lessons"]):
            return phase
    raise ValueError(f"lesson {lesson_id} does not belong to a curriculum phase")


def required_question_count(lesson: dict[str, Any]) -> int:
    intensity = lesson.get("practice_intensity")
    if intensity not in {"standard", "high"}:
        raise ValueError(f"{lesson.get('id', 'lesson')} has invalid practice_intensity")
    return 10 if intensity == "high" else 4


def _validate_text_mapping(value: Any, field: str) -> None:
    if not isinstance(value, dict) or not value:
        raise ValueError(f"preparation {field} must be a non-empty object")
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(item, str) or not item.strip():
            raise ValueError(f"preparation {field} must map non-empty names to non-empty versions")


def validate_prepared_context(lesson: dict[str, Any]) -> dict[str, Any]:
    lesson_id = lesson.get("id", "lesson")
    preparation = lesson.get("preparation")
    if not isinstance(preparation, dict) or preparation.get("status") != "ready":
        raise ValueError(f"{lesson_id} preparation is not ready")
    context = preparation.get("context")
    if not isinstance(context, dict):
        raise ValueError(f"{lesson_id} preparation context must be an object")
    unknown = set(context) - PREPARATION_CONTEXT_KEYS
    if unknown:
        raise ValueError(f"{lesson_id} preparation context has unsupported fields: {sorted(unknown)}")
    _validate_text_mapping(context.get("tool_versions"), "tool_versions")
    if "dependency_versions" in context:
        _validate_text_mapping(context["dependency_versions"], "dependency_versions")
    for key in ("platform", "provenance", "notes"):
        if key in context and (not isinstance(context[key], str) or not context[key].strip()):
            raise ValueError(f"{lesson_id} preparation {key} must be non-empty text")
    fixtures = context.get("fixtures")
    count = required_question_count(lesson)
    if not isinstance(fixtures, dict) or set(fixtures) != set(CATEGORY_IDS):
        raise ValueError(f"{lesson_id} preparation fixtures must contain exactly the six practice categories")
    normalized: list[str] = []
    for category_id in CATEGORY_IDS:
        prompts = fixtures[category_id]
        if (
            not isinstance(prompts, list)
            or len(prompts) != count
            or any(not isinstance(prompt, str) or not prompt.strip() for prompt in prompts)
        ):
            raise ValueError(f"{lesson_id} preparation fixtures require exactly {count} prompts for {category_id}")
        normalized.extend(prompt.strip().casefold() for prompt in prompts)
    if len(normalized) != len(set(normalized)):
        raise ValueError(f"{lesson_id} preparation fixtures contain duplicate prompts")
    digest = preparation.get("context_digest")
    if not isinstance(digest, str) or digest != canonical_digest(context):
        raise ValueError(f"{lesson_id} preparation context digest does not match its canonical context")
    return context


def preparation_ready(lesson: dict[str, Any], on_date: date) -> bool:
    if not lesson.get("version_sensitive"):
        return True
    preparation = lesson.get("preparation")
    if not isinstance(preparation, dict) or preparation.get("status") != "ready":
        return False
    try:
        prepared_on = date.fromisoformat(preparation["prepared_on"])
        max_age_days = preparation["max_age_days"]
        validate_prepared_context(lesson)
    except (KeyError, TypeError, ValueError):
        return False
    if (
        isinstance(max_age_days, bool)
        or not isinstance(max_age_days, int)
        or not 1 <= max_age_days <= 90
    ):
        return False
    age = (on_date - prepared_on).days
    return 0 <= age <= max_age_days


def dependency_practice_ready(lesson: dict[str, Any], on_date: date | None = None) -> bool:
    """Report whether a version-sensitive lesson has current concrete fixtures."""
    return preparation_ready(lesson, on_date or date.today())


def assignment_status(lesson: dict[str, Any], prior_status: str | None, on_date: date) -> str:
    revalidation = prior_status in {"revalidation_required", "revalidation_preparation_required"}
    if preparation_ready(lesson, on_date):
        return "revalidation_required" if revalidation else "available"
    return "revalidation_preparation_required" if revalidation else "content_preparation_required"


def practice_bank(
    lesson: dict[str, Any],
    *,
    on_date: date | None = None,
    require_ready: bool = False,
) -> dict[str, Any]:
    count = required_question_count(lesson)
    if require_ready and not preparation_ready(lesson, on_date or date.today()):
        raise ValueError(f"{lesson.get('id', 'lesson')} requires current prepared content")
    prompts = lesson.get("practice_prompts")
    if lesson.get("version_sensitive") and lesson.get("preparation", {}).get("status") == "ready":
        context = validate_prepared_context(lesson)
        prompts = context["fixtures"]
    if not isinstance(prompts, dict) or set(prompts) != set(CATEGORY_IDS):
        raise ValueError(f"{lesson.get('id', 'lesson')} must contain exactly the six practice prompt categories")
    categories = []
    lesson_id = lesson.get("id")
    if not isinstance(lesson_id, str) or not lesson_id.strip():
        raise ValueError("lesson ID must be non-empty text")
    for category_id, title, description in CATEGORIES:
        values = prompts[category_id]
        if (
            not isinstance(values, list)
            or len(values) != count
            or any(
                (isinstance(value, str) and not value.strip())
                or (isinstance(value, dict) and (not isinstance(value.get("prompt"), str) or not value["prompt"].strip()))
                or not isinstance(value, (str, dict))
                for value in values
            )
        ):
            raise ValueError(f"{lesson_id} must contain exactly {count} prompts for {category_id}")
        questions = []
        for index, value in enumerate(values, 1):
            question_id = f"{lesson_id}-{category_id.upper()}-{index:02d}"
            if isinstance(value, dict):
                prompt = value.get("prompt")
                if not isinstance(prompt, str) or not prompt.strip():
                    raise ValueError(f"{lesson_id} has an invalid {category_id} prompt object")
                question = copy.deepcopy(value)
                question["id"] = question_id
                question["category"] = category_id
                question["prompt"] = prompt.strip()
                question["digest"] = prompt_digest(question_id, question["prompt"])
            else:
                prompt = value.strip()
                question = {
                    "id": question_id,
                    "category": category_id,
                    "prompt": prompt,
                    "digest": prompt_digest(question_id, prompt),
                }
            questions.append(question)
        categories.append(
            {"id": category_id, "title": title, "description": description, "questions": questions}
        )
    return {
        "lesson_id": lesson_id,
        "intensity": lesson["practice_intensity"],
        "required_per_category": count,
        "total_questions": count * len(CATEGORIES),
        "categories": categories,
    }


def question_map(lesson: dict[str, Any], *, on_date: date, require_ready: bool = True) -> dict[str, dict[str, Any]]:
    bank = practice_bank(lesson, on_date=on_date, require_ready=require_ready)
    return {
        question["id"]: question
        for category in bank["categories"]
        for question in category["questions"]
    }


def maintenance_set(lesson: dict[str, Any], sequence: int, size: int) -> dict[str, Any]:
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        raise ValueError("maintenance sequence must be a positive integer")
    if isinstance(size, bool) or size not in {1, 2, 4}:
        raise ValueError("questions_per_category must be 1, 2, or 4")
    bank = practice_bank(lesson)
    scenarios = (
        "a clean disposable environment with one intentionally stale artifact",
        "a repeat run after a partial failure interrupted the prior attempt",
        "a least-privilege operator who must begin with read-only diagnostics",
        "a resource-constrained environment with an explicit stop condition",
        "a local external-dependency double that becomes unavailable mid-run",
        "a handoff to another operator who has only the recorded evidence",
    )
    category_tasks = {
        "conceptual": "Predict the outcome, explain the governing model, and identify the analogy limit.",
        "implementation": "Build the smallest safe artifact that satisfies the invariant and prove cleanup.",
        "behavior_debug": "Diagnose behavior that runs but violates its contract, then prove the repair.",
        "execution_repair": "Repair the supplied execution failure and preserve the original diagnostic.",
        "static_analysis": "Resolve the tool or policy finding without weakening the protective check.",
        "application": "Transfer the lesson to a capstone-adjacent slice and state what remains deferred.",
    }
    categories = []
    for offset, (category_id, title, description) in enumerate(CATEGORIES):
        source = bank["categories"][offset]["questions"]
        questions = []
        for slot in range(size):
            original = source[(sequence + slot + offset - 1) % len(source)]
            variation = sequence * 100 + offset * 10 + slot + 1
            prompt = (
                f"{category_tasks[category_id]} Scenario: "
                f"{scenarios[(sequence + slot + offset - 1) % len(scenarios)]}.\n\n"
                f"Transfer target from {original['id']}: {original['prompt']}\n\n"
                f"Produce new evidence for round constraint {variation}. Remain within "
                f"{lesson['id']} and its prerequisites; do not reuse an earlier answer or artifact."
            )
            questions.append(
                {
                    "id": f"{lesson['id']}-XP-{sequence:06d}-{category_id.upper()}-{slot + 1:02d}",
                    "category": category_id,
                    "prompt": prompt,
                    "prompt_digest": prompt_digest(
                        f"{lesson['id']}-XP-{sequence:06d}-{category_id.upper()}-{slot + 1:02d}",
                        prompt,
                    ),
                    "expected_evidence": [
                        f"Answers the objective represented by {original['id']}",
                        "Uses fresh evidence",
                        f"Stays within {lesson['id']} and prerequisite scope",
                    ],
                }
            )
        categories.append(
            {"id": category_id, "title": title, "description": description, "questions": questions}
        )
    return {
        "generator_version": 1,
        "lesson_id": lesson["id"],
        "sequence": sequence,
        "questions_per_category": size,
        "total_questions": size * len(CATEGORIES),
        "categories": categories,
    }


build_practice_bank = practice_bank
build_maintenance_practice_set = maintenance_set


def pacing(state: dict[str, Any], on_date: date) -> dict[str, Any]:
    policy = state.get("pacing_policy")
    if not isinstance(policy, dict):
        raise ValueError("state pacing_policy must be an object")
    daily_limit = policy.get("daily_lesson_limit")
    weekly_limit = policy.get("weekly_lesson_limit")
    if (
        isinstance(daily_limit, bool)
        or not isinstance(daily_limit, int)
        or daily_limit < 1
        or isinstance(weekly_limit, bool)
        or not isinstance(weekly_limit, int)
        or weekly_limit < 1
    ):
        raise ValueError("pacing limits must be positive integers")
    daily = 0
    weekly = 0
    for event in state.get("lesson_completion_events", []):
        try:
            completed_on = date.fromisoformat(event["date"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("lesson completion event has an invalid date") from error
        daily += completed_on == on_date
        weekly += completed_on.isocalendar()[:2] == on_date.isocalendar()[:2]
    blocked = [
        name
        for name, used, limit in (
            ("daily", daily, daily_limit),
            ("weekly", weekly, weekly_limit),
        )
        if used >= limit
    ]
    return {
        "daily_used": daily,
        "daily_limit": daily_limit,
        "weekly_used": weekly,
        "weekly_limit": weekly_limit,
        "can_complete_lesson": not blocked,
        "blocked_by": blocked,
    }


lesson_pacing = pacing


def require_text(body: dict[str, Any], key: str, maximum: int) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"{key} must be non-empty text no longer than {maximum} characters")
    return value.strip()


def require_text_list(value: Any, field: str, maximum_items: int, maximum_text: int) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or len(value) > maximum_items
        or any(not isinstance(item, str) or not item.strip() or len(item) > maximum_text for item in value)
    ):
        raise ValueError(
            f"{field} must be a non-empty array of at most {maximum_items} non-empty text values"
        )
    return [item.strip() for item in value]


def validate_relative_path(value: Any, maximum: int = 240, *, allow_empty: bool = True) -> str:
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value:
        raise ValueError(f"path must be text no longer than {maximum} characters")
    path = value.strip()
    if not path:
        if allow_empty:
            return ""
        raise ValueError("path must be non-empty")
    if "\\" in path:
        raise ValueError("path must use forward slashes")
    pure = PurePosixPath(path)
    if pure.is_absolute() or ".." in pure.parts or "." in pure.parts:
        raise ValueError("path must be a normalized repository-relative path")
    normalized = str(pure)
    if normalized != path or normalized.startswith("/"):
        raise ValueError("path must be a normalized repository-relative path")
    return normalized


def redact_text(value: str) -> tuple[str, bool]:
    redacted = value
    redacted = _PRIVATE_KEY_RE.sub("[REDACTED PRIVATE KEY]", redacted)
    redacted = _NAMED_SECRET_RE.sub(lambda match: f"{match.group(1)}{match.group(2)}[REDACTED]", redacted)
    redacted = _BEARER_RE.sub("Bearer [REDACTED]", redacted)
    redacted = _TOKEN_RE.sub("[REDACTED TOKEN]", redacted)
    return redacted, redacted != value


def redact_fields(values: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    redacted_fields: set[str] = set()

    def visit(value: Any, path: str) -> Any:
        if isinstance(value, str):
            result, changed = redact_text(value)
            if changed:
                redacted_fields.add(path)
            return result
        if isinstance(value, dict):
            result: dict[str, Any] = {}
            for key, item in value.items():
                child_path = f"{path}.{key}" if path else str(key)
                if isinstance(key, str) and re.search(
                    r"(?i)(token|password|passwd|secret|private[-_ ]?key|api[-_ ]?key|cookie|authorization)", key
                ):
                    result[key] = "[REDACTED]"
                    redacted_fields.add(child_path)
                else:
                    result[key] = visit(item, child_path)
            return result
        if isinstance(value, list):
            return [visit(item, f"{path}[{index}]") for index, item in enumerate(value)]
        return value

    result = visit(values, "")
    assert isinstance(result, dict)
    marker = {
        "applied": bool(redacted_fields),
        "fields": sorted(redacted_fields),
        "marker": "sensitive-content-redacted" if redacted_fields else "no-sensitive-content-detected",
    }
    return result, marker


def public_review(review: dict[str, Any]) -> dict[str, Any]:
    return {
        key: copy.deepcopy(value)
        for key, value in review.items()
        if key not in {"expected_points", "expected_evidence"}
    }


def public_maintenance(session: dict[str, Any]) -> dict[str, Any]:
    allowed = {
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
    result = {key: copy.deepcopy(value) for key, value in session.items() if key in allowed}
    result["categories"] = []
    for category in session.get("categories", []):
        public_category = {
            key: copy.deepcopy(category[key])
            for key in ("id", "title", "description")
            if key in category
        }
        public_category["questions"] = [
            {
                key: copy.deepcopy(question[key])
                for key in ("id", "category", "prompt", "prompt_digest")
                if key in question
            }
            for question in category.get("questions", [])
        ]
        result["categories"].append(public_category)
    return result


def public_submission(submission: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "id",
        "kind",
        "lesson_id",
        "exercise_id",
        "mastery_epoch",
        "practice_session_id",
        "practice_question_ids",
        "practice_question_snapshots",
        "submitted_at",
        "status",
        "evaluation_id",
        "redaction",
    }
    return {key: copy.deepcopy(value) for key, value in submission.items() if key in allowed}


def public_evaluation(evaluation: dict[str, Any]) -> dict[str, Any]:
    common = {
        "id",
        "kind",
        "lesson_id",
        "submission_id",
        "mastery_epoch",
        "evaluated_at",
        "redaction",
    }
    if evaluation.get("kind") == "maintenance":
        allowed = common | {
            "practice_session_id",
            "question_results",
            "applied_at",
            "application_result",
        }
    else:
        allowed = common | {
            "exercise_id",
            "score_percent",
            "checks_passed",
            "critical_misconception",
            "correct_practice_question_ids",
            "dimension_scores",
            "outcome",
            "evidence",
            "strengths",
            "corrections",
            "next_action",
            "completion_event_id",
        }
    return {
        key: copy.deepcopy(value)
        for key, value in evaluation.items()
        if key in allowed
    }


def public_curriculum(curriculum: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(curriculum)
    for lesson in all_lessons(result):
        preparation = lesson.get("preparation")
        if isinstance(preparation, dict):
            preparation.pop("context", None)

    def without_trainer_evidence(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: without_trainer_evidence(item)
                for key, item in value.items()
                if key not in {"expected_evidence", "expected_points", "private_notes"}
            }
        if isinstance(value, list):
            return [without_trainer_evidence(item) for item in value]
        return value

    public = without_trainer_evidence(result)
    assert isinstance(public, dict)
    return public


def activity_payload(
    state: dict[str, Any],
    submissions: Iterable[dict[str, Any]],
    evaluations: Iterable[dict[str, Any]],
    attempts: Iterable[dict[str, Any]],
    on_date: date,
) -> dict[str, Any]:
    counts: dict[str, int] = {}

    def record(raw: Any) -> None:
        if not isinstance(raw, str):
            return
        try:
            day = date.fromisoformat(raw[:10]).isoformat()
        except ValueError:
            return
        counts[day] = counts.get(day, 0) + 1

    for key in ("activity", "activity_records", "session_log"):
        for entry in state.get(key, []):
            if isinstance(entry, dict):
                record(entry.get("date", entry.get("recorded_at")))
    for event in state.get("lesson_completion_events", []):
        record(event.get("date"))
    for item in submissions:
        record(item.get("submitted_at"))
    for item in evaluations:
        record(item.get("evaluated_at"))
    for item in attempts:
        record(item.get("attempted_at"))
    start = on_date - timedelta(days=((on_date.weekday() + 1) % 7) + 52 * 7)
    days = []
    cursor = start
    while cursor <= on_date:
        count = counts.get(cursor.isoformat(), 0)
        level = 0 if count == 0 else 1 if count == 1 else 2 if count == 2 else 3 if count <= 4 else 4
        days.append({"date": cursor.isoformat(), "count": count, "level": level})
        cursor += timedelta(days=1)
    streak = 0
    cursor = on_date
    while counts.get(cursor.isoformat(), 0):
        streak += 1
        cursor -= timedelta(days=1)
    return {
        "days": days,
        "total_events": sum(item["count"] for item in days),
        "active_days": sum(item["count"] > 0 for item in days),
        "current_streak": streak,
    }
