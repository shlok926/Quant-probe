# Quantum Flow — Scanner Expansion, Unified Assessment History & Audit Architecture

**Document ID:** QF-SX-ARCH-001  
**Version:** 1.1  
**Status:** Proposed — independent review corrections incorporated; approval still required  
**Classification:** Confidential — Internal Engineering  
**Baseline repository:** `quantum-flow-pqc-platform-develop` (uploaded ZIP snapshot; exact Git commit SHA not supplied)  
**Prepared for:** Quantum Flow Platform Engineering  
**Document type:** Architecture and implementation design  
**Supersedes:** Nothing. This is an additive architecture extension and does not replace SAD v1.0, TRD v1.0, Database Design v1.0 or the Threat Model v1.0.


> **Status and evidence disclaimer:** This document separates verified baseline implementation from proposed design. Proposed components, controls, APIs, tables and acceptance criteria are not claims that the corresponding functionality is already implemented, tested, approved or deployed. The architecture must be reviewed before implementation. No source code or database migration is changed by this document.

---

## Document control

| Field | Value |
|---|---|
| Document ID | QF-SX-ARCH-001 |
| Version | 1.0 |
| Status | Proposed for review |
| Baseline | Uploaded `develop` branch ZIP, snapshot dated 13-Nov-2026 |
| Owner | Engineering |
| Reviewers | Technical Lead, CISO, Backend Lead, Platform/DevOps, QA, Product Owner |
| Approval authority | To be confirmed by Quantum Flow leadership |
| Related documents | SAD v1.0; TRD v1.0; Database Design v1.0; Threat Model v1.0; Testing Strategy; API Specification; Documentation Governance |
| Change policy | Update this document and traceability matrix when approved architecture changes |

## Revision history

| Version | Date | Change |
|---|---|---|
| 1.0 | 18-Nov-2026 | Initial architecture for OCI image scanning, repository ingestion, unified execution, durable history/evidence, append-only audit, dashboard/report retrieval and secure sharing |

## Table of contents

1. Executive summary
2. Goals, scope and non-goals
3. Baseline repository assessment
4. Architecture principles and decisions
5. Target logical architecture
6. Deployment and trust-boundary architecture
7. Common assessment and execution lifecycle
8. Docker / OCI image discovery architecture
9. Source repository ingestion architecture
10. Unified evidence, observation and CBOM model
11. Persistent history and report snapshot architecture
12. Append-only audit architecture
13. Dashboard, report retrieval and secure sharing
14. API and event contracts
15. Data model changes and migration strategy
16. Security architecture and threat controls
17. Reliability, scalability and operations
18. Testing and verification strategy
19. Requirements and traceability
20. Delivery plan and acceptance gates
21. Risks, dependencies and open decisions
22. Implementation readiness checklist
23. Mermaid diagram catalogue
24. Independent review reconciliation and binding architecture decisions
25. Final independent validation record

---

# 1. Executive summary

Quantum Flow already has a meaningful discovery and assessment foundation: TLS collection, source archive analysis, dependency parsing, assessment orchestration, durable discovery jobs, structured observations, CBOM correlation, risk assessment, report snapshots and frontend assessment views. The next engineering increment should extend these capabilities rather than create parallel scanners or a second assessment-history subsystem.

This architecture defines an additive enterprise-grade design for six connected capabilities:

1. **Docker / OCI image scanning** — retrieve and inspect image manifests and filesystem layers without running the image; discover packages, cryptographic libraries, certificates/public metadata and relevant configurations.
2. **Source repository ingestion** — accept approved GitHub/GitLab repositories and existing local archive uploads; pin a specific commit/revision and run the existing source and dependency scanners.
3. **Unified scan execution** — represent every user-requested assessment as one durable assessment, with independently tracked collector jobs, attempts, statuses, coverage and failures.
4. **Persistent history and evidence** — make previous scans retrievable after restart, preserve provenance and freeze historical report snapshots.
5. **Append-only audit** — record security-relevant actions independently from diagnostic logs.
6. **Dashboard, reports and secure sharing** — allow authorised users to review historical assessments, download immutable reports and optionally share selected reports through revocable, expiring, least-privilege links.

The architecture uses the existing `Assessment` as the canonical cross-collector assessment record and `DiscoveryJob` as the durable work-unit foundation. It does **not** propose a competing generic scan-history table. No second `Scan` aggregate, duplicate audit-event entity or parallel job-attempt table is approved by this revision. The existing database design already specifies `scans`, `scan_jobs`, `collector_executions`, `observations` and `audit_events`; the ORM additionally implements `Assessment`, `DiscoveryJob`, `Observation` and `AssessmentObservation`. These are competing representations that must be reconciled through a binding ADR and migration plan before implementation. The preferred direction in this revision is to retain the implemented `Assessment` + `DiscoveryJob` orchestration as the canonical product workflow, and map/retire legacy or design-only `Scan`/`ScanJob`/`CollectorExecution` concepts rather than create parallel live lifecycles. Existing `audit_events` design is the audit schema baseline; implementation and migrations must be brought into conformance rather than inventing a second audit model.

The target workflow is:

**Authorise scope → Create assessment → Queue collector jobs → Execute in isolated workers → Persist observations/evidence → Correlate CBOM → Evaluate risk → Freeze report snapshot → Retrieve/share report → Audit every sensitive action.**

## 1.1 Architecture outcomes

The increment is successful when:

- A user can initiate an authorised OCI image assessment without starting the image/container.
- A user can initiate a source assessment from an approved GitHub/GitLab repository or local archive.
- The exact image digest or repository commit scanned is recorded.
- Every collector job belongs to a durable assessment and reports its own status and coverage.
- Partial success is preserved and clearly represented.
- Evidence and report snapshots are retrievable after application/worker restart.
- A report generated for a completed assessment remains historically stable.
- Audit events capture actor, tenant, action, resource, outcome and timestamp without storing secrets.
- Tenant boundaries are enforced on assessment, evidence, report and audit retrieval.
- Report sharing is explicit, time-bounded, revocable and auditable.
- Security controls prevent SSRF, archive traversal, unsafe image extraction, secret leakage and unbounded resource consumption.

## 1.2 Architecture position

This is a **modular-monolith control plane with isolated asynchronous collector workers**. It preserves the existing FastAPI, SQLAlchemy, PostgreSQL, Redis integration, worker process, React/TypeScript frontend and package boundaries. A microservice split is not required for this increment. Collector isolation and separate worker pools may be introduced without splitting the business domain into separately deployed services.

---

# 2. Goals, scope and non-goals

## 2.1 In scope

| Capability | Included design |
|---|---|
| OCI image discovery | Registry reference/digest, manifest/index, platform selection, layer retrieval, safe filesystem inspection, package and cryptographic discovery |
| Repository ingestion | GitHub/GitLab provider adapters, commit pinning, bounded checkout, safe handling of untrusted repository content |
| Existing archive input | Reuse staged ZIP/TAR upload and safe extraction, connect it to durable assessment execution |
| Collector orchestration | Extend `Assessment`, `DiscoveryJob`, worker dispatch and job status accounting |
| Evidence | Provenance, content hashes, structured observations, optional private object storage for bounded evidence artifacts |
| CBOM | Reuse existing correlator, asset models and CycloneDX export; add container/repository provenance |
| History | Unified assessment list/detail, filtering, pagination, immutable report snapshots |
| Audit | New append-only audit events, access controls, retention and integrity requirements |
| Reporting | Reuse existing Markdown/CSV/CycloneDX export; define PDF as an additional report renderer if approved |
| Sharing | New report-share capability with hashed bearer token, expiry, revocation and audit |
| Frontend | Extend existing assessment wizard, progress, list, detail and report-download areas |

## 2.2 Explicitly out of scope for this increment

- Running customer containers or executing repository build/test scripts.
- Full dynamic application security testing (DAST), exploit testing or penetration testing.
- A general-purpose CVE scanner replacement.
- Complete software composition analysis for every ecosystem and every package manager.
- Decrypting TLS/application traffic.
- Collecting private keys, passwords, tokens or secret values as evidence.
- Automatic cryptographic replacement or production migration execution.
- Unrestricted scanning of government or third-party domains without written authorisation and approved scope.
- Public anonymous access to tenant dashboards.
- A claim of complete cryptographic discovery or regulatory certification.
- Replacing the existing assessment/risk engine.

## 2.3 Terminology

| Term | Definition |
|---|---|
| Assessment | Durable user-requested evaluation spanning one or more discovery sources |
| Discovery job | A durable unit of asynchronous collector work belonging to an assessment |
| Job attempt | One concrete execution attempt of a discovery job, including worker identity and timing |
| Collector | Versioned component that obtains facts from one source type |
| Observation | Structured evidence-backed fact emitted by a collector |
| Cryptographic asset | Normalised logical inventory item correlated from one or more observations |
| CBOM | Cryptographic Bill of Materials and relationships |
| Evidence artifact | Bounded retained file/object supporting an observation or report |
| Coverage | Explicit accounting of what was inspected, skipped, unsupported, failed or unobservable |
| Report snapshot | Frozen representation of assessment results at finalisation time |
| Audit event | Append-only record of a security-relevant actor action or system event |

---

# 3. Baseline repository assessment

## 3.1 Review basis

The following findings are based on static inspection of the uploaded ZIP snapshot dated 13 November 2026. This is not a live GitHub inspection, production verification or full test-suite execution. Implementation status can differ on the current branch if later commits exist.

## 3.2 Verified existing foundations

| Area | Verified repository evidence | Architectural consequence |
|---|---|---|
| TLS scanning | `packages/scanner/tls/collector.py`; `/scans` endpoints; `Scan` and TLS observations | Reuse collector and safety controls; integrate TLS into unified assessment history |
| Source analysis | `packages/scanner/source/scanner.py`, source models and parser tests | Reuse language scanners; improve ingestion and provenance rather than replace parsers |
| Archive safety | `packages/scanner/source/archive.py`; safety tests; staged upload endpoints | Reuse safe archive extraction; ensure every upload becomes an assessment input |
| Dependency analysis | `packages/scanner/dependencies/scanner.py`; dependency tests | Reuse manifest/lockfile parsing and extend coverage only with explicit requirements |
| Assessment lifecycle | `services/api/app/db/models/assessment.py`; assessment endpoints/service | Canonical cross-collector parent record |
| Durable jobs | `DiscoveryJob`, `JobService`, worker heartbeat/lease and zombie recovery | Extend job types and worker dispatch; retain PostgreSQL as durable source of truth |
| Observations | `Observation` with canonical SHA-256, collector version and collection status | Extend with assessment linkage/provenance where needed |
| CBOM | `packages/cbom/correlator.py`, `cyclonedx.py`, asset/relationship models | Reuse correlation and export contracts |
| Risk/reporting | risk package, report exporter and assessment report snapshots | Reuse deterministic risk and immutable snapshot patterns |
| Frontend | assessment wizard/list/detail/progress/report download and source upload components | Extend existing screens rather than create a parallel application |
| Tenant context | `SecurityIdentity`, `get_current_identity`, `verify_tenant_access`; assessment endpoints | Preserve and strengthen tenant checks; verify all new routes use them |

## 3.3 Verified gaps and design risks

| Gap / risk | Evidence in snapshot | Required architectural response |
|---|---|---|
| No OCI scanner | No container/OCI scanner package or image job type found | Add isolated OCI collector and new job type |
| No Git provider ingestion | Source endpoint accepts archive upload; no GitHub/GitLab provider adapter found | Add provider adapters and pinned revision metadata |
| Direct source upload bypasses durable assessment lifecycle | `POST /source/upload` performs scan and observation ingestion directly | Deprecate/redirect this path into assessment/job orchestration; maintain compatibility during migration |
| TLS has a separate `Scan` lifecycle | `Scan` model and `/targets/{target_id}/scans` history coexist with assessments | Make assessment the unified user-facing history; link legacy TLS scan records |
| Observation lacks direct assessment FK | Current `Observation` links to `target_id` and `scan_id`; assessment associations are separate | Ensure every assessment observation is associated through `AssessmentObservation`; add direct linkage only if justified |
| Job attempts are aggregated in job fields | `DiscoveryJob` contains retry count, worker, lease and timestamps; DDD separately specifies `collector_executions` | Implement the DDD `collector_executions` attempt ledger linked to `DiscoveryJob`; avoid a duplicate attempt table |
| Audit model design exists; ORM implementation gap observed | DDD section 12.2 specifies `audit_events`; no corresponding ORM model was found in the inspected model files | Implement the existing DDD schema and API contract; do not create a second audit entity |
| Report sharing not found | Existing report retrieval/export exists; no share-link model/endpoint found | Add explicit report-share capability only after authorisation model review |
| Current identity implementation needs production validation | `core/security.py` includes development identity fallback and simplified token branches; comments describe production JWT validation | Treat production identity/JWT/IdP integration and RBAC verification as a release blocker, not as solved by this document |
| First-class tenant columns are not consistently present on all domain records | Assessment tenant is read from `target_snapshot`; jobs inherit through assessment; observations may be linked indirectly | Review composite tenant-safe FKs and PostgreSQL RLS before enterprise multi-tenant production |
| Source upload endpoint security inconsistency | Direct `/source/upload` signature does not include `get_current_identity`, unlike staged assessment upload flow | Require authenticated, tenant-scoped assessment flow for all source ingestion |
| Current source scan input is local archive, not repository identity | Existing response records archive name and counts; source endpoint does not persist a source-control commit identity | Add immutable repository/input snapshot and provenance |
| Report snapshots already have hash verification | `Assessment.report_snapshot` and `report_snapshot_hash`; report API verifies hash | Preserve; extend snapshot schema and tests rather than replace |

