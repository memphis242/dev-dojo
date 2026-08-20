# Deployment dojo platform contract

This file defines the stable version 1 data contract shared by the deployment
dojos. Each dojo owns its own `data/` directory and evidence ledgers.

## Curriculum

`data/curriculum.json` is an object with:

- `schema_version`: `1`;
- `dojo`: `id`, `title`, `short_title`, `description`, `scope`,
  `entry_requirements`, and `safety_boundary`;
- `grading`: `pass_percent` and exactly five dimension records;
- `practice`: `generator_version` and the six category records;
- `phases`: ordered phase records.

A phase has `id`, `title`, `outcome`, `gate`, and ordered `lessons`. A lesson
has:

- `id`, `title`, `duration`, and ordered `prerequisites`;
- `objectives`, `topics`, `tools`, and `capstone_connection`;
- non-empty `teaching` blocks with `title`, `body`, and optional `code`;
- non-empty `exercises` with stable `id`, `title`, `brief`, `steps`, `checks`,
  and `submission_questions`;
- `required_checks`, `mastery_gate`, and `practice_intensity` (`standard` or
  `high`);
- `version_sensitive`;
- `preparation` with `status` (`ready` or `required`), `prepared_on`,
  `max_age_days`, `context`, and `context_digest`;
- optional `practice_prompts`, keyed by all six category IDs, for explicitly
  authored prompts.

Every lesson depends on the immediately preceding physical lesson. The first
lesson has no prerequisites, is not version-sensitive, has ready preparation,
contains complete teaching material, and supplies exactly four explicit prompts
in every category. A future version-sensitive lesson remains preparation
blocked until its context contains current tool versions and exact category
fixtures whose canonical digest matches `context_digest`.

The category IDs are:

1. `conceptual`
2. `implementation`
3. `behavior_debug`
4. `execution_repair`
5. `static_analysis`
6. `application`

Standard lessons require four questions in every category. High-intensity
lessons require ten.

## Learner state

`data/state.json` is an object with schema version, dojo ID, learner profile,
current phase and lesson IDs, current status, exact next action, pacing policy,
lesson completion events, rollback records, lesson progress, concept mastery,
and activity records.

Every curriculum lesson has one progress record. The first is `available`; all
others begin `locked`. Progress records contain `status`, `attempts`,
`best_score_percent`, `completed_on`, and `mastery_epoch`. A clean dojo starts
with epoch zero, no completion, no rollback, and no fabricated evidence.

## Evidence ledgers

`reviews.json`, `review_attempts.json`, `submissions.json`, `evaluations.json`,
and `practice_sessions.json` are objects with `schema_version: 1`, matching
`dojo_id`, and an `items` array. IDs are stable and never reused.

Mastery submissions snapshot every selected question ID, category, exact
prompt, prompt digest, and fixture-context digest. Submission and evaluation
records link bidirectionally and agree on kind, dojo, lesson, exercise, and
mastery epoch. Both records are single-use for completion.

Review expected evidence and maintenance expected evidence are trainer-private.
Public API serializers omit them.

## Capstone

`data/capstone.json` contains `schema_version`, `dojo_id`, `title`, `purpose`,
`system_context`, `principles`, ordered `subsystems`, `acceptance_criteria`,
`deferred_decisions`, and `handoff`. Subsystems name their curriculum phase and
the concrete evidence they require.

## Python adapter

Every dojo has thin `dojo_server.py` and `dojo_admin.py` entry points. They add
the repository root to `sys.path`, then call:

```python
from dojo_platform.server import main
main(DOJO_ROOT)
```

and:

```python
from dojo_platform.admin import main
main(DOJO_ROOT)
```

The shared platform is localhost-only. It is not a remotely deployable or
multi-user service.
