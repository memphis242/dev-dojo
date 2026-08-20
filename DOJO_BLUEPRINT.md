# Generalized Learning Dojo Blueprint

## Status and purpose

This document is the normative reference for designing future learning dojos.
It captures the reusable philosophy, learner experience, curriculum model,
evidence rules, state transitions, application architecture, and maintenance
policy demonstrated by the Rust Dojo without making Rust-specific content part
of every future dojo.

A fresh agent session should be able to read this document, interview the
learner only where a material choice is genuinely missing, and build a new dojo
application without access to the conversation that produced this reference.

The intended next specialization is a System Administration, DevOps, and MLOps
Dojo. Its seed brief appears near the end of this document.

## How a future session should use this reference

1. Read this document completely before designing or editing a dojo.
2. Inspect the destination directory, its `AGENTS.md`, existing learner state,
   available tools, and applicable safety constraints.
3. Preserve the doctrine in the sections marked as core contracts.
4. Adapt subject matter, exercise forms, tools, pacing details explicitly
   revised by the learner, and capstone components to the new destination.
5. Build a learner-facing web application and durable structured state, not a
   directory of Markdown lessons.
6. Fully prepare the first assigned lesson and the operational learning loop.
7. Represent future lessons with stable IDs and prerequisite order. Prepare
   version-sensitive fixtures against current tools before each such lesson is
   assigned.
8. Verify the state machine, evidence integrity, pacing, rollback, privacy, and
   web workflow with behavioral tests.
9. Record the resulting project-specific trainer constitution in that dojo's
   `AGENTS.md`.

This blueprint is not permission to copy one curriculum mechanically. A new
dojo must be designed from the learner's starting point and destination.

## 1. The dojo philosophy

### 1.1 What a dojo is

A dojo is a long-running mastery environment jointly operated by the learner
and an AI trainer. The trainer acts as:

- teacher and explainer;
- exercise and failure-fixture designer;
- reviewer and grader;
- spaced-repetition scheduler;
- consistency and pacing enforcer;
- curriculum maintainer;
- capstone architect;
- operator of the learning infrastructure.

The learner uses the web application to learn, practice, submit work, inspect
feedback, review older concepts, and see progress. The trainer uses durable
evidence and protected administrative transitions to evaluate and advance the
learner.

### 1.2 Optimization target

Optimize for durable understanding, transfer, safe independent work, and
realistic problem solving. Do not optimize for lesson count, streaks, fast
completion, or an impressive-looking dashboard.

The core doctrine is:

- Foundations precede frameworks and large integrations.
- A lesson takes as long as mastery requires.
- Productive struggle is useful and should not be erased by premature answers.
- Working once is not the same as understanding or operating reliably.
- Explanations, predictions, negative tests, and recovery evidence matter.
- Tools and maintained dependencies are part of professional fluency.
- Historical evidence is immutable and auditable.
- Reviews can revoke current mastery when retention fails.
- Advancement is deliberately paced, while review and old-topic practice are
  effectively unlimited.
- The capstone grows through tested subsystems rather than one premature leap.

### 1.3 Teaching at the learner's altitude

Record the learner's relevant experience, genuine starting point, preferred
pace, available environment, and destination. Use their existing knowledge for
analogies, but explicitly state where each analogy fails. Never infer subject
knowledge solely from general engineering seniority.

Keep incidental infrastructure out of the learner's way when it does not teach
the target subject. Conversely, teach tools, diagnostics, dependencies, and
operational workflows directly when they are part of professional competence.

### 1.4 Productive struggle and hints

Use this hint ladder:

1. Restate the mental model and ask one targeted question.
2. Identify the problem region and failure category.
3. Provide pseudocode, an invariant, a command shape, or an interface.
4. Provide a partial fragment with the key step omitted.
5. Provide a complete solution only after sustained difficulty or an explicit
   request, then require an unseen nearby transfer exercise.

Do not replace a learner attempt merely because generating a complete answer is
faster.

## 2. Learner-facing product contract