## 3.4 Baseline conclusion

The codebase is not starting from zero. The highest-value work is architectural integration and capability extension. The implementation must not introduce:
- a second `Assessment` concept;
- a second generic scan-history table that competes with `Assessment`;
- a second CBOM model;
- a second job queue source of truth;
- an unbounded container extraction service;
- unauthenticated repository or report endpoints.

---

# 4. Architecture principles and decisions

## 4.1 Binding design principles proposed for approval

1. **Assessment is the canonical history aggregate.** Every user-visible scan run is represented by an `Assessment`.
2. **DiscoveryJob is the durable work unit.** Each collector invocation is a job linked to its parent assessment.
3. **Attempt history is separate from job state.** Retries must be inspectable without overwriting previous attempt evidence.
4. **Collectors are pure bounded workers.** They accept validated immutable input and emit typed outcomes; they do not own API authentication or UI state.
5. **No untrusted code execution.** Images are unpacked and inspected as data; repositories are checked out/read as data. No Docker run, build, package install, post-checkout hook or CI script.
6. **Pin immutable inputs.** OCI digest and Git commit SHA are mandatory provenance fields for reproducible scans.
7. **Evidence precedes risk.** Risk findings must reference observations and rule-set versions.
8. **Partial success is a first-class outcome.** One collector failure must not discard other completed collectors.
9. **Tenant ownership is explicit.** Tenant scope is derived from authenticated identity and persisted as first-class relational ownership where appropriate.
10. **Audit is distinct from application logs.** Diagnostic logs are operational; audit events are durable governance records.
11. **Reports are immutable snapshots.** A historical report must not silently change when new scans or rule versions appear.
12. **External sharing is opt-in.** No public share link by default; links are scoped, expiring, revocable and auditable.

## 4.2 Architecture decision register

| ID | Proposed decision | Rationale | Status |
|---|---|---|---|
| ADR-SX-001 | Reuse `Assessment` as canonical parent for all scan sources | Existing durable lifecycle and snapshots | Proposed |
| ADR-SX-002 | Extend `DiscoveryJob` with OCI image job type | Existing leases, retries and worker lifecycle | Proposed |
| ADR-SX-003 | Capture a versioned immutable assessment-input snapshot using existing target/scope structures where possible | Avoid parallel input tables; add a dedicated table only after schema mapping proves it necessary | Proposed |
| ADR-SX-004 | Implement the DDD `collector_executions` attempt ledger mapped to `DiscoveryJob` | One immutable record per actual execution attempt; no competing attempt table name | Proposed |
| ADR-SX-005 | Implement the existing DDD `audit_events` schema and append-only permissions | Reuse the existing design contract; do not create a duplicate audit entity | Proposed |
| ADR-SX-006 | Do not execute images or repository code | Limits worker compromise and supply-chain risk | Proposed |
| ADR-SX-007 | Retrieve OCI artifacts through registry protocol/tool adapter; do not mount Docker socket | Avoid privileged daemon access | Proposed |
| ADR-SX-008 | Pin image digest and repository commit SHA | Reproducibility and evidence provenance | Proposed |
| ADR-SX-009 | Keep reports private; use expiring/revocable share tokens if external sharing approved | Prevent accidental data disclosure | Proposed |
| ADR-SX-010 | First-class tenant ownership plus RLS/composite constraints as defence in depth | Cross-tenant protection | Proposed |
| ADR-SX-011 | Keep modular monolith and isolated worker pools | Operational simplicity with collector isolation | Proposed |

## 4.3 Key design decision: Assessment vs DiscoveryJob vs Attempt

- `Assessment` describes *what the user asked Quantum Flow to assess* and owns the final report.
- `DiscoveryJob` describes *one collector work unit* within that assessment.
- `CollectorExecution` (the DDD attempt-ledger concept) describes *each actual execution attempt* of that work unit.

Do not use one job row as the complete history of every retry. Keep current job state on `DiscoveryJob`; store attempt-level start/end, worker, outcome, error category, resource metrics and artifact references in immutable `collector_executions` records.

---

# 5. Target logical architecture

## 5.1 Component responsibilities

| Component | Responsibility | Must not do |
|---|---|---|
| React web application | Submit assessment, show progress/history, inspect findings, request reports | Connect directly to target systems or DB |
| FastAPI control plane | Authenticate, authorise, validate input, create assessment/jobs, expose history/report/audit APIs | Perform long-running image unpacking or repository checkout inline |
| Scope/authorisation service | Validate permitted target, repository, registry and action scope | Infer permission from user-supplied URL alone |
| Assessment service | Create assessment, inputs, job fan-out, finalisation | Execute collector logic directly |
| Job service | Claim jobs, lease/heartbeat, retry, cancel, recover expired leases | Treat Redis as authoritative state |
| Worker supervisor | Poll/claim durable jobs, dispatch collector adapters, update attempts | Run customer image or repository code |
| Collector adapters | Implement TLS, source, dependency, OCI, config discovery | Bypass common output/provenance schema |
| Normalisation service | Validate and canonicalise collector output | Turn uncertain patterns into confirmed runtime use |
| CBOM correlator | Correlate observations into assets and relationships | Delete original observations |
| Risk engine | Evaluate evidence with versioned deterministic rules | Claim a CVE scan or certainty not supported by evidence |
| Report service | Freeze/verify/export assessment snapshots | Recompute old reports silently |
| Audit service | Append governance events | Store passwords, tokens, private keys or full secrets |
| Evidence storage adapter | Store bounded encrypted artifacts and metadata | Expose public object URLs |
| PostgreSQL | Authoritative state, assessment, jobs, evidence metadata, audit and shares | Store unbounded image layers or full repository mirrors |
| Private object storage | Optional retained evidence/report artifacts | Become the only record of assessment state |
| Redis | Broker/cache/coordination where used | Become source of truth |

## 5.2 Target component diagram

```mermaid
flowchart TB
  subgraph Experience["Experience Plane"]
    UI["React / TypeScript UI"]
  end

  subgraph Control["Control Plane — FastAPI"]
    API["Versioned API"]
    AUTH["Identity, RBAC and Tenant Context"]
    SCOPE["Authorisation and Scope Policy"]
    AS["Assessment Service"]
    JS["Job Service"]
    HIST["History / Report API"]
    AUDAPI["Audit API"]
  end

  subgraph Execution["Execution Plane — Isolated Workers"]
    SUP["Worker Supervisor"]
    TLS["TLS Collector"]
    SRC["Source / Dependency Collector"]
    OCI["OCI Image Collector"]
    CFG["Configuration Collector"]
    SAFE["Sandbox / Resource Guard"]
  end

  subgraph Intelligence["Evidence and Intelligence"]
    NORMAL["Observation Validation / Normalisation"]
    CORR["CBOM Correlator"]
    RISK["Deterministic Risk Engine"]
    SNAP["Report Snapshot Builder"]
  end

  subgraph Data["Persistence Plane"]
    PG[("PostgreSQL")]
    OBJ[("Private Object Storage")]
    REDIS[("Redis / Broker")]
  end

  UI --> API
  API --> AUTH
  API --> SCOPE
  API --> AS
  AS --> JS
  JS --> PG
  JS --> REDIS
  REDIS --> SUP
  SUP --> SAFE
  SAFE --> TLS
  SAFE --> SRC
  SAFE --> OCI
  SAFE --> CFG
  TLS --> NORMAL
  SRC --> NORMAL
  OCI --> NORMAL
  CFG --> NORMAL
  NORMAL --> PG
  NORMAL --> OBJ
  NORMAL --> CORR
  CORR --> PG
  CORR --> RISK
  RISK --> PG
  RISK --> SNAP
  SNAP --> PG
  SNAP --> OBJ
  HIST --> PG
  HIST --> OBJ
  AUDAPI --> PG
  API --> AUDAPI
  SUP --> PG
```

## 5.3 Control plane and execution plane separation

The API is the control plane. It validates identity, tenant, authorisation and input; creates durable records; and returns an assessment ID. The execution plane performs slow or untrusted-input processing in workers with constrained network, filesystem, CPU, memory and time.

A worker must receive a minimal job payload: assessment ID, job ID, typed input reference, policy reference and correlation ID. It should load authoritative job/input metadata from PostgreSQL rather than trust arbitrary queue payload fields.

---

# 6. Deployment and trust-boundary architecture

## 6.1 Logical deployment topology

The initial deployment can remain a modular monolith plus worker deployment:

- Web frontend behind HTTPS ingress.
- API instances behind HTTPS ingress.
- PostgreSQL in a private subnet/network.
- Redis/broker private to API/worker services.
- Worker pool(s) with restricted egress and isolated workspaces.
- Private object storage for retained evidence/reports, if adopted.
- Centralised metrics, logs and traces.
- Secrets manager/KMS for credentials and encryption keys.

OCI image workers should be separately scheduled or at minimum use a distinct worker queue and stricter resource profile from lightweight TLS jobs. Source-repository workers should have no production network access beyond the explicitly approved Git provider and required artifact endpoints.

## 6.2 Deployment diagram

```mermaid
flowchart TB
  Client["Browser / Enterprise User"] -->|HTTPS| Ingress["WAF / HTTPS Ingress"]
  Ingress --> Web["Web Frontend"]
  Ingress --> API["FastAPI API Pool"]

  API --> PG[("Private PostgreSQL")]
  API --> Redis[("Private Redis / Broker")]
  API --> Obj[("Private Object Storage")]
  API --> Secrets["Secrets Manager / KMS"]

  Redis --> WTLS["TLS Worker Pool"]
  Redis --> WSRC["Source Repository Worker Pool"]
  Redis --> WOCI["OCI Image Worker Pool"]

  WTLS -->|Approved target only| Targets["Approved External Targets"]
  WSRC -->|Provider API / Git HTTPS allowlist| Git["GitHub / GitLab"]
  WOCI -->|Registry HTTPS allowlist| Registry["OCI Registries"]

  WTLS --> PG
  WSRC --> PG
  WOCI --> PG
  WTLS --> Obj
  WSRC --> Obj
  WOCI --> Obj

  API --> Obs["Metrics / Logs / Traces"]
  WTLS --> Obs
  WSRC --> Obs
  WOCI --> Obs
```

## 6.3 Trust boundaries

| Boundary | Untrusted input | Required controls |
|---|---|---|
| Browser → API | User input, URLs, uploads, filters | Authentication, RBAC, schema validation, CSRF/CORS policy, rate limits |
| API → job queue | Job identifiers and parameters | Server-generated job payload, durable DB record, signed/validated job references |
| Worker → external network | DNS, registry, Git provider, scan targets | Egress allowlist, DNS/IP validation, timeouts, redirect restrictions, no arbitrary internal access |
| Worker → archive/image filesystem | Malicious archives and layer paths | Isolated workspace, path normalisation, symlink policy, quotas, no execution |
| Worker → database | Collector output | Least-privilege DB role, tenant-bound assessment, validated schema |
| API → object storage | Evidence/report objects | Private bucket, scoped service identity, encryption, content hash, short-lived signed URL only after authorisation |
| Report share → external viewer | Bearer share token | High-entropy token, hash at rest, expiry, revocation, read-only scope, access audit |
| Application → logs | Exceptions and request metadata | Redaction, no secrets, structured event fields, access controls |

---

# 7. Common assessment and execution lifecycle

## 7.1 Assessment creation contract

An assessment request must include:
- assessment title/label;
- tenant context from authenticated identity (never trusted from request body);
- one or more typed inputs;
- requested collector set;
- authorisation/scope reference;
- policy version;
- requested report profile;
- idempotency key for safe retries.

The API validates the user permission and target/source authorisation, creates the `Assessment`, persists a versioned immutable assessment-input snapshot using the approved target/scope model, creates one or more `DiscoveryJob` records, and returns `202 Accepted` with assessment and job identifiers.

## 7.2 Common lifecycle

```mermaid
stateDiagram-v2
  [*] --> PENDING
  PENDING --> VALIDATING_SCOPE
  VALIDATING_SCOPE --> REJECTED: scope denied / invalid
  VALIDATING_SCOPE --> QUEUED: scope approved
  QUEUED --> RUNNING
  RUNNING --> INGESTING: collector output received
  INGESTING --> CORRELATING: observations persisted
  CORRELATING --> EVALUATING: CBOM updated
  EVALUATING --> FINALIZING
  FINALIZING --> COMPLETED: all required collectors succeeded
  FINALIZING --> PARTIALLY_COMPLETED: some collectors succeeded
  RUNNING --> PARTIALLY_COMPLETED: unrecoverable collector subset failure
  RUNNING --> FAILED: no usable result / fatal failure
  PENDING --> CANCELLED
  QUEUED --> CANCELLED
  RUNNING --> CANCELLED: cooperative cancellation
  REJECTED --> [*]
  COMPLETED --> [*]
  PARTIALLY_COMPLETED --> [*]
  FAILED --> [*]
  CANCELLED --> [*]
```

