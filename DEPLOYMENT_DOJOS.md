# Web deployment dojo map

## Destination

These dojos extend the Rust application dojo into a production deployment
journey. The shared destination is an internet-facing web service with bounded
model inference, an external dependency, justified persistent data, immutable
releases, observable failure behavior, and tested recovery.

Each dojo remains an independent mastery environment. Curriculum, learner
position, submissions, evaluations, reviews, maintenance practice, and
capstone evidence never cross dojo storage boundaries. Cross-dojo prerequisites
are guidance for choosing the next discipline, not permission to copy or infer
mastery evidence.

## Recommended path and ownership

| Order | Dojo | Owns | Hands forward |
| --- | --- | --- | --- |
| 1 | `linux-sysadmin` | Safe lab operation, Linux processes, services, identities, filesystems, shell safety, logs, and host limits | A reproducible single-host service and diagnostic toolkit |
| 2 | `networking` | Addressing, routing, TCP, DNS, HTTP, TLS, proxies, firewalls, timeouts, and packet diagnosis | A diagnosable HTTP and TLS topology with controlled failure fixtures |
| 3 | `containerization` | Images, build context, non-root execution, resource bounds, local composition, volumes, and provenance | A local multi-service application with a fake model and mock dependency |
| 4 | `databases` | Relational data, transactions, migrations, object data, classification, backup, restore, RPO, and RTO | Persistent-data contracts and measured restore evidence |
| 5 | `continuous-deployment` | CI gates, immutable artifacts, SBOMs, signatures, promotion, compatibility, and rollback | A release pipeline that promotes and rolls back without rebuilding |
| 6 | `infra-as-code` | Declarative provisioning, state, plans, drift, identity, networks, compute, storage, DNS, cost, and teardown | A reproducible isolated environment with state recovery |
| 7 | `distributed-infra` | Scheduling, service discovery, ingress, workload identity, probes, limits, disruption, rollout, and failure domains | A resilient multi-node deployment with failure and rollback evidence |
| 8 | `ml-ops` | Model artifacts, runtime selection, preprocessing compatibility, provenance, promotion, resource bounds, quality gates, and model rollback | A versioned and bounded inference runtime |
| 9 | `security-engineering` | Threat modeling, IAM, authentication, authorization, hardening, adversarial fixtures, auditability, and credential response | A tested security posture and residual-risk register |
| 10 | `deployment-operations` | Observability, SLI and SLO design, dependency degradation, capacity, incidents, runbooks, cross-system recovery, and final defense | The complete production-shaped deployment and operational defense |

Security controls are introduced in every earlier dojo at the point where a
trust boundary first appears. The security-engineering dojo synthesizes and
deepens those controls; it is not the first place they are taught.

Virtual machines are a useful disposable lab boundary and an important cloud
mental model, but they are not an independent capstone subsystem here.
Virtualization lifecycle, isolation, snapshots, virtual networking, and safe
teardown therefore live in the Linux administration curriculum. Container and
distributed-infrastructure lessons explicitly identify where their isolation
models differ from virtual machines.

## Boundary rules

- Linux administration owns one-host behavior. Deployment operations owns
  service-level operating evidence and incident coordination.
- Networking owns protocol and packet behavior. Distributed infrastructure
  applies those models to schedulers, ingress, discovery, and failure domains.
- Containerization owns image construction and local composition. Continuous
  deployment owns artifact promotion. Distributed infrastructure owns runtime
  scheduling.
- Databases owns data correctness and restore mechanics. Deployment operations
  owns coordinated recovery of the whole service.
- Infrastructure as code owns provisioned resource state. Distributed
  infrastructure owns workload behavior on those resources.
- ML operations owns model and inference lifecycle. Deployment operations owns
  the product-level degraded mode when inference is unavailable.
- Queues, caches, accelerators, clouds, and orchestration are introduced only
  when a product requirement or measurement justifies them.

## Shared application platform

The deployment dojos use one collection-wide, standard-library Python platform
for the learner-facing web application and protected trainer transitions. Each
dojo supplies its own curriculum, first-lesson material, practice context,
state, evidence ledgers, and capstone contract.

The shared platform owns:

- atomic and journaled JSON persistence with one lock per dojo;
- curriculum and schema validation;
- immutable prompt snapshots and content digests;
- evaluation and submission ownership checks;
- daily and weekly pacing;
- spaced repetition and ordered rollback;
- maintenance practice isolated from advancement;
- public serialization that withholds expected evidence;
- a localhost-only web API and browser application;
- protected trainer commands and a non-mutating integrity check.

The browser renders server-derived state. It does not decide completion,
rollback, pacing, preparation readiness, or evidence validity.