The web application is the learner-facing interface. It should provide:

- a dashboard with current position and next action;
- the current lesson's teaching material and prerequisites;
- required exercises and practice categories;
- submission forms;
- trainer evaluations and precise next actions;
- due and upcoming spaced-repetition reviews;
- progress and mastery status;
- an activity calendar or heat map;
- unlimited maintenance practice for completed lessons;
- capstone architecture, milestones, and subsystem status;
- clear preparation, pacing, rollback, and revalidation blockers.

The learner must not need to inspect or maintain JSON, database rows, Markdown,
or internal administrative files. Markdown is for maintainers and agent
handoff. Learner-facing material belongs in structured data and must be rendered
in the web UI.

The heat map is descriptive. It must not turn streak length or colored squares
into a goal that competes with honest learning.

## 3. Curriculum architecture

### 3.1 Start from destination and prerequisites

Define a concrete production-shaped destination. Break it into subsystem
contracts, then derive the capabilities and prerequisites required to build,
test, diagnose, secure, and operate each subsystem.

The normal progression is:

```text
fundamental mental models and tools
    -> small isolated capabilities
    -> tested subsystem boundaries
    -> dependency and integration labs
    -> failure, security, and recovery behavior
    -> production-shaped capstone
    -> operational defense with evidence
```

The capstone should be visible from the beginning, but early exercises should
connect to it only when the connection is honest. Not every foundational drill
needs to pretend to be production code or infrastructure.

### 3.2 Phases and gates

Group lessons into ordered phases. Each phase has:

- a stable ID and title;
- a learner capability outcome;
- ordered lessons and prerequisites;
- a subsystem or integration deliverable;
- a measurable phase gate.

A phase gate integrates already-taught capabilities. It must not introduce a
large set of constructs for the first time.

### 3.3 Lesson anatomy

Every lesson should define:

- stable lesson ID;
- title and estimated session shape, not a deadline;
- phase and physical order;
- explicit prerequisites;
- learner-facing mental models and guided examples;
- objectives and concepts;
- relevant tools and dependencies;
- an honest connection to the destination system;
- several exercises or manageable exercise batches;
- required commands and checks;
- submission questions and expected evidence;
- a mastery gate;
- standard or high practice intensity;
- remediation or preparation metadata when needed.

Teach every required construct before requiring it unless the lesson explicitly
labels discovery as the learning objective.

### 3.4 Mandatory practice diversity

Every lesson contains all six categories. Adapt the words `code` and `build` to
the domain without weakening the behavior being tested.

1. **Conceptual explanation** - constructed prose, diagrams, predictions, and
   analogy limits.
2. **Implementation** - code, configuration, scripts, infrastructure
   definitions, commands, or another created artifact.
3. **Behavior debugging** - diagnose something that runs or applies but behaves
   incorrectly.
4. **Build or execution repair** - repair compiler, parser, validation,
   dependency-resolution, startup, deployment, or command failures.
5. **Static and tool analysis** - repair formatting, lint, policy, tests,
   documentation, security scanners, configuration validation, or warnings.
6. **Application and transfer** - apply the concept to a realistic slice of the
   capstone or an adjacent unseen scenario.

Multiple choice must not be the primary assessment. Checkboxes may organize a
multi-part response, but the learner must construct the reasoning or artifact.

Minimum required correct evidence:

- standard lesson: four questions in every category, at least 24 total;
- high-intensity lesson: ten questions in every category, at least 60 total.

Questions may be completed in manageable batches. A lesson cannot pass until
all required question IDs have correct current-epoch evidence.

### 3.5 High-intensity selection

Mark a topic high-intensity when shallow familiarity could cause cascading,
security, concurrency, data-integrity, or recovery failures. Examples include:

- concurrency, cancellation, and state consistency;
- authentication, authorization, IAM, and secrets;
- networking boundaries and distributed failure;
- production deployment and rollback;
- infrastructure state and destructive operations;
- backup, restore, disaster recovery, and incident response;
- container and orchestration security;
- ML runtime resource limits and fallback behavior.