`REJECTED` is a request/precondition outcome. If the existing `AssessmentStatus` enum is not extended with `rejected`, the API should return a validation/authorisation error before creating an assessment or record a terminal failed validation with a distinct error code. Do not silently add an unmodelled state.

## 7.3 Job lifecycle and attempts

```mermaid
stateDiagram-v2
  [*] --> QUEUED
  QUEUED --> CLAIMED
  CLAIMED --> RUNNING
  RUNNING --> COMPLETED
  RUNNING --> RETRY_WAIT: retryable failure
  RETRY_WAIT --> QUEUED: attempts remain
  RETRY_WAIT --> FAILED: retry budget exhausted
  RUNNING --> FAILED: non-retryable failure
  QUEUED --> CANCELLED
  CLAIMED --> CANCELLED
  RUNNING --> CANCELLED: cooperative stop
  RUNNING --> LEASE_EXPIRED: worker lost
  LEASE_EXPIRED --> RETRY_WAIT: retry budget remains
  LEASE_EXPIRED --> FAILED: retry budget exhausted
```

Each claim creates a new attempt record. A lease expiry closes the attempt as `worker_lost` and lets the job service decide whether to retry. Collector side effects must be idempotent or keyed by `(job_id, attempt_number, observation_fingerprint)` to avoid duplicate assets/evidence on retry.

## 7.4 Partial success and coverage

Assessment completion must aggregate collector outcomes, not merely job count. Each collector returns:
- `status`: completed / partial / failed / skipped;
- `coverage`: examined, supported, skipped, unsupported, failed counts;
- `findings_count`;
- `warnings`;
- `error_code` and sanitised `error_summary`;
- `collector_name` and `collector_version`;
- input identity and immutable digest/commit;
- started/completed timestamps;
- attempt references.

A collector can complete with zero findings. “No findings” must not be conflated with “not scanned”, “unsupported”, “collector failed” or “no evidence available”.

## 7.5 Sequence: create and complete assessment

```mermaid
sequenceDiagram
  autonumber
  actor Analyst
  participant UI as Web UI
  participant API as FastAPI
  participant Auth as Identity/Scope
  participant DB as PostgreSQL
  participant Queue as Broker
  participant Worker as Worker
  participant Collector as Collector
  participant CBOM as CBOM/Risk
  participant Report as Snapshot Service

  Analyst->>UI: Submit assessment
  UI->>API: POST /assessments
  API->>Auth: Authenticate, authorise, validate scope
  Auth-->>API: Tenant + permissions + approved scope
  API->>DB: Insert Assessment + immutable input snapshot + DiscoveryJobs
  DB-->>API: IDs persisted
  API-->>UI: 202 Accepted + assessment_id
  API->>Queue: Publish job IDs (after DB commit/outbox)
  Queue->>Worker: Deliver job reference
  Worker->>DB: Claim DiscoveryJob and insert CollectorExecution attempt
  Worker->>Collector: Execute bounded collector
  Collector-->>Worker: Typed result + coverage + evidence
  Worker->>DB: Persist observations, CollectorExecution outcome and job summary
  Worker->>CBOM: Correlate observations
  CBOM->>DB: Persist assets/relationships/risk inputs
  Worker->>DB: Update job and assessment aggregate
  DB-->>Report: All required jobs terminal
  Report->>DB: Freeze report snapshot + hash
  UI->>API: GET /assessments/{id}
  API-->>UI: Status, coverage, summary and report availability
```

## 7.6 Transactional outbox recommendation

Publishing a job to Redis after committing PostgreSQL can fail between the database commit and broker publish. To avoid a durable queued job that is never dispatched, use a transactional outbox:
1. Insert assessment, jobs and outbox events in one DB transaction.
2. A publisher reads pending outbox rows and publishes to the broker.
3. Mark outbox event delivered after broker acknowledgement.
4. Worker still claims the authoritative job row from PostgreSQL.
5. Re-publishing is safe because job claim and state transition are idempotent.

If the existing architecture already uses a reliable dispatch mechanism, document and test its guarantees before adding an outbox table. Do not introduce a second broker pattern without need.

---

# 8. Docker / OCI image discovery architecture

## 8.1 Objective

Inspect an authorised container image as a static filesystem artifact and discover cryptographic packages, libraries, certificates/public metadata and configuration. The scanner must **not run the image**.

## 8.2 Supported inputs

Proposed input forms:
- Registry reference: `registry.example/team/service:tag`.
- Immutable digest: `registry.example/team/service@sha256:<digest>`.
- Optional uploaded OCI/Docker archive, if approved.
- Optional multi-platform manifest selection.

A mutable tag is a locator, not a reproducible identity. The scanner must resolve it to an immutable manifest digest and store both the original reference and resolved digest.

## 8.3 OCI scan stages

1. **Validate request:** parse registry/repository/tag/digest; enforce allowlisted registries and authorisation.
2. **Authenticate:** obtain short-lived read-only registry credentials from a secret manager or provider integration; never accept credentials in query strings.
3. **Resolve manifest:** retrieve OCI image index/manifest; record media type, digest, size and platform.
4. **Select platform:** select requested or policy-defined OS/architecture; record the selected platform and index digest.
5. **Fetch layers:** retrieve layer blobs by digest; verify each blob against its declared digest and size.
6. **Safe unpack:** apply layers in order in a disposable isolated workspace; correctly implement OCI/Docker whiteout semantics; reject path escapes and unsafe link targets.
7. **Package discovery:** identify OS package databases and supported package ecosystems.
8. **Crypto discovery:** inspect known cryptographic libraries, package metadata, certificate/public-key metadata and relevant configuration paths.
9. **Evidence normalisation:** produce observations with image digest, layer digest, path, package identity, detection method and confidence.
10. **Cleanup:** delete workspace and temporary blobs according to policy; retain only approved evidence metadata/artifacts.
11. **CBOM/risk:** correlate findings and run the existing risk engine with explicit coverage limitations.

## 8.4 OCI architecture diagram

```mermaid
flowchart TB
  Request["Image reference / digest"] --> Validate["Reference + registry policy validation"]
  Validate --> Auth["Read-only registry authentication"]
  Auth --> Resolve["Resolve OCI index / manifest"]
  Resolve --> Platform["Select OS / architecture"]
  Platform --> Fetch["Fetch layer blobs by digest"]
  Fetch --> Verify["Verify digest, size and media type"]
  Verify --> Unpack["Isolated layer application / whiteout handling"]
  Unpack --> FS["Read-only root filesystem view"]
  FS --> OS["OS package inventory"]
  FS --> Lang["Language package manifests / lockfiles"]
  FS --> Crypto["Crypto libraries, cert metadata, configs"]
  OS --> Normalize["Normalise evidence"]
  Lang --> Normalize
  Crypto --> Normalize
  Normalize --> Obs["Observations + provenance"]
  Obs --> CBOM["CBOM correlation / risk"]
  Unpack --> Cleanup["Workspace cleanup"]
  Cleanup --> Done["Cleanup result recorded"]
```

## 8.5 Security constraints

- Do not mount `/var/run/docker.sock` into scanner workers.
- Do not use `docker run`, `podman run`, `build`, package install, shell startup, entrypoint or image-defined command.
- Prefer OCI registry APIs or a reviewed unprivileged image-copy/unpack library/tool.
- Verify manifest and blob digests before parsing.
- Enforce maximum compressed bytes, uncompressed bytes, layer count, per-layer size, total extracted entries, path depth, file size, inode count, CPU time and wall-clock time.
- Use a dedicated non-root worker identity and isolated filesystem/mount namespace or stronger sandbox.
- Disable network access after layer retrieval unless explicitly required.
- Do not follow symlinks outside the image root.
- Treat whiteouts and opaque directories according to OCI/Docker layer semantics.
- Reject device nodes, sockets, FIFOs and unexpected special files unless safely represented without creating them.
- Do not persist full layer contents by default.
- Do not extract private keys; if key-like files are encountered, record only a redacted metadata finding where policy permits.
- Enforce registry host allowlists and redirect restrictions; prevent credential forwarding to another host.
- Store registry credential references, not secret values, in job input.

## 8.6 Discovery coverage

| Discovery area | Initial coverage | Limitation to state |
|---|---|---|
| OS packages | Supported package databases (e.g. dpkg/apk/rpm metadata) after implementation | Package metadata can be absent or stale |
| Python packages | Requirements/lock metadata and installed distribution metadata where present | Runtime import/use is not proven |
| Node packages | package manifests/lockfiles and installed package metadata | Bundled/minified artifacts may be incomplete |
| Java packages | Maven/Gradle metadata and JAR metadata where supported | Shaded/relocated classes need separate rules |
| Crypto libraries | Curated, versioned library catalogue | Library presence does not prove execution |
| Certificates | Public certificate metadata only; never private key material | Embedded/obfuscated stores may be missed |
| Configuration | Known TLS/crypto configuration paths and patterns | Custom paths and runtime overrides may be missed |
| Native binaries | Optional future binary signature/string/format analysis | Static binary presence does not prove code path use |

## 8.7 OCI observation minimum fields

- `source_type = container_image`
- assessment/job/attempt identifiers
- registry host and repository (credential-free)
- requested tag/reference
- resolved manifest digest
- selected platform
- layer digest and ordinal
- normalized filesystem path
- package ecosystem/name/version where applicable
- crypto catalogue/rule identifier
- observed algorithm/library/configuration
- detection method (`package_metadata`, `manifest`, `file_metadata`, `content_pattern`, etc.)
- confidence and classification (`observed`, `inferred`)
- collector version and catalogue version
- observation timestamp
- evidence SHA-256
- coverage/skip reason

## 8.8 Docker scanner acceptance criteria

- Image is never executed.
- Digest-pinned scan is reproducible.
- All fetched blobs are digest-verified.
- Malformed manifest and malicious layer fixtures are rejected safely.
- Layer whiteout semantics pass fixtures.
- Extraction quotas stop resource exhaustion.
- No path can write outside the isolated workspace.
- No secrets are emitted into logs or observations.
- Findings include image digest, platform, layer/path and rule provenance.
- Worker crash leaves recoverable job/attempt state.
- Scanner output passes common observation schema and CBOM integration tests.

---

# 9. Source repository ingestion architecture

## 9.1 Objective

Allow an authorised user to scan a source repository by provider URL or local archive, while preserving exact source revision, provenance, access control and safe handling.

## 9.2 Input modes

| Mode | Proposed support | Notes |
|---|---|---|
| Existing local ZIP/TAR | Reuse | Route through Assessment and DiscoveryJob rather than direct synchronous ingestion |
| GitHub public repository | Initial provider adapter candidate | Pin commit SHA |
| GitHub private repository | Later/approval-dependent | GitHub App installation token preferred over personal token |
| GitLab public repository | Initial provider adapter candidate | Pin commit SHA |
| GitLab private repository | Later/approval-dependent | Scoped OAuth/project token or approved integration |
| Local directory | Browser cannot upload a directory uniformly | Use archive upload or a trusted CLI/agent; do not assume arbitrary server filesystem path |

## 9.3 Repository ingestion workflow

1. Accept provider URL and optional branch/tag/commit.
2. Parse and canonicalise URL.
3. Permit only approved provider hosts; reject userinfo, unexpected ports, local IPs, private addresses, redirects to unapproved hosts and URL tricks.
4. Resolve repository identity through provider adapter.
5. Authorise access to the repository and confirm scan permission.
6. Resolve branch/tag to immutable commit SHA.
7. Create assessment input snapshot with provider, namespace, repository, requested ref, resolved commit SHA and access mode.
8. Retrieve source using short-lived, least-privilege read-only token.
9. Use bounded shallow fetch/archive retrieval; disable hooks and execution.
10. Disable submodules and Git LFS by default; support only through explicit policy and separate validation.
11. Apply file count, byte, path-depth and file-size limits.
12. Run existing SourceScanner and DependencyScanner.
13. Persist observations with path/line and commit provenance.
14. Remove checkout/workspace and revoke/expire credentials.
15. Correlate CBOM, evaluate risk and freeze report.

## 9.4 Repository sequence diagram

```mermaid
sequenceDiagram
  autonumber
  actor User
  participant API as FastAPI
  participant Provider as Git Provider Adapter
  participant Secret as Secret Manager
  participant DB as PostgreSQL
  participant Worker as Source Worker
  participant Scanner as Source + Dependency Scanners
  participant CBOM as CBOM Correlator

  User->>API: Submit repository URL + ref + authorisation
  API->>API: Validate URL, provider host and tenant permission
  API->>Provider: Resolve repository and requested ref
  Provider-->>API: Repository ID + immutable commit SHA
  API->>DB: Create Assessment + immutable versioned input snapshot + job
  API-->>User: 202 Accepted + assessment ID
  Worker->>DB: Claim source job / create attempt
  Worker->>Secret: Obtain short-lived read-only credential
  Worker->>Provider: Fetch pinned commit (no hooks/submodules)
  Provider-->>Worker: Bounded source archive/tree
  Worker->>Worker: Safe extraction and quota checks
  Worker->>Scanner: Analyse source and manifests
  Scanner-->>Worker: Findings + coverage + provenance
  Worker->>DB: Persist observations, CollectorExecution outcome and job summary
  Worker->>CBOM: Correlate evidence
  CBOM-->>DB: Persist assets and relationships
  Worker->>Secret: Discard credential reference/session
  Worker->>Worker: Cleanup workspace
```

