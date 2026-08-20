"""Core spaced-repetition behavior for the Rust Dojo.

This module deliberately uses only the Python standard library. It is learning
infrastructure, not part of the learner's Rust curriculum.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta


INTERVAL_DAYS = (1, 3, 7, 14, 30, 60)
RATINGS = {"again", "hard", "good", "easy"}
DEPENDENCY_FIXTURE_MAX_AGE_DAYS = 90

PRACTICE_CATEGORIES = (
    ("conceptual", "Conceptual explanations", "Answer in prose; analogies must include their limits."),
    ("coding", "Coding drills", "Write focused Rust and verify its behavior with the normal toolchain."),
    ("behavior_debug", "Debug code that builds", "Find semantic bugs in code that compiles, then prove the correction."),
    ("build_error", "Compiler-error repairs", "Predict, interpret, and repair build failures without guessing."),
    ("static_analysis", "Static-analysis repairs", "Use formatting, compiler warnings, Clippy, tests, and documentation checks."),
    ("application", "Backend application", "Transfer the concept into a small part of the eventual inference service."),
)

TRICKY_LESSONS = {
    "L04",  # ownership and moves
    "L05",  # borrowing and slices
    "L07",  # Option, Result, and propagation
    "L08",  # traits, generics, and lifetimes
    "L09",  # iterator ownership and closure capture
    "L12",  # layered errors
    "L17",  # adapter thread-safety
    "L25",  # Future mental model
    "L26",  # task ownership and cancellation
    "L27",  # Send, Sync, Arc, and locks
    "L28",  # backpressure
    "L30",  # blocking work, deadlines, cancellation
}

TOOLS = (
    "cargo check",
    "cargo test",
    "cargo clippy -- -D warnings",
    "cargo fmt --check",
    "rustc --explain",
    "cargo test --doc",
    "cargo tree",
    "cargo metadata --no-deps",
    "cargo check --all-targets",
    "cargo clippy --all-targets -- -D warnings",
)

QUESTION_TEMPLATES = {
    "conceptual": (
        "Explain {topic} in your own words. Give the closest C, C++, or Python analogy, then identify one place where that analogy breaks down.",
        "State the most important invariant behind {topic}. Say whether Rust checks it at compile time, runtime, or by convention, and justify your answer.",
        "Compare {topic} with {related}. Describe one situation where each communicates intent more clearly.",
        "Trace the values, control flow, or resources involved in this objective: ‘{objective}.’ Name each state transition explicitly.",
        "Teach {topic} to a capable C programmer using one example and one counterexample. Avoid relying on terminology you cannot define.",
        "What class of defect does {topic} prevent or expose? Describe a minimal failure that another language might permit.",
        "Write a prediction about what changes when {topic} is removed from a correct design. Explain how you would verify the prediction.",
        "Explain how {topic} affects a public API. Which guarantees should callers be able to rely on without reading the implementation?",
        "Identify the compile-time, runtime, and maintenance costs of {topic}. Which cost matters most in this lesson and why?",
        "Relate {topic} to {related} without claiming they are interchangeable. Give a case where confusing them creates a subtle bug.",
    ),
    "coding": (
        "Write the smallest compiling program that demonstrates {topic}. Make its output or assertions prove the property rather than merely using the syntax. Run {tool}.",
        "Implement a focused function for this objective: ‘{objective}.’ Verify a normal case and one boundary case, then run {tool}.",
        "Write two implementations of a tiny {topic} task: one deliberately explicit and one concise. Verify equivalence, then explain which is clearer.",
        "Write the expected behavior first for a small case connected to {connection} Implement only enough Rust using {topic} to satisfy that check.",
        "Create a table-driven test with at least four cases involving {topic}. Include an empty, minimum, ordinary, and boundary input where meaningful.",
        "Refactor a duplicated operation into an API centered on {topic}. Show the before/after call sites and run {tool}.",
        "Implement the same transformation once with {topic} and once with {related}. Compare types, ownership, error behavior, and readability.",
        "Write a public function involving {topic}, add concise documentation with an example, and verify it using {tool}.",
        "Add instrumentation or assertions to a {topic} example so that an incorrect assumption fails close to its source. Demonstrate the failure once.",
        "Construct a minimal reusable component based on {topic}. Keep its public surface smaller than its implementation and test it as a caller.",
    ),
    "behavior_debug": (
        "A {topic} implementation compiles, but uses < where the written boundary requires <=. Add a concrete check that exposes the off-by-one behavior, locate the decision, and fix it without changing the expectation.",
        "A program implementing ‘{objective}’ compiles but mixes two same-typed units. Create a concrete failing input, name the lost unit invariant, and repair the representation or conversion.",
        "A result derived using {topic} is calculated before its input is updated, so output reflects the previous state. Reproduce the stale-state bug and move the calculation to the correct point.",
        "Two same-typed arguments in a {topic} helper are passed in the wrong order. The code builds. Write a test that distinguishes them, then make future swaps harder.",
        "An accumulator related to {topic} starts from the wrong identity value. Find a case the happy path misses, correct it, and explain the mathematical identity used.",
        "A loop or pipeline using {topic} stops after the first valid item. Demonstrate the incomplete result with at least three items and correct the termination logic.",
        "A transformation involving {topic} is applied twice on one path and once on another. Make the duplicated stage observable, then enforce one ordering.",
        "A program silently substitutes a default when a {topic}-related operation fails. It compiles but reports success. Preserve and surface the real failure.",
        "A {topic} operation changes a temporary or duplicate while callers observe the original. Trace the two values and repair the data flow without global state.",
        "The {topic} implementation passes ordinary examples but fails for empty or maximum-sized input. Minimize the failing case and fix the assumption rather than special-casing the test.",
    ),
    "build_error": (
        "Make a minimal signature mismatch involving {topic}, predict the compiler's objection, run {tool}, and repair it with the smallest semantics-preserving change.",
        "Remove or misplace the declaration/import that makes {topic} available. Read the full unresolved-name diagnostic, explain its suggested fixes, and choose the narrowest repair.",
        "Change one expression in the ‘{objective}’ implementation so two required types disagree. Record the primary diagnostic and repair the source of the disagreement rather than casting blindly.",
        "Create a scope error around a value needed by {topic}. Use the diagnostic labels to identify definition, move/end-of-scope, and later use; then redesign the scope.",
        "Introduce a missing or incorrect trait bound connected to {topic}. Use {tool} and explain why the selected operation requires that bound.",
        "Break a match, branch, or control-flow expression related to {topic} so its arms produce incompatible types. Repair the semantic contract of the expression.",
        "Cause a borrowed/owned parameter mismatch in a {topic} helper. Before fixing it, write the function's intended ownership contract in prose.",
        "Make a returned value refer to data that cannot live long enough for the {topic} API. Explain both relevant scopes and return an appropriately owned or borrowed value.",
        "Make type inference ambiguous in a {topic}-related expression. Use the diagnostic to identify the missing constraint and add the narrowest useful annotation.",
        "Create two simultaneous accesses that violate the exclusivity needed by {topic}. Use the compiler spans to shorten or separate the accesses without cloning by reflex.",
    ),
    "static_analysis": (
        "Intentionally make a valid {topic} example poorly formatted. Run cargo fmt --check, inspect its nonzero result, then run Cargo's formatter and verify the check passes.",
        "Introduce one unused binding or import near {topic}. Run cargo check, explain why warnings matter in CI, remove the cause, and rerun with warnings denied.",
        "Write a needlessly verbose {topic} expression that Clippy can simplify. Run cargo clippy -- -D warnings, interpret the lint, apply it only after checking semantics, and rerun.",
        "Run {tool} over every relevant target, not only the default binary. Find or deliberately seed an issue outside the main target and make the full check clean.",
        "Add a redundant borrow, clone, allocation, or conversion around {topic}. Use Clippy plus your ownership reasoning to remove it without changing behavior.",
        "Create a public {topic} item whose documentation example is missing or stale. Add the example and make cargo test --doc verify it.",
        "Inspect the dependency or feature impact of the code around {topic} with cargo tree. Identify one dependency edge and explain why it exists.",
        "Use cargo metadata --no-deps to locate the package targets involved in this lesson. Relate that output to the commands your checks actually run.",
        "Run cargo clippy --all-targets -- -D warnings and fix a lint in test/example code while preserving what that code is meant to demonstrate.",
        "Review a {topic} implementation for a warning suppression or broad allow attribute. Remove it, fix the underlying issue, and justify any narrower suppression that remains.",
    ),
    "application": (
        "Apply {topic} to this backend concern: {connection} Implement the smallest framework-free slice and verify its observable contract.",
        "Design a boundary for ‘{objective}’ that could later be called by both a batch CLI and an HTTP handler. Keep transport details out and explain the types.",
        "Add a failure case involving {topic} to the prediction-service domain. Represent it explicitly, demonstrate it, and state whether a client, operator, or programmer should act on it.",
        "Use {topic} to model or enforce one invariant from the capstone prediction request. Create a check proving invalid input cannot pass silently.",
        "Create a deterministic fake around {topic} so application behavior can be tested without a real model runtime. Show success and failure tests.",
        "Identify an allocation, copy, lock, blocking call, or unbounded resource related to {topic} in a future service. Build a small synchronous experiment that makes the cost visible.",
        "Extend the capstone metadata or health behavior using {topic}. Define what callers observe before writing the implementation.",
        "Map a {topic}-related internal outcome to a stable application error without exposing implementation details. Test the mapping table.",
        "Use {topic} in a preprocessing step with a golden fixture. Make ordering, units, and version assumptions explicit.",
        "Write a short design note comparing two ways to apply {topic} in the inference backend, then prototype the smallest uncertain part and use evidence to choose.",
    ),
}

L00_PRACTICE = {
    "conceptual": (
        "Explain the relationship among Rustup, Cargo, and rustc. Describe what each owns in the journey from source file to executable.",
        "Explain package, executable crate, src/main.rs, and fn main() without treating the four terms as synonyms.",
        "Why does println! have an exclamation mark? Answer at the lesson's level, and state what you do not yet know about macros.",
        "Predict which files Cargo reads and which visible artifact or output you expect from cargo run, cargo test, cargo fmt --check, and cargo clippy -- -D warnings.",
    ),
    "coding": (
        "Create a fresh executable crate that prints exactly three lines in a specified order. Run it through Cargo and show the observed output.",
        "Change the greeting crate so main contains a comment explaining its role and two println! calls with your own literal text. Format and run it.",
        "Create a second tiny crate in /tmp, build it, locate its debug executable using Cargo's output, then explain why the dojo exercise remains a separate package.",
        "Modify one printed line, predict which Cargo step recompiles, run cargo run twice, and compare the two build messages.",
    ),
    "behavior_debug": (
        "The program builds, but the two required output lines are reversed. Write the expected output first, run the program, and correct only the execution order.",
        "The program builds and runs, but you executed an older target/debug binary after changing source. Demonstrate the stale output, then use Cargo to rebuild and explain the difference.",
        "The greeting builds, but an automated check expects exact capitalization and punctuation. Compare actual and expected output byte-for-byte and correct the literal.",
        "The program builds, but one required message was placed in a comment rather than a println! call. Explain why comments cannot produce runtime behavior and repair it.",
    ),
    "build_error": (
        "Fix this without replacing the whole line, then explain the diagnostic: println!(\"Welcome to the dojo.);",
        "Fix the delimiter error in this program and identify both matching delimiters: fn main( { println!(\"dojo\"); }",
        "A program calls printn!(\"dojo\"); and cannot build. Use the compiler's unresolved-macro diagnostic to find and repair the spelling error.",
        "A crate contains fn mian() { println!(\"dojo\"); }. Read the build error, explain why an executable needs the expected entry point, and repair only its name.",
    ),
    "static_analysis": (
        "Put a valid main function on one badly spaced line. Run cargo fmt --check, observe the failure, run cargo fmt, and show that the check now passes.",
        "Add let unused = 3; inside main. Run cargo check, locate the unused-variable warning, remove the cause, and rerun with RUSTFLAGS=-Dwarnings cargo check. Treat the let syntax as a guided preview.",
        "Add println!(\"\"); and run cargo clippy -- -D warnings. Interpret Clippy's empty-string suggestion, apply it, and verify a clean run.",
        "Run cargo check, cargo test, and cargo clippy -- -D warnings on the greeting. Explain what additional work each command performs instead of calling them interchangeable.",
    ),
    "application": (
        "Create a tiny startup-banner crate that prints a service name and a fixture model version. This is presentation only; do not add networking or model dependencies.",
        "Create a tiny readiness-report crate that prints two fixed lines: process started and model not loaded. Explain why this is not yet a real health endpoint.",
        "Write the exact Cargo commands a future CI job should run for formatting, compilation, lints, and tests. Execute them locally in that order.",
        "Add a comment describing where a future backend would hand control to startup logic, while keeping main limited to the constructs taught in L00. Explain why this is only a marker, not architecture.",
    ),
}


def next_review(stage: int, rating: str, reviewed_on: date) -> tuple[int, date]:
    """Return the next review stage and date.

    Stage 0 represents the one-day interval. A normal successful recall advances
    one stage, an easy recall advances two, a hard recall repeats the interval,
    and an incorrect recall returns to stage 0.
    """

    if not 0 <= stage < len(INTERVAL_DAYS):
        raise ValueError(f"stage must be between 0 and {len(INTERVAL_DAYS) - 1}")
    if rating not in RATINGS:
        raise ValueError(f"rating must be one of {sorted(RATINGS)}")

    if rating == "again":
        new_stage = 0
    elif rating == "hard":
        new_stage = stage
    elif rating == "good":
        new_stage = min(stage + 1, len(INTERVAL_DAYS) - 1)
    else:
        new_stage = min(stage + 2, len(INTERVAL_DAYS) - 1)

    return new_stage, reviewed_on + timedelta(days=INTERVAL_DAYS[new_stage])


def build_practice_bank(lesson: dict) -> dict:
    """Build a deterministic, lesson-specific practice bank."""

    lesson_id = lesson["id"]
    intensity = lesson.get("practice_intensity")
    if intensity not in {None, "standard", "high"}:
        raise ValueError(f"unknown practice intensity for {lesson_id}")
    count = 10 if intensity == "high" or (intensity is None and lesson_id in TRICKY_LESSONS) else 4
    categories = []
    topics = lesson["topics"]
    objectives = lesson["objectives"]
    explicit_fixtures = lesson.get("practice_fixtures")

    for category_id, title, description in PRACTICE_CATEGORIES:
        if isinstance(explicit_fixtures, dict) and category_id in explicit_fixtures:
            prompts = tuple(explicit_fixtures[category_id])
            if len(prompts) != count or any(not isinstance(prompt, str) or not prompt.strip() for prompt in prompts):
                raise ValueError(
                    f"{lesson_id} must define exactly {count} non-empty {category_id} practice fixtures"
                )
        elif lesson_id == "L00":
            prompts = L00_PRACTICE[category_id]
        else:
            prompts = []
            for index, template in enumerate(QUESTION_TEMPLATES[category_id][:count]):
                prompts.append(
                    template.format(
                        topic=topics[index % len(topics)],
                        related=topics[(index + 1) % len(topics)],
                        objective=objectives[index % len(objectives)],
                        connection=lesson["backend_connection"],
                        tool=TOOLS[index % len(TOOLS)],
                    )
                )
        questions = [
            {
                "id": (
                    f"{lesson_id}-V{lesson['practice_id_version']:02d}-{category_id.upper()}-{index:02d}"
                    if lesson.get("practice_id_version") is not None
                    else f"{lesson_id}-{category_id.upper()}-{index:02d}"
                ),
                "prompt": prompt,
                "category": category_id,
            }
            for index, prompt in enumerate(prompts, start=1)
        ]
        categories.append(
            {
                "id": category_id,
                "title": title,
                "description": description,
                "questions": questions,
            }
        )

    return {
        "lesson_id": lesson_id,
        "intensity": "high" if count == 10 else "standard",
        "required_per_category": count,
        "total_questions": count * len(PRACTICE_CATEGORIES),
        "categories": categories,
    }


def practice_prompt_digest(question_id: str, prompt: str) -> str:
    """Bind credited evidence to the exact prompt text the learner answered."""

    encoded = f"{question_id}\0{prompt}".encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def dependency_fixture_context_digest(lesson: dict) -> str | None:
    """Identify the exact toolchain and dependency selection behind versioned fixtures."""

    if lesson.get("practice_id_version") is None:
        return None
    context = lesson.get("practice_fixture_context")
    if not isinstance(context, dict):
        return None
    required_keys = ("prepared_on", "rust_version", "dependency_versions")
    if not all(isinstance(context.get(key), str) and context[key].strip() for key in required_keys):
        return None
    canonical = {
        "practice_id_version": lesson["practice_id_version"],
        **{key: context[key].strip() for key in required_keys},
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def dependency_practice_ready(lesson: dict) -> bool:
    """Return whether a versioned dependency lesson has concrete prompt fixtures."""

    if lesson.get("practice_id_version") is None:
        return True
    count = 10 if lesson.get("practice_intensity") == "high" else 4
    fixtures = lesson.get("practice_fixtures")
    context = lesson.get("practice_fixture_context")
    if not isinstance(fixtures, dict) or not isinstance(context, dict):
        return False
    if not all(isinstance(context.get(key), str) and context[key].strip() for key in ("prepared_on", "rust_version", "dependency_versions")):
        return False
    try:
        prepared_on = date.fromisoformat(context["prepared_on"])
    except ValueError:
        return False
    age = (date.today() - prepared_on).days
    if not 0 <= age <= DEPENDENCY_FIXTURE_MAX_AGE_DAYS:
        return False
    if dependency_fixture_context_digest(lesson) is None:
        return False
    categories_are_complete = all(
        isinstance(fixtures.get(category_id), list)
        and len(fixtures[category_id]) == count
        and all(isinstance(prompt, str) and prompt.strip() for prompt in fixtures[category_id])
        for category_id, _, _ in PRACTICE_CATEGORIES
    )
    if not categories_are_complete:
        return False
    normalized_prompts = [
        prompt.strip().casefold()
        for category_id, _, _ in PRACTICE_CATEGORIES
        for prompt in fixtures[category_id]
    ]
    return len(normalized_prompts) == len(set(normalized_prompts))


MAINTENANCE_MODIFIERS = {
    "conceptual": "Answer from memory with a fresh example and counterexample drawn only from this lesson. Do not reuse the wording of an earlier answer.",
    "coding": "Use fresh names and literal values, add one new boundary case within this lesson's scope, and show the tool result.",
    "behavior_debug": "Use different fixture values, record the incorrect behavior before editing, and prove the corrected observable behavior.",
    "build_error": "Use different names or literals, predict the primary diagnostic before compiling, and explain the compiler spans after the repair.",
    "static_analysis": "Use a fresh tiny target, preserve the warning or lint output before repair, and show the clean rerun.",
    "application": "Change the fixture name, data, or version while keeping every construct inside this lesson and its prerequisites.",
}


def build_maintenance_practice_set(lesson: dict, sequence: int, questions_per_category: int = 1) -> dict:
    """Build a deterministic fresh-practice snapshot for a completed lesson."""

    if sequence < 1:
        raise ValueError("maintenance sequence must be positive")
    if questions_per_category not in {1, 2, 4}:
        raise ValueError("questions_per_category must be 1, 2, or 4")
    fixed_bank = build_practice_bank(lesson)
    fixed_by_category = {category["id"]: category for category in fixed_bank["categories"]}
    categories = []
    for category_offset, (category_id, title, description) in enumerate(PRACTICE_CATEGORIES):
        questions = []
        source_questions = fixed_by_category[category_id]["questions"][:4]
        assert source_questions
        for slot in range(questions_per_category):
            source = source_questions[(sequence + slot + category_offset - 1) % len(source_questions)]
            variation_value = sequence * 100 + category_offset * 10 + slot + 1
            prompt = (
                f"Fresh variation of {source['id']}: {source['prompt']}\n\n"
                f"Variation constraint {variation_value}: {MAINTENANCE_MODIFIERS[category_id]} "
                f"Do not introduce concepts from lessons after {lesson['id']}."
            )
            questions.append(
                {
                    "id": f"{lesson['id']}-XP-{sequence:06d}-{category_id.upper()}-{slot + 1:02d}",
                    "category": category_id,
                    "prompt": prompt,
                    "concept_ids": sorted(
                        {
                            concept_id
                            for exercise in lesson.get("exercises", [])
                            for concept_id in exercise.get("concept_ids", [])
                        }
                    ),
                    "expected_evidence": [
                        f"Answers the source objective represented by {source['id']}",
                        "Uses fresh evidence rather than copying an earlier response",
                        f"Stays within {lesson['id']} and its prerequisite concepts",
                    ],
                }
            )
        categories.append(
            {
                "id": category_id,
                "title": title,
                "description": description,
                "questions": questions,
            }
        )
    return {
        "generator_version": 1,
        "lesson_id": lesson["id"],
        "sequence": sequence,
        "questions_per_category": questions_per_category,
        "total_questions": questions_per_category * len(PRACTICE_CATEGORIES),
        "categories": categories,
    }


def lesson_pacing(state: dict, on_date: date) -> dict:
    """Calculate completion quota usage for the learner's local date."""

    policy = state.get("pacing_policy", {"daily_lesson_limit": 2, "weekly_lesson_limit": 5})
    events = state.get("lesson_completion_events", [])
    today_key = on_date.isoformat()
    week_key = on_date.isocalendar()[:2]
    daily = 0
    weekly = 0
    for event in events:
        completed_on = date.fromisoformat(event["date"])
        if completed_on.isoformat() == today_key:
            daily += 1
        if completed_on.isocalendar()[:2] == week_key:
            weekly += 1
    daily_limit = policy["daily_lesson_limit"]
    weekly_limit = policy["weekly_lesson_limit"]
    return {
        "daily_used": daily,
        "daily_limit": daily_limit,
        "weekly_used": weekly,
        "weekly_limit": weekly_limit,
        "can_complete_lesson": daily < daily_limit and weekly < weekly_limit,
        "blocked_by": [
            reason
            for reason, blocked in (
                ("daily", daily >= daily_limit),
                ("weekly", weekly >= weekly_limit),
            )
            if blocked
        ],
    }