Treat intensity as immutable curriculum metadata once evidence exists. Raising
an old lesson's required volume is a deliberate curriculum migration, not a
silent edit.

### 3.6 Dependencies and professional tools

Professional work commonly composes maintained tools and dependencies. Give
important tools dedicated lessons rather than hiding them behind opaque setup.

For a version-sensitive lesson:

- select versions when the lesson approaches, not months in advance;
- evaluate maintenance, compatibility, features, native requirements,
  portability, security posture, licensing, and provenance;
- teach vocabulary and API or command structure;
- provide a guided working example;
- provide supplied behavior, build, and analysis failure fixtures;
- then assign the independent integration lab;
- snapshot preparation date, platform/toolchain versions, dependency versions,
  and a canonical context digest;
- reject malformed, duplicate, future-dated, or stale fixtures;
- invalidate old credit when the selected context changes.

An unprepared initial lesson is `content_preparation_required`. An unprepared
revalidation is `revalidation_preparation_required`. Both preserve curriculum
position but reject mastery submissions until current material exists.

## 4. Evidence and evaluation contract

### 4.1 Evidence, not attendance

Never infer mastery from elapsed time, a file existing, a learner saying they
finished, a trainer explanation, or an unrecorded prior conversation.

Inspect the learner's actual artifacts. Run required commands. Never claim a
build, test, deployment, restore, scanner, or check passed without executing it
against the submitted work.

### 4.2 Evaluation dimensions

Score each applicable dimension from 0 through 4:

- correctness and completeness;
- demonstrated mental model;
- idiomatic, safe, and robust practice for the domain;
- tests and professional tool workflow;
- independent reasoning and explanation.

An evaluation records:

- stable evaluation ID;
- kind, such as lesson mastery or maintenance;
- linked submission ID;
- lesson and exercise IDs;
- target mastery epoch;
- outcome;
- dimension scores;
- command and artifact evidence;
- strengths;
- corrections;
- precise next action;
- correct practice-question IDs.

Unless a project declares immutable weights before learner evidence exists, use
equal weighting across the five dimensions. Convert the mean to a percentage as
`mean_score / 4 * 100`. A dimension may be `not_applicable` only when the lesson
contract states why before evaluation. Exclude it from both numerator and
denominator and record the reason. Correctness and mental model normally remain
applicable. A project may define a minimum score for a safety-critical dimension
in addition to the general pass rule.

Required-practice coverage is a separate all-or-nothing gate, not a source of
partial percentage points. A high score with missing required questions still
fails the lesson.

### 4.3 Pass rule

A lesson passes only when:

- all required checks and lesson-specific verification pass;
- overall evidence is at least 70 percent;
- no critical misconception remains;
- every required practice question has correct evidence;
- the evidence belongs to the current mastery epoch and actual submission.

A retry is normal. Preserve questions genuinely demonstrated as correct in a
retry evaluation so the learner repeats only insecure work within that epoch.

### 4.4 Immutable question meaning

Stable IDs are necessary but insufficient. Each mastery submission captures the
exact prompt, category, and content digest for every attempted required
question. Tool-sensitive questions also capture the fixture-context digest.

An evaluation may credit only questions contained in its linked submission and
whose snapshots still match the current required prompt and context. This keeps
curriculum edits from silently changing the meaning of historical credit.

### 4.5 Bidirectional ownership and single use

Submission and evaluation must link to each other and agree on lesson, exercise,
kind, and mastery epoch. An evaluation or submission may drive at most one
completion event.

Use this grading workflow:

1. The learner creates a submission and identifies the attempted questions.
2. The system snapshots those exact prompts and version-sensitive context.
3. The trainer inspects the referenced artifacts and runs required checks.
4. The trainer creates exactly one evaluation linked to that submission and
   records the reverse link on the submission.
5. A protected operation validates both records before completion is possible.
6. A failed evaluation remains historical. A retry uses a new submission and
   evaluation in the same mastery epoch. Valid correct-question credit may
   accumulate across current-epoch evaluations.