## 9.5 Repository security rules

- Only `https` provider URLs are allowed for remote ingestion; do not allow arbitrary Git protocols.
- Provider hosts are allowlisted; user-controlled hostnames are not sufficient.
- Prevent SSRF by resolving and validating every connection destination and redirect.
- Never pass arbitrary repository URL directly to a shell command.
- Use argument arrays, fixed executable paths and constrained environment if Git CLI is selected.
- Disable Git hooks and credential helpers.
- Do not execute build scripts, tests, package managers, setup.py, npm lifecycle scripts or project code.
- Disable submodules by default; submodule URLs expand the trust boundary.
- Disable Git LFS by default unless explicitly approved and bounded.
- Use short-lived, read-only provider credentials; encrypt at rest and never store token in `input_params`.
- Pin and record exact commit SHA.
- Treat all file names, symlinks, manifests and file contents as untrusted.
- Apply the same archive path and decompression protections as local uploads.
- Exclude secret values from observations; report only redacted secret-presence metadata if approved.
- Record unsupported files and scan coverage rather than silently ignoring them.

## 9.6 Reuse existing scanner capabilities

The repository already contains Python AST analysis and pattern-based JavaScript/TypeScript/Java detection plus dependency manifest parsing. The ingestion feature should adapt the repository tree into the existing scanner input contract. It should not fork a separate source scanner.

The output must distinguish:
- source-code cryptographic call/pattern;
- dependency declaration;
- resolved lockfile package;
- package installed in a container image;
- externally observed TLS configuration.

These are not equivalent evidence classes and must not be collapsed into one “algorithm used at runtime” claim.

---

# 10. Unified evidence, observation and CBOM model

## 10.1 Evidence envelope

Every collector finding must be represented through a versioned evidence envelope:

| Field | Required | Purpose |
|---|---|---|
| `observation_id` | Yes | Stable record identifier |
| `assessment_id` | Yes | Parent assessment |
| `discovery_job_id` | Yes | Collector work unit |
| `attempt_id` | Yes | Exact execution attempt |
| `tenant_id` | Yes | Ownership boundary |
| `source_type` | Yes | tls / source / dependency / container / config |
| `source_identity` | Yes | Target, repository commit or image digest |
| `observation_type` | Yes | Typed finding category |
| `observed_value` | Yes | Structured, validated fact |
| `evidence_sha256` | Yes | Canonical content integrity |
| `evidence_reference` | Conditional | Private artifact or source locator |
| `detection_method` | Yes | Direct protocol, AST, pattern, package metadata, etc. |
| `classification` | Yes | Observed / inferred / imported |
| `confidence` | Yes | Calibrated confidence, not a risk score |
| `collector_version` | Yes | Reproducibility |
| `catalogue_version` | Conditional | Rule/library catalogue version |
| `observed_at` | Yes | UTC timestamp |
| `coverage_status` | Yes | observed / partial / skipped / unsupported / failed |

## 10.2 Observation vs asset

An observation is an immutable fact captured at a time from a particular source. A cryptographic asset is a logical inventory entity that can be supported by many observations over time.

Example:
- Observation A: TLS endpoint negotiated a cipher suite at `service.example:443` on a specific date.
- Observation B: Source file imports a crypto library at repository commit SHA.
- Observation C: Container image digest includes a package version.
- Asset: the logical cryptographic library or endpoint asset correlated from those observations.

Do not overwrite Observation A with Observation B. Correlation adds relationships and asset associations.

## 10.3 Correlation constraints

- Keep source identity and source-specific evidence on every observation.
- Do not merge assets solely because names match.
- Include ecosystem, package coordinates, version, algorithm and context in matching keys as applicable.
- Preserve conflicting observations.
- Record correlation rule version and confidence.
- Allow a human analyst to split/merge assets through an audited workflow if such UI is later introduced.
- Never treat package presence as proof of runtime invocation.
- Never treat source-code pattern as proof of reachable execution path.
- Never treat a public TLS handshake as full internal enterprise inventory.

## 10.4 CBOM provenance

Each CBOM component should be traceable to:
- one or more observations;
- assessment(s) and target/source identity;
- collector and rule versions;
- detection method;
- confidence/classification;
- first seen and last seen timestamps;
- relationships and correlation method.

The existing CycloneDX exporter should be extended only after schema compatibility and mapping tests are defined.

---

# 11. Persistent history and report snapshot architecture

## 11.1 Canonical history

`Assessment` is the user-facing history record. The assessment list is the canonical list of all completed, partial, failed and cancelled discovery runs. `DiscoveryJob` and attempt records provide execution-level drill-down.

History must support:
- tenant-scoped pagination;
- filters by source type, target, repository, image, status, risk category and date range;
- sort by created/completed time;
- stable assessment ID;
- exact input identity and digest/commit;
- requested and completed collector set;
- progress and final status;
- findings/asset counts;
- coverage gaps;
- report snapshot state and hash;
- job and attempt history.

## 11.2 Report snapshot immutability

The current `Assessment` already contains `report_snapshot` and `report_snapshot_hash`, and the report endpoint verifies the hash. Preserve that model.

At finalisation:
1. Read completed collector outcomes and evidence references.
2. Calculate CBOM and risk summaries using explicit versions.
3. Freeze the report payload with assessment/input/coverage/asset/risk/recommendation data.
4. Canonicalise JSON deterministically.
5. Calculate SHA-256 hash.
6. Persist snapshot and hash atomically.
7. Mark report as available only after successful commit.

If later evidence is added or risk rules change, create a new assessment or a separately versioned reassessment. Do not mutate the historical snapshot.

## 11.3 History retrieval flow

```mermaid
sequenceDiagram
  actor Analyst
  participant UI as Dashboard
  participant API as History API
  participant Auth as Tenant/RBAC
  participant DB as PostgreSQL
  participant Report as Report Verifier
  participant Store as Private Object Storage

  Analyst->>UI: Open scan history
  UI->>API: GET /assessments?filters&page
  API->>Auth: Verify identity, tenant and permission
  API->>DB: Query tenant-scoped assessment summaries
  DB-->>API: Paginated assessment records
  API-->>UI: History list + status + summary
  Analyst->>UI: Open previous assessment
  UI->>API: GET /assessments/{id}
  API->>Auth: Verify object-level tenant access
  API->>DB: Load snapshot metadata, jobs, coverage
  DB-->>API: Assessment details
  API-->>UI: Historical result (no rescan)
  Analyst->>UI: Download report
  UI->>API: GET /assessments/{id}/report
  API->>Auth: Authorise report access
  API->>Report: Verify canonical snapshot hash
  Report->>DB: Load frozen snapshot
  Report->>Store: Retrieve optional retained artifact
  API-->>UI: Report stream / authorised download
```

---

# 12. Append-only audit architecture

## 12.1 Purpose

Audit events establish who did what, to which resource, when, with what outcome and under which tenant context. They are not the same as debug logs, worker logs, metrics or traces.

## 12.2 Events to record

| Domain | Events |
|---|---|
| Authentication | login success/failure, token/key lifecycle, session revoke (where integrated) |
| Authorisation | denied action, role/permission change, tenant membership change |
| Scope | authorisation created/updated/revoked, scan scope approved/denied |
| Assessment | created, queued, started, cancelled, retried, completed, partially completed, failed |
| Collector | collector started/completed/failed, retry, worker lease recovery |
| Repository integration | provider connected/disconnected, repository access granted/revoked |
| Image scanning | registry scan requested, digest resolved, scan completed/failed |
| Reports | generated, viewed, downloaded, shared, share revoked, share expired |
| Administration | policy/config changes, retention changes, audit export |
| Security | suspicious access, cross-tenant denial, invalid share token, rate limit action |

Not every high-volume internal log line should become an audit event. Audit events should be semantic and security-relevant.

## 12.3 Audit event schema proposal

| Field | Type | Requirement |
|---|---|---|
| `id` | UUID | Primary key |
| `tenant_id` | UUID/string aligned with identity model | Required for tenant events |
| `actor_id` | string/UUID | User, service account or system |
| `actor_type` | enum/string | user / service / system |
| `action` | controlled string | e.g. `assessment.created` |
| `resource_type` | string | assessment / job / report / share / integration |
| `resource_id` | string/UUID | Resource reference |
| `outcome` | enum/string | success / denied / failure |
| `occurred_at` | timestamptz | Server-generated UTC |
| `request_id` | string | Correlation with API request |
| `assessment_id` | UUID nullable | Related assessment |
| `source_ip` | inet/string nullable | Only if privacy policy permits |
| `user_agent_hash` | string nullable | Prefer minimised/hashed value |
| `metadata` | JSONB | Allowlisted non-secret context |
| `previous_hash` | string nullable | Optional hash-chain predecessor |
| `event_hash` | string | Canonical event digest |

## 12.4 Append-only controls

- Application role receives `INSERT` and `SELECT` only on audit table; no `UPDATE` or `DELETE`.
- Use database triggers/permissions as defence in depth.
- Hash canonical event payload; optionally chain events per tenant or partition.
- Protect hash-chain checkpoints outside the same mutable database if tamper evidence is a requirement.
- Restrict audit read/export to authorised roles.
- Audit access to the audit log itself.
- Define retention and legal hold policies.
- Do not claim cryptographic immutability solely because an ORM model has no update method.
- Do not put credentials, authorization headers, private keys, secret values, raw source snippets or full request bodies into audit metadata.
- Use an outbox or transactional write strategy so critical audit events are not lost when a business transaction commits.

## 12.5 Audit flow

```mermaid
flowchart LR
  Action["Authenticated user/system action"] --> Authz["Verified identity + tenant authorisation"]
  Authz --> Business["Business operation"]
  Business --> Event["Build allowlisted event using DDD audit_events schema"]
  Event --> TX["Same transaction or transactional outbox"]
  TX --> AuditDB[("Single append-only audit_events table")]
  AuditDB --> Grants["Runtime role: INSERT + scoped SELECT"]
  AuditDB --> Monitor["Integrity monitoring / optional WORM checkpoint"]
  Grants --> AuditAPI["Tenant-scoped audit API"]
  AuditAPI --> Viewer["Authorised auditor"]
```

---

# 13. Dashboard, report retrieval and secure sharing

## 13.1 Dashboard views

### A. Assessment history list

Columns:
- assessment ID / title;
- source types;
- target/repository/image label;
- immutable commit SHA or image digest (shortened display, full value in detail);
- created by;
- created time;
- status;
- collector coverage;
- cryptographic asset count;
- critical/high/medium/low findings;
- report availability.

Filters:
- date range;
- assessment status;
- collector/source type;
- repository/image/target;
- risk category;
- creator;
- partial coverage or failed collectors.

### B. Assessment detail

Tabs/sections:
1. Overview and scope.
2. Input provenance.
3. Collector jobs and attempts.
4. Coverage and limitations.
5. Cryptographic assets / CBOM.
6. Findings and evidence.
7. Risk and recommendations.
8. Report snapshots/exports.
9. Audit activity relevant to the assessment.

### C. Audit viewer

- time range;
- actor;
- action;
- resource type/ID;
- outcome;
- request/correlation ID;
- export with explicit permission.

## 13.2 Report formats

Reuse current Markdown, CSV and CycloneDX outputs. Add PDF as a separately versioned renderer only after report structure and executive content are approved.

Each export must state:
- assessment ID;
- tenant/organisation display identity as authorised;
- scan timestamp and time zone;
- exact target/repository commit/image digest;
- collector versions;
- coverage and exclusions;
- evidence classification and confidence;
- risk methodology/version;
- limitations and non-conclusions;
- report snapshot hash.

## 13.3 Secure sharing model

Sharing is not enabled by default. Proposed `ReportShare`:
- random high-entropy bearer token shown once;
- only token hash stored in DB;
- associated report/assessment and tenant;
- read-only permissions;
- created by actor;
- created/expiry/revoked timestamps;
- optional recipient restriction or one-time access code;
- access count and last-access metadata;
- rate limiting;
- no index/search listing;
- no access to tenant dashboard or raw unrelated evidence;
- audit events for create, view, download, revoke and expiry.

A share token must be revocable immediately. Signed object-storage URLs should be short-lived and issued only after share-token validation.

## 13.4 Sharing flow

```mermaid
sequenceDiagram
  actor Owner
  participant API as Report API
  participant Auth as RBAC/Tenant
  participant DB as PostgreSQL
  actor Recipient
  participant Share as Share Endpoint
  participant Report as Snapshot Service

  Owner->>API: Create share (assessment, expiry, scope)
  API->>Auth: Verify share permission and tenant
  API->>DB: Store token hash + expiry + scope
  API-->>Owner: Return raw token once
  Recipient->>Share: Open share URL + token
  Share->>DB: Hash token and lookup share
  DB-->>Share: Active, not expired/revoked
  Share->>Report: Load frozen report and verify hash
  Report-->>Recipient: Read-only report
  Share->>DB: Append share.accessed audit event
  Owner->>API: Revoke share
  API->>DB: Set revoked_at and append audit event
```

---

# 14. API and event contracts

API paths below are proposed. They must be reconciled with existing `/api/v1` routes and response conventions before implementation.

## 14.1 Assessment API

