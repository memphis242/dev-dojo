# Dev Dojo

Dev Dojo is a collection of long-running mastery environments for building and
operating production-shaped software. It is designed for an experienced
engineer learning unfamiliar languages, platforms, and operational disciplines
from first principles, with an AI trainer that teaches, reviews evidence, and
maintains the curriculum over time.

One web application serves all eleven dojos for a single learner. Lessons,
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

| Dojo | Lessons | Focus |
| --- | --- | --- |
| `rust/` | 36 | Rust foundations and a path toward an ML-backed HTTP service. |
| `linux-sysadmin/` | 16 | Safe host operation, services, identities, storage, limits, and recovery. |
| `networking/` | 16 | IP networking, DNS, HTTP, TLS, proxies, firewalls, and packet diagnosis. |
| `containerization/` | 16 | Images, build contexts, runtime identity, local composition, and provenance. |
| `databases/` | 16 | Data modeling, transactions, migrations, backup, restore, RPO, and RTO. |
| `continuous-deployment/` | 16 | CI gates, immutable artifacts, promotion, provenance, and rollback. |
| `infra-as-code/` | 16 | Declarative infrastructure, plans, state, drift, identity, and teardown. |
| `distributed-infra/` | 16 | Scheduling, discovery, ingress, rollout, failure domains, and multi-node recovery. |
| `ml-ops/` | 16 | Model artifacts, inference runtimes, provenance, promotion, quality gates, and rollback. |
| `security-engineering/` | 16 | Threat modeling, identity, authorization, hardening, auditability, and credential response. |
| `deployment-operations/` | 20 | Observability, SLOs, incidents, capacity, runbooks, and system recovery. |

Virtualization is taught as a lab boundary within `linux-sysadmin/`, not as a
separate dojo.

## Recommended order

Dojos are independent environments, so nothing in the software enforces an
order across them. The order below is a learning recommendation: it puts each
discipline after the disciplines whose vocabulary and lab substrate it assumes.
Cross-dojo prerequisites are guidance for choosing what to study next. They
never transfer mastery evidence, and no dojo reads another dojo's state.

### Prerequisites

| Dojo | Study after | Because it assumes |
| --- | --- | --- |
| `rust` | - | Nothing. It builds the application the deployment journey later ships. |
| `linux-sysadmin` | - | Nothing. It establishes the safe, disposable lab every later dojo uses. |
| `networking` | `linux-sysadmin` | Shell safety, processes, and privileges, so packet work is diagnosis rather than guesswork. |
| `containerization` | `linux-sysadmin`, `networking` | Namespaces, users, and mounts from one side; published ports and name resolution from the other. |
| `infra-as-code` | `linux-sysadmin`, `networking` | The resources being declared are hosts, addresses, routes, and identities. |
| `databases` | `linux-sysadmin`, `containerization` | Durable storage and process supervision, plus a reproducible way to run an engine locally. |
| `continuous-deployment` | `rust`, `containerization` | Something worth building and testing, and an immutable artifact format to promote. |
| `distributed-infra` | `containerization`, `networking`, `infra-as-code` | Workloads to schedule, a network model to reason about, and declared infrastructure to run them on. |
| `ml-ops` | `rust`, `containerization`, `continuous-deployment` | A service to embed inference in, a way to package a runtime, and a promotion and rollback mechanism to specialize. |
| `security-engineering` | `networking`, `containerization`, `databases`, `infra-as-code` | The trust boundaries it synthesizes are introduced in those dojos as they first appear. |
| `deployment-operations` | `continuous-deployment`, `databases`, `distributed-infra`, `ml-ops`, `security-engineering` | It operates and defends the whole system, so it needs every part of it to exist. |

### Waves, four at a time

Each wave lists what becomes eligible once the previous waves are complete. No
wave exceeds four dojos, so a full slate is always workable. Dojos within a
wave are independent of each other and may be studied in any order or
concurrently.

| Wave | Study in parallel | Newly unlocked by finishing this wave |
| --- | --- | --- |
| 1 | `rust`, `linux-sysadmin` | `networking` |
| 2 | `networking` | `containerization`, `infra-as-code` |
| 3 | `containerization`, `infra-as-code` | `databases`, `continuous-deployment`, `distributed-infra` |
| 4 | `databases`, `continuous-deployment`, `distributed-infra` | `ml-ops`, `security-engineering` |
| 5 | `ml-ops`, `security-engineering` | `deployment-operations` |
| 6 | `deployment-operations` | The capstone is defended. |

Waves 1 and 2 are deliberately narrow. `rust` is by far the longest dojo at 36
lessons, so in practice it stays open across waves 1 and 2 while
`linux-sysadmin` and then `networking` run beside it. That is the intended
shape: two foundations first, then the slate widens.

