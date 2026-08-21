## 10. System Administration, DevOps, and MLOps Dojo seed brief

### 10.1 Learner destination

The learner should become proficient at designing, deploying, securing,
observing, diagnosing, backing up, restoring, and evolving production-shaped web
applications with multiple components. The target application should include:

- an internet-facing web service;
- a machine-learning execution environment;
- at least one external service dependency;
- persistent data with a justified storage design;
- CI and CD;
- observability;
- tested degraded modes and fallback paths;
- tested data backup and recovery;
- an explicit cybersecurity posture.

The learner should finish able to defend operational decisions with commands,
measurements, failure evidence, threat models, restore results, and runbooks.

### 10.2 Curriculum progression

A suitable foundation-first sequence is:

1. **Safe workstation and lab operation** - terminals, documentation, Git,
   files, permissions, safe temporary work, authorization boundaries, and
   reproducibility.
2. **Linux and shell foundations** - processes, signals, services, filesystems,
   users, groups, logs, resource limits, quoting, pipelines, exit status,
   idempotence, traps, and ShellCheck.
3. **Networking and web foundations** - addressing, routing, ports, TCP, DNS,
   HTTP, TLS, certificates, proxies, NAT, firewalls, timeouts, and packet-level
   diagnosis.
4. **Application processes and packaging** - configuration, secrets,
   dependencies, service managers, release artifacts, health, startup, and
   graceful shutdown.
5. **Containers and local composition** - images, multi-stage builds, non-root
   execution, resource bounds, Compose-style multi-service labs, networks,
   volumes, and image provenance.
6. **Reverse proxies and secure exposure** - HTTPS, certificate automation,
   routing, headers, body and rate limits, management interfaces, and safe
   public exposure.
7. **Persistent data and recovery foundations** - database lifecycle,
   migrations, object storage, data classification, backup types, encryption,
   retention, restore, RPO, and RTO.
8. **CI/CD and supply chain** - test stages, immutable artifacts, checksums,
   signatures, SBOMs, scanners, promotion, rollback, and mixed-version
   compatibility.
9. **Observability and operations** - structured logs, metrics, traces,
   correlation, SLI/SLO, alerting, capacity, load tests, runbooks, incident
   command, and postmortems.
10. **Infrastructure as code and cloud primitives** - state, plans, drift,
    identity, networks, compute, load balancers, storage, DNS, certificates,
    secrets, quotas, cost, zones, and teardown.
11. **Orchestration after container fluency** - scheduling, deployments,
    services, ingress, configuration, workload identity, probes, requests,
    limits, jobs, disruption budgets, and stateful-workload tradeoffs.
12. **MLOps foundations** - model artifacts, runtime choice, provenance,
    reproducibility, preprocessing compatibility, registry concepts, promotion,
    rollback, warmup, and quality gates.
13. **Reliable inference operations** - CPU/GPU constraints, concurrency,
    batching only when measured, queueing, memory pressure, deadlines,
    observability, canaries, shadowing, and model-unavailable behavior.
14. **External dependencies and degraded modes** - authentication, TLS, DNS
    failure, timeout, retry, backoff, idempotency, circuit breaking, cache or
    queue fallback, alternate providers, and explicit failure.
15. **Cybersecurity and incident response** - threat modeling, least privilege,
    IAM, authentication and authorization, hardening, patching, vulnerability
    management, web attack classes, auditability, credential response, and
    defensive exercises against local fixtures.
16. **Resilience and disaster recovery** - corruption, deletion, ransomware,
    credential loss, zone or provider loss, immutable backups, replication,
    restore ordering, failover, fallback independence, and full recovery drills.
17. **Capstone defense** - failure injection, disaster recovery from a clean
    environment, security review, operational review, and evidence-based
    architecture defense.

Split broad entries into several lessons as prerequisites require. Async,
orchestration, cloud, and distributed recovery should arrive only after local
process, network, container, data, and failure models are secure.

Threat modeling, least privilege, secret handling, TLS validation,
management-plane isolation, and basic web vulnerability fixtures must be taught
before the first public exposure. The later cybersecurity phase synthesizes and
deepens those controls rather than introducing them for the first time.

### 10.3 Required dedicated tool lessons

Select maintained tools at lesson time. Likely tool families include:

- Linux service management and system diagnostics;
- Bash or another shell plus ShellCheck;
- Git and release workflows;
- Docker or Podman, BuildKit, and Compose;
- Caddy, Nginx, Traefik, or another justified reverse proxy;
- TLS and certificate tooling;
- a selected CI platform;
- OpenTofu or Terraform;
- a selected cloud provider CLI and identity system;
- PostgreSQL and object storage;
- a queue or cache only after a product requirement justifies it;
- Prometheus, Grafana, OpenTelemetry, and a log system;
- Trivy or equivalent scanners and SBOM tooling;
- Kubernetes and Helm only after standalone container mastery;
- model packaging and runtimes selected for the chosen artifact and hardware;
- load and controlled-failure tools such as curl, k6, Locust, and network fault
  injection.

Teach selection criteria and failure behavior, not just command recipes.

### 10.4 High-intensity areas

At minimum, use high-intensity practice for:

- Linux permissions and privilege boundaries;
- shell safety and idempotence;
- DNS, routing, TLS, and firewall diagnosis;
- IAM, secrets, authentication, and authorization;
- container and supply-chain security;
- database migration and recovery;
- backups, point-in-time restore, RPO, and RTO;
- infrastructure state and destructive changes;
- observability and incident diagnosis;
- orchestration scheduling, networking, and failure;
- ML runtime ownership, resource exhaustion, and model rollback;
- external dependency timeouts, retries, idempotency, and fallbacks;
- threat modeling, incident response, and disaster recovery.