| Method | Proposed endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/assessments` | Create unified assessment and enqueue collector jobs |
| GET | `/api/v1/assessments` | Tenant-scoped paginated history |
| GET | `/api/v1/assessments/{assessment_id}` | Assessment summary/detail |
| GET | `/api/v1/assessments/{assessment_id}/jobs` | Collector job and attempt status |
| POST | `/api/v1/assessments/{assessment_id}/cancel` | Cooperative cancellation |
| POST | `/api/v1/assessments/{assessment_id}/retry` | Retry eligible failed jobs under policy |
| GET | `/api/v1/assessments/{assessment_id}/report` | Verify and retrieve frozen report |
| GET | `/api/v1/assessments/{assessment_id}/evidence` | Paginated evidence references, permission gated |

## 14.2 Source ingestion API

| Method | Proposed endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/assessment-inputs/repositories` | Create assessment from GitHub/GitLab repository |
| POST | `/api/v1/assessment-inputs/archives` | Stage archive and bind it to assessment |
| GET | `/api/v1/integrations/git-providers` | List configured provider integrations |
| POST | `/api/v1/integrations/github` | Configure approved GitHub App integration |
| POST | `/api/v1/integrations/gitlab` | Configure approved GitLab integration |

## 14.3 OCI API

| Method | Proposed endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/assessment-inputs/container-images` | Create assessment for image reference/digest |
| GET | `/api/v1/container-images/{input_id}` | View resolved image metadata |
| GET | `/api/v1/assessments/{id}/container-findings` | Retrieve image-specific findings |

## 14.4 Audit and sharing API

| Method | Proposed endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/audit-events` | Tenant-scoped audit query |
| GET | `/api/v1/audit-events/{event_id}` | Read one event if authorised |
| POST | `/api/v1/assessments/{id}/shares` | Create expiring report share |
| GET | `/api/v1/report-shares/{token}` | Read shared report (token-scoped) |
| DELETE | `/api/v1/assessments/{id}/shares/{share_id}` | Revoke share |

## 14.5 Idempotency and error contract

- Assessment creation supports `Idempotency-Key`.
- Repeated submission with the same key and same canonical payload returns the original assessment.
- Same key with different payload returns conflict.
- API returns `202 Accepted` for asynchronous scan creation.
- `409 Conflict` for duplicate active scope where policy requires it.
- `422` for invalid input.
- `403` or non-enumerating `404` for denied resources according to existing security convention.
- `429` for tenant/global concurrency quotas.
- Error responses must be sanitised and include a stable error code and request ID.
- Never return registry tokens, Git tokens, local paths, stack traces or raw internal exception content.

---

# 15. Data model changes and migration strategy

## 15.1 Existing entities to reuse

| Existing model | Reuse |
|---|---|
| `Assessment` | Parent history, status, scope hash, summaries and frozen report |
| `DiscoveryJob` | Durable collector work, lease, retries and progress |
| `Observation` | Structured collector evidence |
| `AssessmentObservation` | Assessment-to-observation association |
| `CryptographicAsset` | Normalised inventory |
| `AssessmentAsset` | Assessment-to-asset association |
| `AssetObservation` | Asset evidence lineage |
| `AssetRelationship` | CBOM relationships |
| `RiskAssessment` / `RiskFactor` | Risk result and contributing factors |
| `Target` / `Scan` | Existing network target/TLS history during transition |

## 15.2 Proposed new/extended entities

### `assessment_inputs` (proposed)

Purpose: typed immutable source identity for every assessment input.

Fields:
- `id`, `assessment_id`, `tenant_id`;
- `input_type` (`network_target`, `repository`, `container_image`, `archive`, `configuration`);
- `provider` (`github`, `gitlab`, `oci_registry`, `local_upload`, etc.);
- `canonical_locator` (credential-free);
- `requested_revision` (branch/tag/digest/reference);
- `resolved_revision` (commit SHA or manifest digest);
- `platform` (OCI OS/architecture where applicable);
- `metadata` (allowlisted non-secret metadata);
- `input_sha256`;
- `created_at`.

Do not store tokens, passwords or secret query parameters in locator or metadata.

### `discovery_job_attempts` (proposed)

Purpose: immutable execution-attempt history.

Fields:
- `id`, `discovery_job_id`, `assessment_id`, `tenant_id`;
- `attempt_number`;
- `worker_id`;
- `status`;
- `started_at`, `heartbeat_at`, `completed_at`;
- `exit_category`, `sanitised_error_code`;
- `resource_usage` (bounded metadata);
- `result_summary`;
- `created_at`.

Unique constraint: `(discovery_job_id, attempt_number)`.

### `audit_events` (new)

Use schema in Section 12.3. Consider PostgreSQL partitioning by time only when volume justifies it. Partitioning must not weaken immutability or tenant query controls.

### `report_shares` (new, only if sharing is approved)

Fields:
- `id`, `tenant_id`, `assessment_id`;
- `token_hash` (unique);
- `created_by`;
- `scope` (read-only report);
- `expires_at`, `revoked_at`;
- `created_at`, `last_accessed_at`, `access_count`;
- optional recipient/access policy metadata.

### `outbox_events` (conditional)

Only if current job dispatch cannot guarantee atomic DB-to-broker publication. Fields: event ID, aggregate type/ID, event type, payload reference, created/delivered timestamps, attempt count.

## 15.3 Existing entity extensions

- Extend `JobType` with `CONTAINER_IMAGE_SCAN`; repository ingestion may use `SOURCE_ANALYSIS` with a typed repository input, or a separate `REPOSITORY_INGESTION` job if provider retrieval needs independent retry/security boundaries. Decide after job orchestration review.
- Add `assessment_id` to observations only if it materially simplifies queries and is backed by FK; otherwise retain `AssessmentObservation` as authoritative association.
- Add `tenant_id` first-class columns to tenant-owned records where current JSON snapshot/inherited linkage is insufficient. Use backfill from verified parent relationships and enforce non-null only after reconciliation.
- Extend `Assessment.discovery_sources` and schemas to include container image and repository modes.
- Extend `collector_results` with schema version and per-job/attempt references; avoid treating JSONB as the only source of job truth.
- Extend `target_snapshot` only for backward-compatible target context; do not overload it with repository/image source identity.

## 15.4 ER diagram — proposed extension

```mermaid
erDiagram
  TENANT ||--o{ ASSESSMENT : owns
  ASSESSMENT ||--o{ DISCOVERY_JOB : schedules
  DISCOVERY_JOB ||--o{ COLLECTOR_EXECUTION : attempts
  ASSESSMENT ||--o{ ASSESSMENT_OBSERVATION : includes
  OBSERVATION ||--o{ ASSESSMENT_OBSERVATION : linked
  COLLECTOR_EXECUTION ||--o{ OBSERVATION : produces
  OBSERVATION ||--o{ ASSET_OBSERVATION : supports
  CRYPTOGRAPHIC_ASSET ||--o{ ASSET_OBSERVATION : supported_by
  ASSESSMENT ||--o{ ASSESSMENT_ASSET : contains
  CRYPTOGRAPHIC_ASSET ||--o{ ASSESSMENT_ASSET : included
  ASSESSMENT ||--o{ RISK_ASSESSMENT : evaluates
  TENANT ||--o{ AUDIT_EVENTS : owns
  ASSESSMENT ||--o{ REPORT_SHARE : optional_share
```

This diagram is a target logical model. The current repository does not contain all entities shown (notably a dedicated assessment-input table, a durable attempt ledger implementation, the ORM implementation of DDD `audit_events`, `ReportShare`, and a first-class `Tenant` ORM model in the inspected model tree). Physical schema design and FK strategy must be approved before migrations.

## 15.5 Migration sequence

1. Baseline live schema and Alembic head; do not assume ZIP migration state equals deployed database.
2. Add nullable tenant/source columns and new tables.
3. Backfill source/tenant relationships from trusted parent records and metadata.
4. Verify row counts, orphan counts, tenant mismatches and hash validity.
5. Add indexes and unique constraints.
6. Add FK/check constraints after data reconciliation.
7. Deploy code that writes new fields and reads old/new formats.
8. Run dual-read/dual-write only for a bounded migration period.
9. Make required fields non-null after verified backfill.
10. Remove compatibility paths only in a later approved release.

No destructive migration is permitted without backup, rollback plan and data reconciliation report.

---

# 16. Security architecture and threat controls

## 16.1 Threat model summary

| Threat | Attack path | Required control |
|---|---|---|
| SSRF | Malicious repo/image/target URL resolves to internal service | Host allowlist, DNS/IP validation, redirect revalidation, egress firewall |
| DNS rebinding | DNS changes after validation | Resolve and pin destination; validate connection peer |
| Registry credential theft | Token logged or forwarded to redirected host | Secret manager, short-lived read-only token, host binding, redaction |
| Malicious image layer | Path traversal, symlink escape, decompression bomb | Isolated unpacker, path canonicalisation, quotas, special-file rejection |
| Malicious repository | Hooks/build scripts/submodules execute | No code execution, hooks disabled, submodules/LFS disabled by default |
| Worker compromise | Parser exploit or hostile archive | Non-root worker, sandbox, no control-plane secrets, restricted egress |
| Cross-tenant leakage | IDOR on assessment/report/audit | Tenant-scoped query, object-level authorisation, composite FK/RLS |
| Evidence tampering | Observation/report changed after scan | Canonical hash, immutable snapshot, access controls, integrity checks |
| Audit repudiation | User denies sensitive action | Append-only audit event, actor/request correlation, trusted timestamp |
| Share token abuse | Token guessed/replayed/stolen | High entropy, hash at rest, expiry, revocation, rate limits |
| Resource exhaustion | Huge image/repository/scan fan-out | Per-tenant quotas, global concurrency, size/time/CPU/memory limits |
| Log leakage | Token/source secret appears in logs | Structured logging, redaction, allowlisted metadata |
| Queue replay/confusion | Forged or duplicated job message | DB-authoritative claim, idempotent handler, attempt IDs |
| Risk manipulation | Rule/policy altered to lower risk | Versioned rules, approval workflow, audit and immutable snapshots |

## 16.2 Authentication and authorisation

The current code contains a `SecurityIdentity` abstraction and tenant checks on assessment routes, but the inspected `core/security.py` includes simplified token handling and local development fallback. Production must use verified JWT signature/issuer/audience/expiry or an approved identity provider, and must not treat prefix-based token checks as cryptographic validation.

Required permissions should be explicit, for example:
- `assessment:create`
- `assessment:read`
- `assessment:cancel`
- `assessment:retry`
- `repository:connect`
- `repository:scan`
- `container:scan`
- `report:read`
- `report:share`
- `audit:read`
- `audit:export`
- `policy:manage`

Every new endpoint must use the authenticated identity dependency and object-level tenant checks. The tenant ID must be derived from the authenticated principal, not trusted from a user-controlled body or header alone.

## 16.3 Tenant isolation

- First-class tenant ownership on assessment/input/job/observation/asset/report/audit/share records where appropriate.
- Tenant-scoped repository and registry integrations.
- Composite tenant-aware foreign keys where feasible.
- PostgreSQL Row-Level Security as defence in depth after connection-pool context handling is verified.
- Explicit tenant context set/reset for every DB transaction.
- Cross-tenant negative tests for every resource endpoint.
- Non-enumerating responses for inaccessible resource IDs.
- Tenant ID cannot be changed by ordinary update endpoints.

## 16.4 Data classification and minimisation

| Data | Classification | Handling |
|---|---|---|
| Public endpoint metadata | Internal | Store minimum necessary |
| Repository source contents | Confidential customer data | Ephemeral workspace; no full retention by default |
| Registry credentials | Secret | Secret manager only; never DB/log/report |
| Private keys | Prohibited | Do not collect or persist |
| Public certificates | Internal/customer confidential depending on context | Store metadata and fingerprint; avoid unnecessary raw copies |
| Observations/CBOM | Confidential | Tenant-scoped DB and encrypted backups |
| Reports | Confidential | Private storage, authorised retrieval |
| Audit events | Restricted | Limited roles, retention and integrity protection |
| Share tokens | Secret bearer credential | Hash at rest; raw value returned once |

## 16.5 Security gates before production

- Production-grade identity provider/JWT verification.
- RBAC and object-level authorisation.
- Tenant data model/RLS review.
- Registry/Git credential management.
- Worker sandbox and egress controls.
- Image/repository parser threat testing.
- Audit append-only DB permissions.
- Encryption at rest and backup encryption.
- Secret redaction verification.
- Penetration test / independent security review for external sharing.

---

# 17. Reliability, scalability and operations

## 17.1 Job reliability

- PostgreSQL remains authoritative for job state.
- Worker claims must be atomic.
- Lease heartbeat and zombie recovery remain enabled.
- Every attempt is recorded.
- Retry only transient failures (network reset, provider throttling, temporary service errors).
- Do not retry permanent validation/authorisation failures.
- Exponential backoff with jitter and maximum retry budget.
- Cancellation is cooperative and checked between expensive stages.
- Worker shutdown stops accepting new jobs and allows bounded cleanup.
- Idempotency prevents duplicate observation/asset writes.

## 17.2 Worker pools

Recommended logical queues:
- `tls-discovery`
- `source-analysis`
- `container-image-analysis`
- `config-import`
- `risk-assessment`

Initially they may be handled by one worker deployment with concurrency limits, but container and source jobs should be separable by queue and resource profile. OCI unpacking has higher disk/CPU needs than TLS handshakes.

