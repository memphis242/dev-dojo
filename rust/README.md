# Rust Dojo

The dojo is a local web application for learning Rust deliberately while
building toward an ML-backed HTTP service. The browser shows the curriculum,
current lesson, reviews, progress, submissions, trainer evaluations, and the
evolving capstone architecture. A practice gym generates fresh exercises for
completed lessons whenever the learner wants more retention work.

## Start the dojo

```sh
python3 dojo_server.py
```

Open <http://127.0.0.1:8000>. No Python packages, build step, account, or network
connection are required.

Rust itself is not yet installed in this environment. The first lesson walks
through installing the stable Rustup toolchain before creating any Rust code.

## Working loop

1. Start the server and open the dashboard.
2. Complete reviews due today, then open the current lesson.
3. Work in the exercise directory and submit your path, command results, and
   explanations through the site.
4. Tell Codex that a submission is ready for evaluation.
5. Codex runs the checks, records detailed feedback, schedules review items, and
   unlocks or adapts the next lesson. Refresh the Evaluations page to see it.

Every standard lesson contains at least 24 required practice questions across
six categories; difficult Rust topics contain at least 60. Lesson completion is
limited to two per day and five per ISO week. An incorrect spaced-repetition
answer returns the curriculum to its source lesson for ordered revalidation.
Fresh practice for completed lessons remains unlimited after either quota is
reached. It does not advance the curriculum, and a graded retention failure
uses the same rollback policy.

The effective curriculum contains the stable Rust sequence plus dedicated labs
for dependency selection, testing crates, JSON and YAML, SQLite and Postgres,
IPC, local ML runtimes, HTTP clients and servers, middleware, telemetry, and
supply-chain policy. Versions are selected from current evidence when each
lesson begins rather than frozen months in advance.

The JSON files in `data/` are the durable source of truth. `AGENTS.md` defines
the trainer behavior that future Codex sessions must follow.

## Building another dojo

[`docs/dojo-blueprint.md`](docs/dojo-blueprint.md) is the domain-neutral reference for
creating additional mastery-based dojo applications. It includes the seed brief
for a System Administration, DevOps, and MLOps Dojo.
