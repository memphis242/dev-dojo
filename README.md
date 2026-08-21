# Dev Dojo

Dev Dojo is a collection of long-running mastery environments for building and
operating production-shaped software. It is designed for an experienced
engineer learning unfamiliar languages, platforms, and operational disciplines
from first principles, with an AI trainer that teaches, reviews evidence, and
maintains the curriculum over time.

The learner-facing interface for every dojo is a local web application. Lessons,
practice, reviews, submissions, evaluations, progress, and capstone work are
rendered there. Durable structured data records the learning evidence behind
that interface.

## Destination

The collection starts with a Rust application dojo and extends into a web
deployment journey. The shared destination is an internet-facing web service
with bounded model inference, an external dependency, justified persistent
data, immutable releases, observable failures, and tested recovery.

The goal is not to accumulate completed lessons. It is to build the ability to
explain, implement, test, secure, deploy, observe, diagnose, and recover a
realistic system with evidence.

## Dojos

| Dojo | Focus |
| --- | --- |
| `rust/` | Rust foundations and a path toward an ML-backed HTTP service. |
| `linux-sysadmin/` | Safe host operation, services, identities, storage, limits, and recovery. |
| `networking/` | IP networking, DNS, HTTP, TLS, proxies, firewalls, and packet diagnosis. |
| `containerization/` | Images, build contexts, runtime identity, local composition, and provenance. |
| `databases/` | Data modeling, transactions, migrations, backup, restore, RPO, and RTO. |
| `continuous-deployment/` | CI gates, immutable artifacts, promotion, provenance, and rollback. |
| `infra-as-code/` | Declarative infrastructure, plans, state, drift, identity, and teardown. |
| `distributed-infra/` | Scheduling, discovery, ingress, rollout, failure domains, and multi-node recovery. |
| `ml-ops/` | Model artifacts, inference runtimes, provenance, promotion, quality gates, and rollback. |
| `security-engineering/` | Threat modeling, identity, authorization, hardening, auditability, and credential response. |
| `deployment-operations/` | Observability, SLOs, incidents, capacity, runbooks, and system recovery. |

Virtualization is taught as a lab boundary within `linux-sysadmin/`, not as a
separate dojo. The recommended deployment sequence and ownership boundaries are
described in [DEPLOYMENT_DOJOS.md](DEPLOYMENT_DOJOS.md).

## How a dojo works

Each dojo is independent. Its directory contains its own curriculum, learner
state, reviews, submissions, evaluations, practice sessions, exercises, and
capstone contract. Evidence does not automatically transfer between dojos.

A typical lesson loop is:

1. Read the teaching material and complete the local, bounded exercise.
2. Answer practice prompts in conceptual, implementation, debugging, repair,
   static-analysis, and application categories.
3. Submit artifacts, command results, and explanations through the web app.
4. Ask the trainer to evaluate the submission.
5. Receive feedback, future review items, and either a focused retry or a
   protected completion event.

Lesson completion requires passing the required checks, sufficient evaluation
evidence, correct coverage of the lesson's required practice, and no critical
misconception. Reviews and maintenance practice protect retention. Daily and
weekly completion limits intentionally favor steady learning over rapid
checklist completion.

## Repository structure

```text
.
├── rust/                     # Independent Rust learning application
├── linux-sysadmin/           # Deployment dojos, each with isolated state
├── networking/
├── containerization/
├── databases/
├── continuous-deployment/
├── infra-as-code/
├── distributed-infra/
├── ml-ops/
├── security-engineering/
├── deployment-operations/
├── dojo_platform/            # Shared deployment-dojo server, state, and web UI
├── tests/                    # Shared deployment-platform checks
├── DEPLOYMENT_DOJOS.md       # Deployment curriculum map and discipline boundaries
├── DOJO_BLUEPRINT.md         # Reference for designing future dojos
└── AGENTS.md                 # Trainer and repository maintenance contract
```

The deployment dojos use the shared `dojo_platform/` implementation for local
HTTP serving, durable state transitions, grading records, pacing, reviews,
rollback, maintenance practice, and the browser UI. Each deployment dojo has a
small `dojo_server.py` and `dojo_admin.py` entrypoint that selects only that
dojo's data. The Rust dojo currently has its own application implementation.

There is no central browser hub yet. Start the specific dojo you want to use.

## Start a dojo

For example, to open the ML Operations dojo:

```sh
cd ml-ops
python3 dojo_server.py
```

The server prints its local URL, normally
<http://127.0.0.1:8000>. Open it in a browser. Only one dojo can use the
default port at a time; choose another port when running multiple dojos:

```sh
python3 dojo_server.py --port 8123
```

Run a non-mutating integrity check for the selected deployment dojo with:

```sh
python3 dojo_admin.py check-integrity
```

The learner uses the web interface. Do not edit files under a dojo's `data/`
directory to advance progress. Trainer actions use the protected service and
administrative commands so that evidence, prerequisites, pacing, and rollback
rules remain valid.

## Maintaining or extending the collection

Read [AGENTS.md](AGENTS.md) before changing a dojo. It defines the learner
contract, evaluation requirements, spaced-repetition behavior, safety rules,
and persistence requirements. Use [DOJO_BLUEPRINT.md](DOJO_BLUEPRINT.md) when
creating a new dojo, and keep domain-specific content and evidence inside that
dojo rather than at the repository root.