## 17.3 Resource limits (proposed, tune by benchmark)

| Resource | Control |
|---|---|
| Image compressed size | Configurable hard cap |
| Image uncompressed size | Configurable hard cap |
| Layer count | Configurable hard cap |
| Repository checkout size | Configurable hard cap |
| File count | Configurable hard cap |
| Individual file size | Configurable hard cap |
| CPU | cgroup/container quota |
| Memory | cgroup/container limit |
| Disk | dedicated workspace quota |
| Wall-clock | job timeout |
| Network | egress allowlist and bandwidth/time limits |
| Concurrency | global and per-tenant caps |
| Retained artifacts | tenant quota and retention policy |

Exact limits are open decisions and must be established from product requirements, infrastructure capacity and adversarial testing. Do not copy current source upload limits as OCI limits without measurement.

## 17.4 Observability

Operational logs/metrics/traces should include:
- request ID, assessment ID, job ID, attempt ID;
- collector and version;
- status and duration;
- bytes fetched/unpacked;
- files/layers/packages examined;
- findings count;
- coverage counters;
- retry and lease recovery count;
- resource usage;
- sanitised error code.

Metrics:
- queue depth and age;
- job duration percentiles by collector;
- failure/retry rate;
- worker saturation;
- bytes downloaded/unpacked;
- cleanup failures;
- DB connection saturation;
- report generation latency;
- audit write failures.

Do not place raw repository content, source snippets, access tokens, private keys or secret values in metric labels or logs.

## 17.5 Backup and recovery

- PostgreSQL backup and point-in-time recovery.
- Object storage versioning or retention controls where evidence is stored.
- Periodic restore test.
- Report hash verification after restore.
- Audit chain/checkpoint verification.
- Staging workspace cleanup after crash.
- Documented RPO/RTO approved by leadership.

---

# 18. Testing and verification strategy

## 18.1 Test layers

| Layer | Required tests |
|---|---|
| Unit | URL parser, OCI manifest parser, layer whiteout, package parser, evidence normaliser, audit event builder |
| Contract | Collector input/output schemas, provider adapter contracts, error envelope |
| Integration | API → DB → job → worker → observation → CBOM → report |
| Security | SSRF, DNS rebinding, archive traversal, symlink escape, decompression bomb, malicious layer, token leakage |
| Reliability | Worker crash, lease expiry, duplicate queue delivery, retry, cancellation |
| Tenant | Cross-tenant assessment/job/evidence/report/audit/share access denied |
| Data | Migration backfill, FK integrity, immutable report hash, audit append-only permissions |
| Performance | Large repository/image, concurrency, DB query pagination, queue backlog |
| E2E | Create scan, view progress, inspect results, reopen history, export report, audit event visible |
| Regression | Existing TLS, source archive, dependency, CBOM, risk and report tests remain green |

## 18.2 OCI fixtures

Create synthetic local test images/OCI layouts:
- image with OpenSSL package;
- image with Python cryptography package;
- image with Node crypto library;
- image with Java crypto provider;
- multi-layer image where later layer deletes an earlier file;
- whiteout and opaque directory cases;
- malformed manifest;
- wrong layer digest;
- path traversal and symlink escape;
- decompression bomb / oversized layer;
- image with no crypto findings;
- multi-platform manifest.

Use synthetic fixtures; do not depend on uncontrolled public registry state in unit tests.

## 18.3 Repository fixtures

- public fixture repository at known commit;
- private fixture with least-privilege test credential;
- branch moves after assessment creation;
- tag changes after assessment creation;
- malicious `.git` metadata;
- hooks present but must not execute;
- submodule reference (must skip by default);
- Git LFS pointer (must skip/report by default);
- symlink escape;
- oversized tree and file;
- unsupported languages and coverage reporting;
- secrets in repository (redacted, never persisted).

## 18.4 Audit tests

- Successful and denied action events emitted.
- Audit event is written in same transaction/outbox as sensitive action.
- App DB role cannot update/delete audit rows.
- Hash validation catches modified event.
- Cross-tenant audit read denied.
- Secret values are absent.
- Share create/view/revoke/expire actions are audited.
- Audit export requires explicit permission.

## 18.5 Release gates

A phase cannot be declared complete merely because the UI displays a result. Completion requires:
- code review;
- unit and integration tests;
- security tests;
- migration verification;
- negative and boundary tests;
- reproducible demo fixture;
- coverage/limitation documentation;
- updated API and architecture docs.

---

# 19. Requirements and traceability

## 19.1 Functional requirements

| ID | Requirement | Priority | Acceptance summary |
|---|---|---|---|
| QF-SX-FR-001 | Create unified assessment for OCI image | P1 | Image input becomes durable assessment and job |
| QF-SX-FR-002 | Resolve and pin OCI manifest digest | P1 | Requested ref and resolved digest persisted |
| QF-SX-FR-003 | Verify OCI layer digests | P1 | Mismatch rejected and audited |
| QF-SX-FR-004 | Safely unpack OCI layers | P1 | No path escape; quotas and whiteouts tested |
| QF-SX-FR-005 | Discover container packages and crypto libraries | P1 | Structured observations with provenance |
| QF-SX-FR-006 | Ingest GitHub repository | P2 | Exact commit scanned |
| QF-SX-FR-007 | Ingest GitLab repository | P2 | Exact commit scanned |
| QF-SX-FR-008 | Reuse local archive ingestion | P2 | Archive is assessment-bound and async |
| QF-SX-FR-009 | Unified job lifecycle | P3 | All collectors use durable jobs |
| QF-SX-FR-010 | Record attempt history | P3 | Each retry has immutable attempt record |
| QF-SX-FR-011 | Persist all assessment observations | P4 | History survives restart |
| QF-SX-FR-012 | Freeze report snapshot | P4 | Historical hash verifies |
| QF-SX-FR-013 | Append audit events | P5 | Required actions create immutable-style records |
| QF-SX-FR-014 | View assessment history | P6 | Tenant-scoped pagination and filters |
| QF-SX-FR-015 | Reopen historical result | P6 | No rescan required |
| QF-SX-FR-016 | Export reports | P6 | Snapshot-based export |
| QF-SX-FR-017 | Create/revoke expiring share | P6, conditional | Share scope enforced and audited |

## 19.2 Non-functional requirements

| ID | Requirement | Acceptance |
|---|---|---|
| QF-SX-NFR-001 | Tenant isolation | Cross-tenant negative tests pass |
| QF-SX-NFR-002 | No untrusted code execution | Image/repository test proves no execution path |
| QF-SX-NFR-003 | Resource bounded | Limits enforced at API, worker and filesystem layers |
| QF-SX-NFR-004 | Evidence provenance | Every observation has source, revision, collector version and timestamp |
| QF-SX-NFR-005 | Reproducibility | Commit/digest and rule versions stored |
| QF-SX-NFR-006 | Historical integrity | Report snapshot hash verifies |
| QF-SX-NFR-007 | Audit accountability | Actor/action/resource/outcome/time recorded |
| QF-SX-NFR-008 | Secret minimisation | Automated tests assert no token/private-key values in DB/logs |
| QF-SX-NFR-009 | Recovery | Worker lease expiry and retry tests pass |
| QF-SX-NFR-010 | Explainability | Findings link to evidence and detection method |
| QF-SX-NFR-011 | Availability | Approved RPO/RTO and restore tests |
| QF-SX-NFR-012 | Accessibility/usability | History/detail views support clear status and coverage display |

## 19.3 Requirement-to-component mapping

| Requirement group | Components |
|---|---|
| FR-001–005 | Assessment API, OCI adapter, OCI worker, safe unpacker, normaliser, CBOM |
| FR-006–008 | Repository provider adapters, source worker, existing source/dependency scanners |
| FR-009–010 | AssessmentService, JobService, worker supervisor, attempt model |
| FR-011–012 | Observation association, PostgreSQL, report snapshot builder |
| FR-013 | Audit service/model/API and DB permissions |
| FR-014–017 | Assessment UI/API, report service, share service |
| NFR-001–012 | Identity, tenant data model, worker sandbox, storage, test/ops controls |

---

# 20. Delivery plan and acceptance gates

Implementation order is deliberately dependency-aware.

## Phase 0 — Architecture approval and preflight

Deliverables:
- Review this document with Technical Lead/CISO.
- Confirm OCI input modes and registry policy.
- Confirm public/private Git provider scope.
- Confirm identity and tenant model.
- Confirm object storage/retention and report-sharing policy.
- Inspect Alembic head and current database state.
- Create implementation branches and test fixtures.

Exit gate: architecture decisions approved; no unresolved security-critical blocker.

## Phase 1 — OCI scanner vertical slice

1. OCI reference parser and registry policy.
2. Manifest/index resolution and digest pinning.
3. Layer fetch and digest verification.
4. Safe layer unpacker with quotas and whiteouts.
5. Package inventory adapter.
6. Cryptographic library/config discovery.
7. Observation and CBOM integration.
8. Unit/security/integration tests.
9. Demonstrable image fixture and report.

Exit gate: scan one known fixture end-to-end; show digest, packages, cryptographic findings, coverage and evidence.

## Phase 2 — Repository ingestion vertical slice

1. Provider URL canonicalisation and allowlist.
2. Public GitHub provider adapter (if approved as first provider).
3. Commit pinning and bounded source retrieval.
4. No-hooks/no-submodule/no-build execution controls.
5. Existing SourceScanner and DependencyScanner integration.
6. GitLab adapter.
7. Private repository integration after secret management approval.
8. Tests and demo repository.

Exit gate: repository at exact commit produces source/dependency observations linked to assessment.

## Phase 3 — Unified execution and attempt history

1. Add job types and schemas.
2. Add attempt model/migration.
3. Refactor direct source upload into assessment lifecycle.
4. Integrate TLS `Scan` history into assessment view.
5. Add idempotency and outbox if required.
6. Implement partial success, cancellation and retry semantics.
7. Test crash/recovery and duplicate dispatch.

Exit gate: TLS, source, dependency and OCI collectors share one assessment lifecycle.

## Phase 4 — Persistent history and evidence

1. Add/complete typed assessment inputs.
2. Link all observations to assessments.
3. Store exact repository commit/image digest provenance.
4. Add indexes and tenant-safe constraints.
5. Verify snapshot freezing and hashes.
6. Test restart/history retrieval and migrations.

Exit gate: every assessment can be reopened and verified after service restart.

## Phase 5 — Audit logging

1. Approve audit event catalogue.
2. Add AuditEvent schema and append-only DB permissions.
3. Add transactional event writer/outbox.
4. Instrument assessment/job/report/integration/share actions.
5. Add audit API and UI.
6. Test tamper detection, tenant access and secret redaction.

Exit gate: critical user/system actions produce queryable audit events.

## Phase 6 — Dashboard and secure sharing

1. Unified history list and filters.
2. Assessment detail with job/attempt/coverage.
3. Historical evidence and CBOM navigation.
4. Snapshot-based exports.
5. Share token lifecycle (if approved).
6. Audit viewer.
7. Frontend security and E2E tests.

Exit gate: end-to-end user journey from scan creation to history/report/audit is demonstrable.

## Phase 7 — Production readiness

- Independent security review.
- Load and resource exhaustion tests.
- Database restore and report hash verification.
- Worker isolation and egress validation.
- Operational runbooks and alerts.
- Release/rollback plan.
- Stakeholder acceptance.

---

# 21. Risks, dependencies and open decisions

## 21.1 Risks

| Risk | Impact | Mitigation |
|---|---|---|
| OCI extraction vulnerabilities | Worker compromise or data exfiltration | Isolated unprivileged unpacker, fuzzing, quotas, no socket |
| Image size variability | Resource exhaustion and long jobs | Configurable quotas, worker pool and concurrency caps |
| Package presence overinterpreted | False runtime-use claims | Evidence classification and explicit limitations |
| Git provider rate limits | Failed or delayed scans | Backoff, provider integration, quotas and caching of immutable metadata |
| Private credential leakage | Customer compromise | Short-lived tokens, secret manager, redaction |
| Duplicate history paths | Inconsistent reports | Canonical Assessment and source migration |
| Legacy direct source endpoint | Bypasses audit/tenant lifecycle | Deprecate or route through assessment flow |
| Weak production auth | Cross-tenant data exposure | Production identity integration and negative tests |
| Audit write failure | Missing accountability | Transactional outbox/commit policy and monitoring |
| Share link leakage | Report exposure | High entropy, hash at rest, expiry, revocation and rate limiting |
| Tenant schema migration | Data integrity risk | Backfill, reconciliation, phased constraints and rollback |
| Scope creep into full SCA/DAST | Delivery delay | Explicit phase boundaries and acceptance criteria |

## 21.2 External dependencies

- GitHub App or approved GitHub API access.
- GitLab application/token strategy.
- Registry protocol and authentication support.
- OCI parsing/unpacking library/tool selection.
- Private object storage and KMS/secret manager decision.
- Production identity provider and RBAC model.
- Infrastructure capacity and worker sandbox capabilities.
- Legal/contractual authorisation for scanning customer/government assets.

## 21.3 Open decisions requiring stakeholder approval