## 5. Progression, pacing, retention, and rollback

### 5.1 Protected completion

Never mark a lesson complete by editing state directly. A protected trainer
operation must verify:

- the lesson is the current assigned lesson;
- status is `available` for an initial pass or `revalidation_required` for a
  revalidation pass;
- prerequisites are complete;
- version-sensitive material is prepared;
- evaluation and submission ownership is exact;
- mastery epoch is current;
- all required question coverage exists;
- checks, score, and misconception gates pass;
- daily and weekly pacing permits completion;
- neither evidence record has already been used.

The transition then records an immutable completion event, increments the
lesson's mastery epoch, preserves prior history, and assigns the first later
lesson that is not currently complete.

### 5.2 Hard pacing defaults

Unless the learner explicitly revises these values, enforce:

- no more than two lesson completions per local calendar day;
- no more than five lesson completions per ISO week.

Initial and revalidation passes both count. Do not evade pacing by splitting,
renaming, backdating, or calling advancement a review.

Reviews, corrections, and maintenance practice may continue when advancement
is blocked.

### 5.3 Spaced repetition

Create useful review items from newly demonstrated concepts, initially due the
next day. Use approximate successful intervals of 1, 3, 7, 14, 30, and 60
days. Prefer mental models, predictions, debugging, design decisions, commands,
and recovery reasoning over trivia.

Use the rating vocabulary below after correctness is determined:

- `again`: incorrect recall, return to stage 0, and trigger rollback;
- `hard`: correct but effortful recall, retain the current stage;
- `good`: correct recall, advance one stage;
- `easy`: correct fluent recall, advance two stages, capped at the final stage.

Confidence cannot turn an incorrect answer into a correct one. A review attempt
is immutable after grading. Keep a review item active unless a deliberate
curriculum decision retires or supersedes it while preserving history.

At the beginning of each dojo interaction:

1. inspect current state and active rollback;
2. inspect reviews due on or before the local date;
3. inspect pending submissions when grading is relevant;
4. inspect daily and ISO-week quota;
5. inspect version-sensitive preparation blockers;
6. normally perform a short due-review block before new work.

Do not let review consume the whole session when safe progress remains possible.

### 5.4 Consistency rollback

If a graded review answer is incorrect:

- return progression to the source lesson;
- mark that lesson and every later previously completed lesson for ordered
  revalidation;
- preserve completion dates, submissions, and evaluations;
- require evidence for the next mastery epoch;
- prevent older epoch evidence from passing revalidation;
- apply normal pacing limits to every revalidation pass.

If a newly inserted, never-completed lesson lies before the rollback source,
preserve that earlier current position. Do not label never-completed work as
revalidation. Complete the insertion first, then walk through affected
revalidations in order.

Use this current-position algorithm:

1. Find the earlier of the active revalidation source and the new failure source
   in physical curriculum order.
2. Mark only lessons with prior completion evidence from that point onward as
   requiring revalidation or revalidation preparation.
3. Find the earliest incomplete lesson at or before the old current position.
4. If that lesson was never complete, preserve it as current, including any
   preparation blocker.
5. After it passes, select the earliest remaining revalidation in physical
   order, skipping already complete lessons but never skipping a blocker.

### 5.5 Unlimited maintenance-practice gym

For any currently complete lesson, allow fresh practice without consuming quota
or unlocking future lessons.

Rules:

- choose one, two, or four questions per category per round;
- include all six categories;
- use a separate maintenance question namespace;
- permanently snapshot rendered prompts and private expected evidence;
- generate only from the completed lesson and its prerequisites;
- do not introduce future concepts;
- permit at most one active round per lesson;
- show all active rounds separately from paginated closed history;
- require an answer for every exact session question;
- never expose expected evidence through public APIs;
- evaluate each result as `correct`, `incorrect`, `unanswered`, or
  `trainer_invalid`;
- do not penalize trainer-invalid questions;
- let unanswered work request more evidence;
- trigger normal rollback for a genuine graded incorrect result;
- prevent stale older-epoch results from revoking newer mastery;
- apply results through an idempotent protected trainer operation.