### 10.5 Cybersecurity learning contract

Cybersecurity must be integrated throughout the curriculum and also receive
dedicated synthesis lessons. Required coverage includes:

- assets, trust boundaries, threats, abuse cases, mitigations, and residual
  risk;
- least privilege and defense in depth;
- authentication versus authorization;
- secure defaults and management-plane isolation;
- injection, SSRF, request smuggling, XSS, CSRF, broken access control,
  insecure deserialization, dependency risk, and denial of service;
- TLS verification, certificate lifecycle, secure headers, firewall and egress
  policy;
- secret creation, distribution, rotation, revocation, and leak response;
- host, container, image, dependency, CI, infrastructure, and cloud IAM
  hardening;
- log redaction, audit evidence, alerting, vulnerability triage, and patching;
- incident containment, eradication, recovery, communication, and postmortem.

Security exercises must use supplied local or explicitly authorized targets.
The learner should reproduce and remediate vulnerabilities, verify the repair,
and explain remaining risk.

### 10.6 Backup, recovery, and fallback doctrine

This is a central theme, not one final lesson.

- Classify data and operational artifacts separately.
- Define measurable RPO and RTO before selecting mechanisms.
- Back up databases, object data, configuration, infrastructure definitions,
  secrets recovery material, container artifacts, model artifacts, and critical
  operational documentation according to their own recovery needs.
- Use encryption, retention, deletion protection, off-site or independent
  copies, and immutable copies where justified.
- Treat a backup as unproven until a restore test succeeds.
- Record restore commands, timestamps, compatibility assumptions, actual data
  loss, actual recovery time, and follow-up remediation.
- Analyze shared failure domains. Two replicas controlled by one credential or
  stored in one failure domain are not two independent recovery plans.
- Rebuild the service from a clean environment during recovery drills.
- Exercise deletion, corruption, credential loss, provider loss, and operator
  error with controlled fixtures.

Operational-control loss deserves separate drills. Recover when the normal path
is unavailable because of CI/CD failure, infrastructure-state loss, primary
registry loss, observability-platform loss, DNS or certificate control loss,
cloud-account lockout, IAM policy corruption, or loss of the normal operator
credential. Keep independently accessible infrastructure definitions, immutable
artifacts, recovery instructions, and carefully controlled emergency access.

Do not restore usable leaked credentials from backup. Distinguish encrypted
recovery material and key custody from secrets that must be revoked and
re-issued. Test break-glass access, revocation, rotation, and redeployment, and
prove backup readers cannot obtain live production credentials.

Every recovery attempt should persist:

- recovery attempt ID and affected components;
- declared and measured RPO and RTO;
- backup, artifact, and model identifiers;
- primary, secondary, or emergency recovery path;
- commands, timestamps, and validation checks;
- observed data loss and service degradation;
- unresolved risks and corrective actions.

Fallbacks must be explicit ordered policies. Depending on product semantics,
options may include:

- cached or last-known-safe results;
- a deterministic approximation or fake model;
- an alternate model or provider;
- queued work with a bounded retention policy;
- read-only operation;
- feature disablement;
- a previous immutable application or model release;
- an explicit bounded failure response.

A fallback counts only after the triggering failure is injected and the
degraded behavior, safety, observability, capacity, and recovery path are
verified. Silent incorrect results are worse than an explicit failure.

At least two capstone recovery paths must pass an independence test. Identify
whether they share an account, credential, encryption key, region, provider,
storage system, registry, automation pipeline, DNS control plane, or operator.
Shared dependencies are explicit residual risks, not independent fallback
claims.

### 10.7 Capstone stages

Build one system cumulatively:

1. Secure single-host application with service management, local TLS, logs, and
   local backup/restore.
2. Containerized multi-service application using a fake model and a mock
   external API.
3. Reverse proxy, secrets, health checks, resource limits, structured logs, and
   metrics.
4. CI/CD producing immutable scanned artifacts with promotion and rollback.
5. Real local model runtime with measured resource bounds and versioned
   artifacts.
6. Persistent data and a worker only when justified by explicit capstone
   requirements.
7. Infrastructure-as-code deployment into an isolated environment.
8. Resilient multi-zone or equivalent deployment with tested backup and
   recovery.
9. Security and incident simulations involving dependency failure, data loss,
   credential loss, capacity exhaustion, or a bad model release.
10. Clean-environment disaster recovery and final operational defense.

### 10.8 Capstone acceptance criteria

The final system should demonstrate:

- internet-facing TLS and a documented trust boundary;
- least-privilege identities and protected management interfaces;
- immutable application and model artifacts with provenance;
- at least one external dependency with bounded timeout and degraded behavior;
- an ML execution environment with explicit resource and concurrency limits;
- persistent data with measured and tested backup and restore;
- at least two justified fallback or recovery paths with analyzed independence;
- deployment rollback without rebuilding an artifact;
- centralized or coherently aggregated logs, metrics, and traces;
- defined SLI, SLO, RPO, and RTO;
- threat model, security review, incident runbooks, restore runbooks, and a
  blameless postmortem;
- failure tests for dependency loss, capacity exhaustion, credential loss,
  deployment failure, model failure, corruption, and deletion;
- at least one loss-of-control scenario in which the normal deployment or
  administration path is unavailable and an independent path restores service;
- full recovery from a clean environment;
- clear cost, portability, and provider-dependency analysis.

Do not claim high availability, disaster recovery, or defense in depth solely
from a diagram. Require observed evidence.