If you would rather keep four tracks busy from the start, the honest way to do
it is depth rather than breadth: run `rust` and `linux-sysadmin` as the two
study tracks, and use the remaining capacity for the maintenance practice and
due reviews those two dojos generate. Starting a dojo whose prerequisites are
unmet produces lessons you can read but cannot practice safely.

Ownership boundaries between adjacent disciplines, and the artifact each dojo
hands forward, are described in [docs/deployment-dojos.md](docs/deployment-dojos.md).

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
├── web_shared/               # One dark stylesheet served by every dojo
├── tests/                    # Shared deployment-platform checks
├── docs/                     # Repository documentation besides the `README.md` and `AGENTS.md`
├── docs/deployment-dojos.md  # Deployment curriculum map and discipline boundaries
├── docs/dojo-blueprint.md    # Reference for designing future dojos
└── AGENTS.md                 # Trainer and repository maintenance contract
```

The deployment dojos use the shared `dojo_platform/` implementation for local
HTTP serving, durable state transitions, grading records, pacing, reviews,
rollback, maintenance practice, and the browser UI. Each deployment dojo has a
small `dojo_server.py` and `dojo_admin.py` entrypoint that selects only that
dojo's data. The Rust dojo has its own application implementation.

Both applications present the same interface: a sidebar shell, a dashboard, a
phased curriculum, a lesson view with teaching, exercise, practice bank, and
submission form, reviews, a maintenance gym, progress, evaluations, and the
capstone contract. They share one stylesheet, `web_shared/styles.css`, which
each server resolves after its own `web/` directory. Editing that single file
restyles every dojo at once.

## Run the collection

From the repository root on Linux, run the Python standard-library server.

```sh
python3 serve.py --port 8765
```

Open <http://127.0.0.1:8765/>. Follow the suggested waves or choose any dojo.
Each has a direct address such as `/rust/` or `/networking/`. Study from
multiple devices by connecting to the same deployment. All devices share one
learner record per dojo. The server reads and writes the existing `*/data/`
directories. Separate copies of the repository do not synchronize.

### OpenAI trainer

Set `OPENAI_API_KEY` in the server environment before starting it. Optionally
set `OPENAI_MODEL` to a text model available to your project that supports the
[Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create).
The default is `gpt-5-mini`. Leave the key unset to study without AI.
Keep the key outside the repository. No key is entered into the browser.

On an open lesson select **Ask the trainer**. Review the lesson context and
optionally copy draft answers into the editable message. Each send is a
separate billed request. The server requests `store: false` and keeps no chat
history. Include relevant code and diagnostics directly. The model cannot
open a device-local path or execute checks. Formal evaluation, maintenance
grading and completion still use the protected trainer workflow.

### Deploy on one Linux host

1. Point a hostname at the host and allow HTTPS and HTTP for Caddy. Install
   Python 3.11 or newer, systemd and Caddy 2.8 or newer. Create an unprivileged
   service account named `dojo` and put the checkout in `/srv/dev-dojo`.
   Give that account read access to the checkout and write access to each
   dojo's `data/` directory and files. Use the learner's local timezone.
2. Create a root-only file `/etc/dev-dojo.env` with a line
   `OPENAI_API_KEY=your-key` or leave the file empty to disable feedback.
   Copy [dev-dojo.service](docs/deploy/dev-dojo.service) into
   `/etc/systemd/system/`, then run `sudo systemctl daemon-reload` and
   `sudo systemctl enable --now dev-dojo`. Check
   `curl --fail http://127.0.0.1:8765/rust/api/health`.
3. Run `caddy hash-password` interactively. In the [Caddy site block](docs/deploy/Caddyfile),
   replace the example hostname and hash placeholder. Add the block to the
   active Caddy configuration, validate it with `caddy validate --config /etc/caddy/Caddyfile`
   and reload Caddy. Verify the public URL requires a password and sign in
   as `learner`. Keep the Python listener on loopback. Anyone admitted can
   change progress and spend the configured API budget.
4. Keep a single persistent checkout. Stop the service before backing up or
   replacing its data. Preserve each dojo's state, submissions, reviews,
   attempts, practice sessions, evaluations and any locally prepared curriculum
   when upgrading. Never overwrite live learner records with repository seeds.

## Standalone study without the collection trainer

For example, to open the ML Operations dojo:

```sh
cd ml-ops
python3 dojo_server.py
```

The server prints its local URL, normally
<http://127.0.0.1:8000>. Open it in a browser. Only one dojo can use the
default port at a time; choose another port when running several dojos in
parallel, which the recommended waves above assume you will:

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
and persistence requirements. Use [docs/dojo-blueprint.md](docs/dojo-blueprint.md) when
creating a new dojo, and keep domain-specific content and evidence inside that
dojo rather than at the repository root.