| ID | Decision | Options / recommendation |
|---|---|---|
| OD-001 | OCI input | Registry reference first; archive input optional |
| OD-002 | Registry allowlist | Explicit approved hosts; no arbitrary registry access |
| OD-003 | Multi-platform image | Require explicit platform or policy default |
| OD-004 | Git provider sequence | Public GitHub first, then GitLab; private access after app integration |
| OD-005 | Local directory input | Archive upload or trusted CLI/agent |
| OD-006 | Evidence object storage | Private object storage recommended for larger artifacts; DB remains state source |
| OD-007 | Tenant schema | First-class tenant columns plus RLS after design review |
| OD-008 | Report sharing | Disabled by default; enable expiring/revocable share after policy approval |
| OD-009 | PDF report | Add after executive report content and renderer approval |
| OD-010 | Audit integrity | Append-only DB permissions minimum; hash chain/checkpoint based on assurance needs |
| OD-011 | Worker sandbox | Select platform-compatible sandbox after threat review |
| OD-012 | Limits/quotas | Benchmark and security-test before setting production defaults |

---

# 22. Implementation readiness checklist

Implementation must not start until the following are satisfied:

- [ ] Technical Lead and CISO reviewed the target architecture.
- [ ] Existing Alembic head and deployed database schema have been inspected.
- [ ] Current source upload path and assessment upload path have been reconciled.
- [ ] Production authentication/JWT/IdP implementation is confirmed.
- [ ] Tenant ownership and cross-tenant constraints are approved.
- [ ] OCI registry and image input policy is approved.
- [ ] Worker isolation and egress policy are approved.
- [ ] Repository provider and credential strategy are approved.
- [ ] Evidence retention and secret handling are approved.
- [ ] Audit event catalogue and append-only mechanism are approved.
- [ ] Report sharing policy is approved or explicitly deferred.
- [ ] Synthetic test fixtures and acceptance tests are prepared.
- [ ] Implementation branch and rollback/migration plan are ready.

---

# 23. Mermaid diagram catalogue
24. Independent review reconciliation and binding architecture decisions
25. Final independent validation record

The Markdown source intentionally retains Mermaid diagrams as editable text so engineers can render and maintain them in GitHub, Mermaid-compatible documentation tooling or IDE extensions. The PDF companion contains rendered equivalents of the principal architecture, deployment, lifecycle, OCI, repository, data model, audit and sharing diagrams.

## 23.1 Architecture diagram maintenance

When changing a diagram:
1. Update the Mermaid source in this document.
2. Update the corresponding PDF diagram.
3. Update component/requirement mapping if responsibilities change.
4. Record material architectural changes in the ADR register.
5. Ensure diagrams continue to distinguish existing components from proposed components.

---

## Approval record

| Role | Name | Decision | Date |
|---|---|---|---|
| Technical Lead | Pending | Pending review | — |
| CISO / Security | Pending | Pending review | — |
| Product Owner | Pending | Pending review | — |
| Engineering Owner | Pending | Pending review | — |

**End of document.**


# 24. Independent review reconciliation and binding architecture decisions

This section is normative for the proposed v1.1 design. It supersedes inconsistent statements elsewhere in v1.0. It is based on static inspection of the uploaded repository ZIP and the named source documents. It does not assert that the required code, migrations, or runtime controls have been implemented.

## 24.1 Source-of-truth and evidence limits

Review inputs inspected:

- `docs/02-technical-architecture/SAD_v1.0.md`
- `docs/02-technical-architecture/TRD_v1.0.md`
- `docs/03-database/Database_Design_v1.0.md`
- `docs/04-api/API_Specification_v1.0.md`
- `docs/07-security/Threat_Model_Security_Architecture_v1.0.md`
- `docs/02-technical-architecture/Implementation_Blueprint_v1.0.md`
- ORM/service source under `services/api/app/db/models/`, `services/api/app/services/assessment_service.py` and `services/api/app/core/security.py`.

The review is static. No production database, live identity provider, running registry, current remote Git branch, deployment environment or full test suite was available for verification. Alembic migration state and test execution remain release gates. The ZIP filename is not a Git identity; record the exact `git rev-parse HEAD` and working-tree state when the engineering team establishes the authoritative baseline.

## 24.2 Reconciliation matrix

| Concern | Existing design contract | Observed implementation | v1.1 binding direction |
|---|---|---|---|
| User-requested workflow | DDD defines `scans` as requested operation with scope and authorisation snapshot | `Assessment` is a rich aggregate with status/stage, target snapshot, scope hash, collector results, retry metadata and report snapshot | `Assessment` is canonical product workflow for new multi-source features. No new generic Scan aggregate. Existing `Scan` is treated as legacy TLS execution model pending ADR-001 and migration review |
| Durable work | DDD defines `scan_jobs` for collector/normalise/correlate/assess/report | `DiscoveryJob` is durable and has `assessment_id`, type, input parameters, retry, worker lease and lifecycle | `DiscoveryJob` remains the execution work unit. Do not create `ScanJob` in parallel. Add missing capabilities to it only after migration compatibility review |
| Per-attempt history | DDD defines `collector_executions`, one row per collector attempt | `DiscoveryJob` has retry count/lease; attempt detail is not a fully separate durable row in inspected ORM | Reuse the `collector_executions` concept as the preferred attempt ledger, but map its FK to `discovery_jobs.id` and include assessment/tenant scope. Do not introduce a second attempt entity. ADR-002 binds the existing DDD `collector_executions` concept to the implemented `DiscoveryJob` model |
| Observation linkage | DDD observation schema references scan/job/execution | ORM `Observation` has `scan_id`; `AssessmentObservation` joins it to Assessment | Preserve immutable observations. Add a first-class FK to `discovery_job_id` and optional `collector_execution_id` only via reviewed migration; retain `AssessmentObservation` association for assessment membership until a safe denormalisation decision is approved |
| Audit | DDD section 12.2 defines `audit_events`, append-only role and event fields | Inspected ORM model listing did not include an audit event model | Implement the existing DDD `audit_events` contract; do not create a parallel audit schema. Validate Alembic and DB grants |
| Tenant ownership | DDD assigns tenant ownership and RLS; SAD describes trust boundaries | `Assessment` and related ORM require review for consistent tenant FK propagation | Every parent and child read/write must be tenant-scoped; RLS is defence-in-depth, not a substitute for application authorisation |
| API | API Spec already defines assessment/workflow, collector and audit concepts | Existing endpoints/services are present; new v1.0 endpoints were not fully reconciled | Extend existing routes and schemas; do not introduce semantically duplicate `/scans` and `/assessments` APIs for same operation |
| Reports | DDD and implementation include report snapshots | `Assessment` contains report snapshot and hash | Reuse snapshot and hash; make renderer/version metadata explicit. Share only snapshot IDs, never mutable live query results |

### Decision ADR-001 — Canonical workflow aggregate

**Decision proposed:** `Assessment` is the canonical user-requested multi-source assessment aggregate. `DiscoveryJob` is its durable unit of asynchronous work.

**Rationale:** This model is implemented in the inspected service and ORM and already carries scope hash, target snapshot, source selection, job coordination, result summaries, coverage, risk and report snapshot. Promoting a second `Scan` aggregate would create competing statuses, cancellation semantics, idempotency keys and history APIs.

**Compatibility rule:** The existing `Scan` model may continue to serve legacy TLS-only endpoints during transition, but every new TLS collector execution launched as part of a multi-source Assessment must be represented under that Assessment and its DiscoveryJob. A legacy Scan row may be linked for backward compatibility; it must not become a second parent lifecycle.

**Migration requirement:** Inventory all reads/writes of `Scan`, `scans`, `DiscoveryJob`, `Assessment`, and `/scans` routes. Define backfill/link strategy, dual-read period if required, deprecation window, rollback and data retention. Do not drop `scans` until no supported consumer depends on it and production data has been reconciled.

### Decision ADR-002 — Attempt ledger

**Decision proposed:** Use the existing DDD `collector_executions` concept as the durable attempt record, mapped to `discovery_jobs` and `assessments`. Do not create a separate attempt entity under a competing name; use `collector_executions` consistently across DDD, ORM, API and migrations.

Required attempt fields:

- `id`, `tenant_id`, `assessment_id`, `discovery_job_id`
- `attempt_number` (unique within job), `collector_id`, `collector_version`
- `status` (`queued`, `claimed`, `running`, `succeeded`, `partially_succeeded`, `failed`, `timed_out`, `cancelled`, `abandoned`)
- `worker_id`, `lease_expires_at`, `heartbeat_at`
- `started_at`, `completed_at`, `duration_ms`
- `input_snapshot_hash`, `coverage_summary`, `observation_count`
- `sanitized_error_code`, `sanitized_error_summary`
- `created_at`

Use a unique constraint on `(discovery_job_id, attempt_number)` and tenant-aware indexes. A retry creates a new immutable attempt row; it does not overwrite the preceding attempt. Job-level `retry_count` is an aggregate/counter, not the historical source of truth. Attempt rows must never contain credentials, bearer tokens, raw secrets or full environment dumps.

### Decision ADR-003 — Audit persistence

**Decision proposed:** Implement the DDD `audit_events` table as the sole authoritative audit-event store.

Minimum required fields from the existing DDD contract: event ID, tenant, actor user/actor type, action, resource type/resource ID, result, request ID, source IP, user agent, event data, occurred time and created time. Add correlation/trace identifiers only if not already represented. Keep event data schema-versioned and redact secrets before persistence.

Controls:
- Application runtime role: `INSERT` and tenant-scoped `SELECT` only; no ordinary `UPDATE` or `DELETE`.
- Separate migration/retention role for controlled maintenance, with break-glass approval and independent audit.
- Database constraints and service layer enforce immutable event semantics.
- Hash chaining or external WORM export is a separate hardening option; do not claim tamper-proof merely because application code omits update methods.
- Security-sensitive audit writes must be transactionally coupled to the business action where feasible, or use a transactional outbox. Do not silently drop an audit event after a successful sensitive action.
- Audit failure policy must be explicit per action. For credential, permission, tenant, share creation/revocation and destructive scope changes, fail closed if durable audit cannot be committed.

## 24.3 Tenant ownership and isolation requirements

The canonical ownership chain is:

`Tenant → Project/Workspace → Target or immutable input snapshot → Assessment → DiscoveryJob → CollectorExecution → Observation/Evidence → ReportSnapshot/ReportShare`.

Each child must be tenant-consistent with its parent. Enforce with composite foreign keys where practical (for example `(tenant_id, assessment_id)` referencing a unique `(tenant_id, id)` parent key), plus application-level authorisation and PostgreSQL RLS. Never trust a caller-supplied `tenant_id` header as proof of membership.

Required controls:
1. Resolve tenant membership only from a cryptographically verified principal and server-side membership lookup.
2. Derive tenant context from authenticated identity; reject a conflicting tenant selector unless the principal has an explicit cross-tenant administrative permission.
3. Apply tenant predicates to every query, including nested relationships, downloads, exports, retry/cancel and share resolution.
4. Set PostgreSQL tenant context transaction-locally (`SET LOCAL`) to avoid connection-pool context leakage; test transaction rollback and pooled connection reuse.
5. Use RLS policies with both `USING` and `WITH CHECK`; deny by default when tenant context is absent.
6. Background workers must receive an immutable, signed or server-generated job context and re-check tenant/resource ownership before execution and before writing results.
7. Object-storage keys must be opaque and tenant-scoped; bucket policy must prevent cross-tenant reads even if an object key is guessed.
8. Cross-tenant negative tests are mandatory for every resource family.

## 24.4 Authentication and authorisation release blocker

Static inspection of `services/api/app/core/security.py` shows production/staging code paths that use token-prefix checks such as `prod_valid_` and derive identity from placeholder token handling; API-key handling also uses prefix checks. This is not cryptographic JWT verification and must not be accepted as production authentication. The presence of a fail-closed branch does not make the credential valid.

Before production or external pilot:
- Integrate a real OIDC/JWT verifier with an explicit allow-listed algorithm set, signature verification against trusted JWKS, `iss`, `aud`, `exp`, `nbf`, and (where applicable) `azp`/client validation.
- Cache JWKS with bounded TTL and safe key rotation; reject `alg=none`, unknown `kid`, algorithm confusion and invalid key types.
- Map `sub` to an active user/service principal and resolve tenant memberships/roles server-side. Do not accept tenant identity or admin role from unsigned headers or token string parsing.
- API keys, if retained, must be high-entropy random secrets stored as keyed hashes, shown once, scoped, tenant-bound, expiry-capable, revocable and rate-limited. Compare hashes in constant time.
- Separate authentication, tenant membership, role and fine-grained permission checks. Deny by default.
- Add tests for expired/not-yet-valid token, bad signature, wrong issuer/audience, key rotation, revoked user, disabled tenant, missing membership, cross-tenant IDOR, API-key revocation and privilege escalation.
- Remove all placeholder production acceptance prefixes before enabling production mode.

**Gate:** Until verified token validation and tenant membership resolution are implemented and tested, deployment is restricted to local/test environments with synthetic data. Do not expose the API to the public internet or customer data.

## 24.5 OCI image scanner — mandatory technical boundaries

The OCI scanner is an offline artifact inspector. It MUST NOT pull and run the image through Docker/Podman, create a container, execute an entrypoint, invoke package-manager scripts or mount the host Docker socket.