def record_lesson_completion(state: dict, lesson_id: str, on_date: date, mode: str) -> dict:
    """Record one pacing-enforced initial or revalidation completion."""

    if mode not in {"initial", "revalidation"}:
        raise ValueError("completion mode must be initial or revalidation")
    pacing = lesson_pacing(state, on_date)
    if not pacing["can_complete_lesson"]:
        reasons = " and ".join(pacing["blocked_by"])
        raise ValueError(f"lesson completion blocked by the {reasons} pacing limit")
    events = state.setdefault("lesson_completion_events", [])
    event = {
        "id": f"completion-{len(events) + 1:06d}",
        "date": on_date.isoformat(),
        "lesson_id": lesson_id,
        "mode": mode,
    }
    events.append(event)
    progress = state.setdefault("lesson_progress", {}).setdefault(
        lesson_id,
        {"attempts": 0, "best_score_percent": None, "completed_on": None},
    )
    progress["status"] = "complete"
    progress["mastery_epoch"] = progress.get("mastery_epoch", 0) + 1
    if progress.get("completed_on") is None:
        progress["completed_on"] = on_date.isoformat()
    if mode == "revalidation":
        progress["last_revalidated_on"] = on_date.isoformat()
        progress.pop("revalidation_reason", None)
    state["last_updated"] = on_date.isoformat()
    return event