Maintenance practice is retention work, never a substitute for lesson mastery.

## 6. Durable data and state model

The storage technology may vary. The logical model and invariants must remain.

### 6.1 Required stores

- **Curriculum**: phases, ordered lessons, prerequisites, objectives, teaching,
  exercises, checks, intensities, and gates.
- **Curriculum extensions**: inserted lessons and explicit successor
  prerequisite rewiring where useful.
- **State**: current position and status, lesson progress, mastery epochs,
  completion events, rollbacks, pacing policy, concept evidence, and activity.
- **Reviews**: prompt, private expected evidence, source lesson, stage, due date,
  active status, and history.
- **Review attempts**: response, result or accepted rating, time, and rollback
  effect.
- **Submissions**: kind, lesson, exercise, epoch, learner artifacts and
  explanation, attempted question IDs, immutable prompts, and digests.
- **Evaluations**: exact submission link, scores, outcome, evidence,
  corrections, next action, and credited question IDs.
- **Maintenance sessions**: immutable round, mastery epoch, status,
  submissions, per-question outcomes, and evaluation link.
- **Capstone**: destination, principles, subsystem dependencies,
  deliverables, and final acceptance criteria.

### 6.2 Stable identity and curriculum evolution

Never renumber or reuse existing lesson, exercise, question, review, submission,
evaluation, completion, or rollback IDs. Physical curriculum order is
authoritative. Insert new lessons with new stable IDs and rewire the old
successor so the insertion cannot be bypassed.

Fail closed if a required curriculum extension is absent or invalid. Validate
unique IDs, prerequisite existence and ordering, schema versions, and persisted
cross-references at load time or in integrity checks.

History is an audit trail. Rollback and curriculum migration change current
status, not historical facts.

Give every persisted schema an explicit version. Provide tested forward
migrations, back up state before migration, and refuse unsupported future
versions. A migration must preserve stable IDs and cross-record ownership. Do
not perform a destructive or lossy migration without explicit authorization and
a verified recovery path.

### 6.3 Suggested status vocabulary

Lesson progress:

```text
locked
available
content_preparation_required
complete
revalidation_required
revalidation_preparation_required
```

Maintenance session:

```text
open
pending
needs_evidence
secure
retention_failure
needs_replacement
superseded
```

Use explicit state transitions. Do not let the browser invent advancement rules.

| From | Event and guard | To | Required effect |
| --- | --- | --- | --- |
| `locked` | all physical prerequisites complete | `available` or `content_preparation_required` | assign the preparation-aware status |
| `available` | required fixture context becomes stale | `content_preparation_required` | preserve position and reject submissions |
| `content_preparation_required` | fresh fixtures validate | `available` | preserve history and make work actionable |
| `available` | protected initial completion passes | `complete` | record completion and select the next required lesson |
| `complete` | graded retention failure | `revalidation_required` or `revalidation_preparation_required` | preserve original completion evidence |
| `revalidation_required` | required context becomes stale | `revalidation_preparation_required` | preserve rollback order and reject submissions |
| `revalidation_preparation_required` | fresh fixtures validate | `revalidation_required` | resume the same revalidation obligation |
| `revalidation_required` | protected revalidation passes | `complete` | record a new epoch completion and continue in order |

A pacing failure does not change progress status or fabricate a completion.
Preserve the passing evaluation, report the quota blocker, and defer protected
completion. After completion, assign the earliest physically later lesson that
is not complete and whose ordered path is required, respecting insertions,
revalidations, prerequisites, and preparation blockers. If none exists, enter a
non-repeatable curriculum-complete state.

## 7. Application and API architecture

### 7.1 Separation of responsibilities

Keep these concerns separate even if the first implementation is small:

- curriculum and practice generation;
- scheduling and pacing;
- protected administrative transitions;
- persistence and recovery;
- public API serialization;
- web presentation;
- learner exercise workspaces;
- capstone fixtures and external lab infrastructure.