### Registry resolution and trust
- Accept only configured registry hosts or an administrator-approved registry allow-list. Reject arbitrary URL schemes, embedded credentials, IP literals unless explicitly approved, and redirect targets outside the same allow-list.
- Resolve a tag once to a manifest/index digest and persist the immutable digest. A tag is mutable and is never the scan identity.
- Verify content digests for manifests, config blobs and layer blobs while streaming. Reject digest mismatch.
- For multi-platform indexes, select an explicit platform (`os/architecture/variant`) or scan all approved platform manifests as distinct child executions. Persist selected platform and manifest digest.
- Handle authentication through short-lived, least-privilege registry credentials from a secrets manager; never place credentials in job payloads, logs, audit events or report snapshots.
- Rate-limit registry calls and apply bounded retries only for transient errors.

### Layer and filesystem processing
- Stream layers to a quota-controlled scratch area; enforce maximum compressed bytes, expanded bytes, layer count, file count, per-file size, path depth, total processing time and decompression ratio.
- Apply OCI/Docker whiteout semantics correctly, including opaque directory markers. Do not treat a whiteout marker as an ordinary file.
- Reject or safely neutralise absolute paths, `..` traversal, NULs, device nodes, FIFOs, sockets and unsafe path encodings. Do not follow symlinks outside the extraction root. Define hardlink handling and reject dangling/out-of-root link targets.
- Handle foreign/nondistributable layers only under explicit policy; do not fetch arbitrary external URLs embedded in manifests.
- Preserve layer provenance: digest, ordinal, media type, compressed/uncompressed sizes and platform.
- Use ephemeral per-job workspace, non-root UID, read-only root filesystem where possible, no host mounts, no Docker socket, no privilege escalation, seccomp/AppArmor/SELinux profile and CPU/memory/PID/disk/time quotas.
- Disable worker network egress during local layer analysis. Registry fetch is a separate constrained acquisition phase.
- Delete scratch data on success/failure/cancellation; cleanup failure produces an operational security event and quarantines the workspace.

### Discovery semantics
- Distinguish `present_in_image`, `referenced_by_binary`, `linked_or_loaded` (only if statically supportable), and `observed_in_runtime` (not provided by offline scanning). Do not claim runtime algorithm use from package presence alone.
- Record package database provenance and fallback filesystem heuristics separately; report confidence and limitations.
- Scan certificates/public cert metadata and configuration without collecting private key material or secret contents.
- Package/CVE matching is a separately versioned feed capability; do not imply vulnerability coverage without a defined data source, freshness SLA and license review.

## 24.6 GitHub/GitLab repository ingestion — mandatory technical boundaries

- Prefer GitHub App installation tokens and GitLab project/group access tokens with read-only repository scope, short lifetime and tenant/project binding. Do not ask users to paste personal access tokens into ordinary form fields.
- Provider adapter validates provider identity, repository ownership/installation membership and configured host. Self-hosted GitLab requires explicit administrator allow-list and TLS validation.
- User selects a repository and immutable commit SHA. Resolve branch/tag to commit once; persist provider, canonical repository ID, repository URL (sanitised), commit SHA, ref requested, default branch metadata and provider response timestamp.
- Reject arbitrary clone URLs and redirect chains. Protect against SSRF, DNS rebinding, private/link-local/metadata IP access and unexpected scheme/port. Revalidate DNS and destination at connection time.
- No webhooks or repository write permissions are required for read-only scanning. Do not install hooks, write statuses, create branches or modify repository content in this phase.
- Submodules, Git LFS, Git alternates and nested repositories are disabled by default; require explicit opt-in and independent host/size validation before fetching.
- Never execute build scripts, tests, package lifecycle scripts, Makefiles, Dockerfiles or repository-provided binaries.
- Apply limits to repository size, file count, individual file size, history depth, path depth, total download bytes, scan duration and concurrent jobs.
- Exclude or redact secret values; findings may include location and detector metadata but must not persist raw credentials.
- Persist path, line range, blob/commit identity, parser/rule version and minimal evidence excerpt with bounded size.
- Token revocation/uninstallation must prevent future access; queued jobs re-check authorisation before fetching.

## 24.7 API and schema compatibility rules

The existing API Specification already contains assessment/workflow and collector execution contracts. v1.1 therefore requires an API diff, not a parallel API design.

- Keep `/assessments` as the public user-requested workflow resource for multi-source assessments.
- Keep `/discovery-jobs` (or the existing documented route name) as the child work resource. Use the actual API specification's path and schema as authoritative; do not mint a second route if one already exists.
- Legacy `/scans` routes may remain for compatibility with TLS-only clients, but document their deprecation/relationship to Assessment.
- Add source-specific endpoints only where provider onboarding, registry credentials or upload lifecycle cannot be represented by existing contracts.
- Every endpoint must define tenant scope, permission, idempotency, pagination, error model, rate limit, audit event and data classification.
- For create/retry/cancel operations, use idempotency keys and optimistic concurrency/version checks where needed.
- Do not expose raw worker payloads, secrets, internal storage paths or exception traces.
- Generate OpenAPI from implemented schemas and compare it in CI with the approved API contract.

## 24.8 Assessment input and evidence model — minimal additive delta

Do not add a generic `AssessmentInput` table until the existing `targets`, authorisation records, scope snapshot and assessment target snapshot are mapped. First produce a field-level data dictionary and migration impact analysis.

The canonical source identity must be captured in a typed, versioned input snapshot. At minimum:
- `input_type`: `oci_image`, `git_repository`, `source_archive`, `network_target`, `config_bundle`
- immutable identity: OCI digest + platform; repository canonical ID + commit SHA; archive content SHA-256; target ID + pinned destination/scope
- `requested_by`, authorisation record reference, selected collectors and policy version
- snapshot schema version and canonical hash
- created timestamp and source provider metadata

The snapshot is immutable after assessment creation. Corrections create a new assessment or explicit amendment event; they do not rewrite what was scanned.

Observation/evidence provenance must include assessment ID, discovery job ID, attempt/execution ID, collector name/version, input identity/hash, timestamp, method, source location (path/line, layer digest/path, endpoint/certificate), normalisation version, confidence, content hash and redaction state. Large evidence blobs go to private object storage with checksum, encryption, retention and access audit; relational rows keep metadata and immutable references. Do not store private keys or secret values.

## 24.9 Report snapshots and sharing

- Assessment report snapshot is the authoritative historical output. It must include schema version, generator version, risk-engine version, collector versions, input snapshot hash, completion timestamp, coverage and content hash.
- Regeneration under a newer renderer creates a new derived artifact linked to the original assessment; it must not silently mutate the historical snapshot.
- A report share is optional and disabled by default. Share token is generated with a cryptographically secure RNG, stored only as a keyed hash, shown once, scoped to one immutable report, expiry bounded and revocable.
- Resolve a share token with constant-time comparison, rate limiting, expiry and revocation checks. Do not expose assessment dashboard, evidence browser or tenant data through a report share.
- Audit creation, access, failed access threshold, revocation and expiry. Never log the bearer token.
- If product leadership has not approved external sharing, omit the feature from the first implementation release.

## 24.10 Mermaid diagrams and consistency rules

The existing v1.0 diagram set must be updated to reflect the binding decisions above:
- Component diagram: `Assessment` → `DiscoveryJob` → `CollectorExecution` → `Observation`; no second Scan parent for new assessments.
- Lifecycle diagram: retries create new immutable execution-attempt records; assessment status derives from all required/optional jobs and coverage.
- ER diagram: show `AssessmentObservation` join if retained; show existing DDD `audit_events` as one table; no duplicate `AuditEvent`.
- Deployment diagram: separate registry acquisition egress from offline OCI layer inspection; no Docker socket.
- Audit diagram: business transaction + transactional outbox or fail-closed audit write, append-only DB permissions.
- Tenant boundary diagram: tenant context from verified identity, RLS transaction-local context, worker re-check and object-store boundary.

## 24.11 Required companion-document updates before implementation

This architecture is additive and does not silently rewrite other approved documents. Before code implementation, create a coordinated documentation change set:

1. **ADR register:** record ADR-001 canonical Assessment lifecycle; ADR-002 attempt ledger; ADR-003 audit event implementation; ADR-004 authentication/tenant identity; ADR-005 OCI sandbox boundary; ADR-006 repository ingestion boundary.
2. **Database Design:** reconcile `scans`/`scan_jobs`/`collector_executions` with ORM `assessments`/`discovery_jobs`/`assessment_observations`; document exact migration and deprecation.
3. **SAD:** update control/execution plane, registry acquisition, isolated workers, tenant boundary and trust flows.
4. **TRD:** add OCI and provider-specific repository controls, resource limits, attempt persistence and evidence provenance.
5. **API Specification:** align routes and schemas with actual FastAPI routers; include tenant, permission, audit, pagination and idempotency contracts.
6. **Threat Model:** add OCI archive/layer attacks, registry redirects/credential scope, Git provider token compromise, SSRF/DNS rebinding, tenant IDOR, worker compromise and report-share abuse.
7. **Implementation Blueprint:** keep modular monolith + isolated workers; no premature microservice split.
8. **ORM and Alembic:** map every new/changed field, index, FK, RLS policy, grant and backfill. A model change without a migration is not a completed implementation.

## 24.12 Release gates and acceptance evidence

| Gate | Acceptance evidence | Blocking? |
|---|---|---|
| Canonical lifecycle | ADR accepted; no competing parent workflow; migration plan and compatibility tests | Yes |
| Authentication | Real JWT/OIDC signature/claim verification; API key lifecycle; negative tests | Yes for external exposure |
| Tenant isolation | RLS + application checks; cross-tenant integration tests across API, workers, files and shares | Yes |
| Durable attempts | Attempt rows survive retry, crash, lease expiry and worker replacement | Yes for production history |
| Audit | DDD audit_events implemented; immutable grants; transactional reliability; access tests | Yes for sensitive actions |
| OCI sandbox | Non-root isolated worker, quotas, safe layer extraction, digest validation, no execution/socket | Yes before OCI feature |
| Repository ingestion | Provider read-only scopes, commit pinning, SSRF controls, no code execution | Yes before provider integration |
| Evidence/report integrity | Hashes, snapshot schema, provenance and historical stability tests | Yes |
| API compatibility | OpenAPI diff and backward compatibility tests | Yes |
| PDF/Markdown parity | Same revision, headings, diagrams and tables; rendered PDF reviewed | Yes for document release |

## 24.13 Open decisions requiring named owner approval

These are not silently decided by this document:
- Whether legacy TLS `/scans` endpoints are retained indefinitely or deprecated after migration.
- Whether attempt ledger is named `collector_executions` (recommended for DDD alignment) or renamed consistently to `discovery_job_attempts`.
- Whether PostgreSQL RLS is already deployed in the target environment and who owns tenant-context setup.
- Which OIDC provider, issuer, audience, JWKS endpoint and API-key policy are approved.
- Which registries are supported initially and whether self-hosted registries are in scope.
- Which GitHub/GitLab hosting models are supported, including self-hosted GitLab.
- Evidence retention duration, encryption/KMS ownership, legal hold and deletion policy.
- Whether report sharing is included in MVP or deferred.
- Whether vulnerability/CVE enrichment is in scope and what feed/licensing/freshness requirements apply.

---

# 25. Final independent validation record

## 25.1 What was corrected in v1.1

- Removed the unsupported claim that the audit entity/API had no prior design; DDD `audit_events` is now the authoritative contract.
- Reconciled the implemented Assessment/DiscoveryJob workflow against design-only Scan/ScanJob/CollectorExecution entities.
- Replaced the competing attempt-table proposal with the DDD `collector_executions` attempt-ledger concept.
- Clarified `Observation` and `AssessmentObservation` linkage and the need for a migration decision.
- Added explicit authentication blocker based on placeholder production token-prefix handling observed in `security.py`.
- Added tenant ownership, RLS, transaction-local context and cross-tenant negative test requirements.
- Strengthened OCI manifest/platform/digest, whiteout, link, foreign-layer, quota and isolation requirements.
- Strengthened GitHub/GitLab provider token, commit pinning, submodule/LFS, SSRF, redirect and no-execution requirements.
- Replaced API duplication with an API-diff and backward-compatibility rule.
- Clarified immutable report snapshot metadata and optional, disabled-by-default report sharing.
- Required exact Git SHA and migration/runtime evidence rather than relying on a ZIP filename/date.

## 25.2 Validation status

| Validation | Result | Notes |
|---|---|---|
| Source document reconciliation | Completed statically | Named six source documents inspected |
| ORM/service reconciliation | Completed statically | Assessment, DiscoveryJob, Scan, Observation, association and security code inspected |
| Migration reconciliation | Pending | Alembic migration chain not executed against a disposable PostgreSQL instance |
| Runtime/API tests | Pending | Not executed as part of this document-only revision |
| Mermaid syntax | Review required in renderer/CI | Diagrams updated in this revision; render all before implementation |
| Markdown/PDF parity | Must be checked on generated artifacts | Same source revision required |
| Production security verification | Blocked | No live IdP, deployed DB/RLS, secrets manager or worker sandbox inspected |

**Approval recommendation:** v1.1 is a corrected architecture proposal suitable for a formal engineering/CISO review. It is not a production-ready implementation sign-off. Authentication, tenant isolation, audit persistence, attempt ledger, migration strategy and sandbox acceptance remain blocking engineering gates.