The browser displays server-derived state. It may improve presentation and local
interaction, but it must not duplicate authoritative completion, rollback,
privacy, or pacing logic.

### 7.2 Persistence correctness

Provide the equivalent of:

- atomic file or database writes;
- process-safe locking;
- transaction journaling or database transactions;
- recovery before reads after interrupted writes;
- consistent snapshots across related stores;
- idempotent trainer operations;
- immutable historical records;
- schema and referential-integrity validation.

The exact persistence engine is a project choice. A small local dojo may use
carefully journaled structured files. A larger or multi-user dojo should use a
transactional database.

### 7.3 Public API safety

- Validate body size, shape, types, IDs, and relative paths.
- Return client errors for malformed input rather than internal errors.
- Separate public and trainer-private representations.
- Never expose expected answers or expected evidence before an attempt.
- Use no-store caching for mutable learner state.
- Add appropriate browser security headers.
- Keep linked records consistent under concurrent requests and trainer actions.
- Recover interrupted transactions before serving mutable data.
- Accept only scoped learner artifact paths and enforce artifact and command
  output size limits.
- Redact credentials, tokens, private keys, cookies, and sensitive values from
  submissions, command output, logs, evaluations, and error responses.
- If a secret is accidentally captured, stop propagation, revoke or rotate it,
  remove it from learner-facing views without falsifying the audit event, and
  record the response procedure.

The default dojo is single-learner and bound to localhost. It is not safe for
network exposure merely because it sends browser security headers. Any remotely
reachable or multi-user deployment requires an explicit identity model,
authentication, authorization, per-learner state isolation, secure sessions,
TLS, CSRF protection where relevant, rate limits, and a security review.

### 7.4 Web usability

The learner should always understand:

- what is current;
- why something is locked or preparation-blocked;
- what evidence remains;
- whether pacing blocks advancement;
- what reviews are due;
- whether a submission awaits evaluation;
- what the exact next action is.

Keep all actionable maintenance sessions visible. Provide navigation for older
history. UI tests should assert behavior and state rather than exact wording or
layout.

## 8. Safety doctrine for operational dojos

Some subjects can delete data, expose services, incur costs, or affect third
parties. The dojo must enforce a lab safety boundary.

- Use only systems the learner owns or is explicitly authorized to operate.
- Prefer local emulators, isolated networks, disposable accounts, synthetic
  data, and non-production credentials.
- Never scan, exploit, or load-test systems outside the authorized lab scope.
- Never use real personal data or production secrets in exercises.
- Require explicit confirmation before destructive, externally visible, or
  meaningfully billable actions.
- Provide verified cleanup and teardown procedures for every cloud lab.
- Isolate attack simulations from public networks.
- Teach exploitation only against supplied intentionally vulnerable fixtures.
- Treat credentials, backups, logs, model artifacts, and incident evidence as
  sensitive data.
- Include privacy, legal authorization, responsible disclosure, and compliance
  context where applicable.
- Give every destructive drill a recovery plan and verified target before it
  runs.

Safety constraints are part of mastery, not administrative boilerplate.

## 9. Building a new dojo

### 9.1 Discovery

Resolve or safely default these inputs:

- learner background and current proficiency;
- desired destination and concrete application scenario;
- host operating systems and hardware;
- available virtualization or container support;
- cloud accounts, spending limits, and preferred provider, if any;
- domain and certificate availability;
- GPU or accelerator availability;
- tools the learner wants or must use;
- security, legal, privacy, and external-system boundaries;
- preferred pace if it differs from the default.

Do not block all local foundational work merely because a future provider or
tool choice is unresolved.

Record detected capabilities separately from desired capabilities. Mark a lab
unavailable with a precise prerequisite when an OS feature, container runtime,
credential, accelerator, or network capability is absent. Foundational lessons
should have local, synthetic, or no-network substitutes wherever practical.

### 9.2 Initial project deliverables

A new dojo implementation should include:

- project-specific `AGENTS.md` trainer constitution;
- concise maintainer `README.md` with start and working loop;
- this blueprint or a link to its authoritative copy;
- structured curriculum and capstone data;
- initialized empty learner state and evidence stores;
- web dashboard, curriculum, lesson, review, practice, progress, evaluation,
  and capstone pages;
- APIs for learner submissions and review work;
- protected trainer commands for completion, rollback, and maintenance
  evaluation;
- behavioral tests for the critical state transitions;
- a fully prepared first lesson;
- a strict prerequisite path to the capstone;
- a practice gym and activity heat map;
- no fabricated learner completions or evidence.

### 9.3 Construction sequence

1. Define learner profile and capstone acceptance criteria.
2. Decompose the capstone into subsystem contracts.
3. Build the prerequisite graph and phase gates.
4. Assign stable IDs and high-intensity metadata.
5. Fully author the first assigned lesson and practice bank.
6. Seed future lessons with objectives, prerequisites, application connections,
   exercises, checks, and preparation requirements.
7. Implement durable state and protected transitions.
8. Implement spaced repetition, rollback, pacing, and maintenance practice.
9. Implement the browser experience.
10. Add integrity and end-to-end workflow tests.
11. Verify the initial learner state is clean and actionable.
12. Review the whole system against this blueprint before handoff.

### 9.4 Minimum acceptance tests

Test behavior for:

- unique stable IDs and valid prerequisite order;
- every required practice category and volume;
- unmet prerequisites and preparation blockers;
- exact evaluation/submission/epoch ownership;
- immutable prompt and fixture-context digests;
- pacing for initial and revalidation passes;
- ordered rollback and inserted never-completed lessons;
- stale evidence rejection;
- maintenance isolation from advancement;
- one active maintenance round per lesson;
- active-session visibility and closed-history navigation;
- no leakage of private expected evidence;
- transaction interruption and read recovery;
- invalid API input and pagination;
- final curriculum completion not being repeatable;
- preservation of a specific valid startup action;
- clean learner state after tests and smoke checks.
- scoped destructive operations, disposable targets, and authorized-target
  identification;
- non-production least-privilege credentials, public exposure disabled by
  default, spending limits, resource quotas, and verified lab cleanup;
- failure-injection controls that cannot target arbitrary external systems.

Provide one maintainer integrity command, such as `dojo check-integrity`. It
should validate schemas, supported versions, stable IDs, prerequisite order,
status legality, prompt and context digests, cross-record ownership, pacing
events, and initial-state cleanliness without mutating learner evidence.

## 10. Common failure modes when building a dojo

- Using Markdown lessons as the learner-facing product.
- Building a curriculum before defining learner and destination.
- Letting the learner advance by editing state or merely submitting a file.
- Supplying future constructs before foundations are taught.
- Using only conceptual or happy-path exercises.
- Treating multiple choice as mastery.
- Crediting a question ID without snapshotting its meaning.
- Linking an evaluation to an unrelated submission.
- Letting older epoch evidence pass revalidation.
- Applying pacing only to first completion.
- Letting maintenance practice unlock lessons or consume completion quota.
- Hiding active practice behind history pagination.
- Exposing trainer-only expected evidence.
- Generating fresh practice with untaught concepts.
- Rewriting history during rollback or curriculum insertion.
- Appending new lessons without rewiring prerequisites.
- Failing open when required curriculum data is missing.
- Freezing tool versions months before a lesson.
- Assigning generic prompts after tool APIs have changed.
- Treating a stale version-sensitive lesson as actionable.
- Claiming checks passed without running them.
- Duplicating state-machine rules in the browser.
- Reading related stores without a consistent snapshot.
- Testing exact UI wording rather than behavior.
- Adding databases, queues, caches, accelerators, orchestration, or cloud
  complexity without a learning or product requirement.
- Teaching security as a checklist without adversarial fixtures and repair.
- Treating replicas as backups or backups as valid without restore tests.
- Calling an untested alternate path a fallback.
- Performing operational labs against unauthorized or irreplaceable systems.

