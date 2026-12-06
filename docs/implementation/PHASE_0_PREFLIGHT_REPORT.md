# Quantum Flow PQC Platform — Phase 0: Implementation Preflight and Security Foundation Audit Report

**Document Reference:** `docs/implementation/PHASE_0_PREFLIGHT_REPORT.md`  
**Execution Phase:** Phase 0 — Preflight, Architecture Reconciliation, and Security Baseline Audit  
**Author:** Principal Software Architect, Senior Backend Engineer, Application Security Engineer  
**Audit Date:** 2026-11-18  
**Baseline Git Commit SHA:** `b4b28194b580717c04ae420564ad8dd0fdac834d`  
**Active Branch:** `main`  
**Current Alembic Migration Head:** `5b3e9f2a1c0d`  

---

## 1. Executive Summary

This report establishes the Phase 0 preflight baseline and security foundation audit for the Quantum Flow Post-Quantum Cryptography (PQC) assessment platform. The objective of this phase is to evaluate the existing codebase, ORM schemas, database migrations, security controls, and API routers against the approved architectural documentation and the proposed expansion roadmap defined in [Scanner_Expansion_Architecture_v1.1.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/Scanner_Expansion_Architecture_v1.1.md).

The codebase exhibits a strong domain-driven architecture for cryptographic assessment, risk calculation, and staged archive processing. However, a critical divergence exists between the architectural specifications and the actual implementation:
1. **Security Vulnerabilities in Authentication and Tenant Isolation:** The API security layer relies on pseudo-authentication strings (`qf_token_*`, `prod_valid_*`, and unhashed API keys `qf_live_*`) rather than cryptographic signature verification (RS256/ES256), JWKS token validation, or hashed database credential lookups. Untrusted client headers (`X-Tenant-Id`) dictate tenant tenancy, allowing arbitrary tenant impersonation. Furthermore, CORS configuration in `.env` sets `CORS_ORIGINS=*` with `allow_credentials=True`, failing origin validation.
2. **Missing Relational Multi-Tenancy:** While the database specification mandates a first-class `tenants` table with PostgreSQL Row-Level Security (RLS) across all entities, the current database models lack a `tenants` table and relational `tenant_id` columns on `assessments`, `discovery_jobs`, `targets`, and `observations`.
3. **Execution Attempt Tracking Gap:** The architecture defines a durable attempt ledger (`collector_executions`), but the current database model overwrites worker attempt metadata on `discovery_jobs` during retries.
4. **Dual Workflow Coexistence:** Legacy single-target TLS `scans` coexist with the multi-source `assessments` aggregate, necessitating a phased deprecation path.
5. **Missing Audit Persistence:** The append-only `audit_events` domain model specified in [Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md) is not yet implemented in ORM models or database migrations.

No application code or database mutations were made during Phase 0. All recommendations, security gap analyses, architectural reconciliations, and ADRs are documented herein for review and sign-off prior to Phase 1 implementation.

---

## 2. Baseline Environment and Audit Artifacts

### 2.1 Git Repository State
- **Baseline Commit SHA:** `b4b28194b580717c04ae420564ad8dd0fdac834d`
- **Commit Subject:** `docs: add enterprise reporting upgrade and docker innovation roadmap`
- **Active Branch:** `main`
- **Working Tree Cleanliness:** Clean working tree with untracked proposed architectural document `docs/Scanner_Expansion_Architecture_v1.1.md`.

### 2.2 Reconciled Architectural Baseline Documents
The following authoritative documents were inspected and cross-referenced:
- [Scanner_Expansion_Architecture_v1.1.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/Scanner_Expansion_Architecture_v1.1.md)
- [SAD_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/02-technical-architecture/SAD_v1.0.md)
- [TRD_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/02-technical-architecture/TRD_v1.0.md)
- [Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md)
- [API_Specification_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/04-api/API_Specification_v1.0.md)
- [Threat_Model_Security_Architecture_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/07-security/Threat_Model_Security_Architecture_v1.0.md)
- [Implementation_Blueprint_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/02-technical-architecture/Implementation_Blueprint_v1.0.md)

### 2.3 Inspected Implementation Source Files
- Security & Auth: `services/api/app/core/security.py`, `services/api/app/core/config.py`, `services/api/app/main.py`
- Database Models:
  - `services/api/app/db/models/assessment.py`
  - `services/api/app/db/models/discovery_job.py`
  - `services/api/app/db/models/scan.py`
  - `services/api/app/db/models/target.py`
  - `services/api/app/db/models/observation.py`
  - `services/api/app/db/models/assessment_observation.py`
- API Routers:
  - `services/api/app/api/v1/endpoints/assessments.py`
  - `services/api/app/api/v1/endpoints/jobs.py`
  - `services/api/app/api/v1/endpoints/scans.py`
  - `services/api/app/api/v1/endpoints/targets.py`
  - `services/api/app/api/v1/endpoints/source.py`
  - `services/api/app/api/v1/endpoints/observations.py`
  - `services/api/app/api/v1/endpoints/risk.py`
  - `services/api/app/api/v1/endpoints/health.py`
- Alembic Migrations (`migrations/versions/`):
  - `c1a2b3d4e5f6_initial_core_schema.py` (Base targets and scans)
  - `f2c4b6d8e0a2_add_observations_and_evidence.py`
  - `a1b2c3d4e5f6_add_discovery_jobs.py`
  - `e7f8a9b0c1d2_add_assessments_schema.py`
  - `5b3e9f2a1c0d_add_assessment_observations.py` (Current Head)

---

## 3. Architecture Reconciliation Matrix

| Architecture Requirement | Existing Implementation | Gap Description | Proposed Action | Risk Level |
|---|---|---|---|---|
| **Assessment Lifecycle & State Machine** | `Assessment` model tracks states: `draft`, `discovery_queued`, `in_progress`, `analyzing`, `completed`, `failed`, `cancelled`. Service handles atomic transitions. | Implementation matches state transition requirements, but transitions lack actor attribution in audit trail. | Retain `Assessment` as authoritative multi-source workflow aggregate; inject `audit_events` logging on all state transitions (ADR-001, ADR-003). | Low |
| **DiscoveryJob Execution & Attempts** | `DiscoveryJob` model has `retry_count`, `max_retries`, `worker_id`, `started_at`, `completed_at`, `error_message`. Retrying mutates existing record. | Overwrites previous attempt execution timing, worker ID, and diagnostic errors. No durable history of failures. | Introduce `collector_executions` table as child entity to `discovery_jobs` to preserve complete attempt ledger (ADR-002). | Medium |
| **Legacy Scan vs Canonical Assessment** | `Scan` model exists with `/targets/{id}/scans` endpoint. `Assessment` exists with `/assessments` endpoint. | Dual scan abstraction creates confusion regarding source-of-truth for multi-target or hybrid source discovery. | Formally deprecate `Scan` and legacy endpoints. Map single TLS scans into ephemeral single-job `Assessment` workflows (ADR-001). | Medium |
| **Observation Provenance & Relationships** | `Observation` has direct FK to `scans.id`. Mapped to `Assessment` through `AssessmentObservation` join table. | Observations created via staged upload or non-scan collectors still reference dummy/null `scan_id`. | Add optional `assessment_id` and `collector_execution_id` FK to `Observation`; phase out mandatory `scan_id` (ADR-001). | High |
| **Collector Executions Domain Ledger** | Documented in [Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md) Section 9.1. | Missing ORM model and database migration. | Implement `CollectorExecution` ORM model and Alembic migration linked to `discovery_jobs` (ADR-002). | Medium |
| **Audit Events Domain Ledger** | Documented in [Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md) Section 12.2. | Missing ORM model and database migration. Audit records are currently lost or emitted only to standard logs. | Implement `AuditEvent` ORM model and append-only database table with database-level insert-only grants (ADR-003). | High |
| **Tenant Ownership & PostgreSQL RLS** | Tenant identifier is passed as string in JSON payload or resolved via `X-Tenant-Id` header. | No `tenants` table. No `tenant_id` columns on core relational tables (`assessments`, `discovery_jobs`, `targets`, `observations`). No RLS policies active. | Create `tenants` table, add `tenant_id` foreign keys to all tenant-scoped tables, and configure PostgreSQL RLS policies (ADR-005). | Critical |
| **Cryptographic Authentication** | `security.py` checks string prefixes (`qf_token_*`, `prod_valid_*`, `qf_live_*`). | Pseudo-authentication lacks digital signature verification (RS256/ES256), JWKS token validation, expiry checks, and secure API key hashing. | Implement JWT verification using PyJWT/JWKS with issuer, audience, and expiration verification. Implement PBKDF2/Argon2 API key hashing (ADR-004). | Critical |
| **Report Snapshot Integrity** | `AssessmentReportService` generates JSON snapshot, computes SHA-256 hash, and verifies integrity. | Integrity verification is implemented, but snapshot storage is local disk without cryptographic signing or remote object storage segregation. | Maintain SHA-256 hash validation; add Ed25519 digital signature of report snapshots and S3/MinIO bucket tenant partitioning. | Medium |
| **Source Archive Ingestion Sandbox** | `SafeArchiveExtractor` validates zip/tar slip, decompresses in temporary sandbox directory, checks size and file limits. | Core archive extractor is secure against path traversal and zip bombs, but staged directory cleanup is dependent on successful processing. | Add robust retry/error cleanup handlers and disk quota limits on staged upload scratch volumes. | Medium |
| **Container (OCI) Layer Scanning** | Documented in `ENTERPRISE_REPORTING_AND_DOCKER_INNOVATION_ROADMAP.md` and `Scanner_Expansion_Architecture_v1.1.md`. | Engine currently supports network TLS, source code AST, and dependency manifests, but does not parse OCI image tarballs or rootfs layers. | Add container layer extraction collector adhering to strict zero-code-execution sandbox rules (ADR-006). | High |
| **Alembic Migration History** | 5 migrations present in `migrations/versions/`. Head is `5b3e9f2a1c0d`. | Migrations are sequential and valid, but lack tenant constraints, RLS enablement, and attempt/audit tables. | Maintain `5b3e9f2a1c0d` as parent migration. Add discrete additive migrations for tenants, audit, and execution ledgers. | High |

---

## 4. Security Findings Summary

Detailed vulnerability disclosures, exploitability analyses, reproductions, and remediations are documented in [SECURITY_GAP_REGISTER.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/implementation/SECURITY_GAP_REGISTER.md). The findings are summarized below:

- **SEC-001 (Critical): Insecure Pseudo-Authentication and Prefix Matching.**  
  *Location:* `services/api/app/core/security.py:get_current_identity`  
  *Description:* Bearer token authentication accepts arbitrary strings beginning with `qf_token_` or `prod_valid_`. Any client can fabricate tokens and obtain tenant administrative privileges without cryptographic verification.
- **SEC-002 (Critical): Plaintext and Pattern-Based API Key Verification.**  
  *Location:* `services/api/app/core/security.py:verify_api_key`  
  *Description:* API keys are validated simply by checking if they begin with `qf_live_`. If the string contains `admin`, full administrative permissions (`*`) are granted without database lookup or cryptographic hashing.
- **SEC-003 (Critical): Arbitrary Tenant Impersonation via Client Headers.**  
  *Location:* `services/api/app/core/security.py:get_current_identity`  
  *Description:* In production mode, the service extracts `X-Tenant-Id` directly from client request headers without validating tenant membership or cryptographic claims.
- **SEC-004 (Critical): Permissive CORS Wildcard with Credentials in Production.**  
  *Location:* `services/api/app/main.py:162`, `.env:CORS_ORIGINS=*`  
  *Description:* The production configuration permits `CORS_ORIGINS=*` with `allow_credentials=True`. Starlette reflects arbitrary origins back in `Access-Control-Allow-Origin`, allowing cross-origin credential theft.
- **SEC-005 (High): Missing Relational Tenant Isolation and PostgreSQL RLS.**  
  *Location:* `services/api/app/db/models/`  
  *Description:* `assessments`, `discovery_jobs`, `targets`, and `observations` lack `tenant_id` foreign keys and PostgreSQL Row-Level Security policies.
- **SEC-006 (High): Unauthenticated Legacy Source Upload Endpoint.**  
  *Location:* `services/api/app/api/v1/endpoints/source.py:upload_source_archive`  
  *Description:* The `/api/v1/source/upload` endpoint lacks authentication dependencies, allowing unauthenticated file uploads to the server disk.
- **SEC-007 (Medium): Global Unique Constraint on Target Hostname Causing Cross-Tenant Collisions.**  
  *Location:* `services/api/app/db/models/target.py:Target.hostname`  
  *Description:* Hostname uniqueness is enforced globally rather than per tenant `(tenant_id, hostname)`, enabling cross-tenant denial-of-service and target enumeration.
- **SEC-008 (Medium): Destructive Overwrite of Discovery Job Retries.**  
  *Location:* `services/api/app/db/models/discovery_job.py:DiscoveryJob`  
  *Description:* Retrying a job mutates the single record, destroying previous worker execution IDs, timings, and error diagnostics.
- **SEC-009 (Medium): Missing Append-Only Audit Event Persistence.**  
  *Location:* `services/api/app/api/v1/endpoints/`  
  *Description:* State mutations and cryptographic findings lack an immutable database audit log.
- **SEC-010 (Low): Staged Upload Storage Directory Exhaustion Risk.**  
  *Location:* `services/api/app/services/staged_upload_service.py`  
  *Description:* Decompression scratch directories remain on disk if a worker process crashes prior to cleanup.

---

## 5. Database and ORM Reconciliation Plan

### 5.1 Schema Differences
1. **Tenants:** No `tenants` table exists.
   *Resolution:* Add `tenants` table with columns `(id, slug, name, status, created_at, updated_at)`.
2. **Tenant Scoping:** `assessments`, `discovery_jobs`, `targets`, `observations`, and `cryptographic_assets` must contain `tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE`.
3. **Execution Attempt Ledger:**
   *Resolution:* Create `collector_executions` table with:
   - `id`: UUID Primary Key
   - `discovery_job_id`: UUID Foreign Key to `discovery_jobs(id)`
   - `tenant_id`: UUID Foreign Key to `tenants(id)`
   - `attempt_number`: Integer
   - `worker_id`: String(100)
   - `status`: String(30) (`running`, `completed`, `failed`, `timed_out`)
   - `started_at`, `completed_at`: Timestamps
   - `error_details`: JSONB
   - `created_at`: Timestamp
4. **Authoritative Audit Events:**
   *Resolution:* Create `audit_events` table conforming to [Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md) Section 12.2:
   - `id`: UUID Primary Key
   - `tenant_id`: UUID Foreign Key (nullable for platform-level actions)
   - `actor_user_id`: UUID (nullable)
   - `actor_type`: String(30) (`user`, `system`, `service`)
   - `action`: String(120)
   - `resource_type`: String(80)
   - `resource_id`: UUID
   - `result`: String(20) (`success`, `denied`, `failure`)
   - `request_id`: String(120)
   - `source_ip`: INET
   - `user_agent`: Text
   - `event_data`: JSONB
   - `occurred_at`: Timestamp
   - `created_at`: Timestamp
5. **Observation Provenance:**
   *Resolution:* Update `Observation` ORM model to make `scan_id` nullable and add `assessment_id` and `collector_execution_id` foreign keys.

### 5.2 Migration Strategy and Backfill
- **Current Head:** `5b3e9f2a1c0d` (`migrations/versions/5b3e9f2a1c0d_add_assessment_observations.py`).
- **Migration Sequence:**
  1. Migration `006_create_tenants_and_add_tenant_fk`:
     - Creates `tenants` table.
     - Inserts a default migration tenant (`00000000-0000-0000-0000-000000000001`, `default-tenant`).
     - Adds nullable `tenant_id` to `targets`, `scans`, `assessments`, `discovery_jobs`, `observations`.
     - Backfills all existing records with the default tenant UUID.
     - Alters `tenant_id` to `NOT NULL`.
     - Replaces unique constraint on `targets.hostname` with composite unique constraint `(tenant_id, hostname)`.
  2. Migration `007_create_collector_executions`:
     - Creates `collector_executions` table with foreign keys and compound indexes.
  3. Migration `008_create_audit_events`:
     - Creates `audit_events` table with compound indexes `(tenant_id, occurred_at DESC)` and `(action, occurred_at DESC)`.
  4. Migration `009_enable_row_level_security`:
     - Enables PostgreSQL RLS on all tenant-scoped tables.
     - Creates tenant isolation policy: `USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid)`.

---

## 6. Test Baseline Audit

During Phase 0, test execution was conducted in the active repository environment.

### 6.1 Unit Test Execution
- **Command:** `python -m pytest tests/unit/test_config.py tests/unit/test_hostname_validation.py tests/unit/test_safe_archive.py tests/unit/test_cyclonedx_schema.py -v`
- **Results:**
  ```
  tests\unit\test_config.py .....                                          [ 19%]
  tests\unit\test_hostname_validation.py ..........                        [ 57%]
  tests\unit\test_safe_archive.py ........                                 [ 88%]
  tests\unit\test_cyclonedx_schema.py ...                                  [100%]
  ============================= 26 passed in 1.90s ==============================
  ```
- **Conclusion:** Core configuration parsing, hostname SSRF validation, safe zip/tar containment, and CycloneDX schema models pass all tests.

### 6.2 Security Test Execution
- **Command:** `python -m pytest tests/security/ -v`
- **Results:**
  ```
  tests\security\test_assessment_api_security.py ....                      [ 16%]
  tests\security\test_cors_security.py .F                                  [ 25%]
  tests\security\test_scanner_safety.py ......                             [ 50%]
  tests\security\test_ssrf_resolver.py ............                        [100%]
  =========================== short test summary info ===========================
  FAILED tests/security/test_cors_security.py::test_cors_disallows_untrusted_origin
  ======================== 1 failed, 23 passed in 8.64s =========================
  ```
- **Failure Analysis:** `test_cors_disallows_untrusted_origin` failed due to `CORS_ORIGINS=*` in `.env`. When CORS wildcard is coupled with credentials, Starlette reflects untrusted origins. This reproduces the `SEC-004` finding.

### 6.3 Environment Limitations
- Python 3.14 on Windows host.
- Integration tests requiring live PostgreSQL and Redis connections (`test_migration_safety.py`, `test_assessment_orchestrator.py`) require a configured local test database service with asyncpg drivers.

---

## 7. Blockers and Implementation Sequence

### 7.1 Identified Blockers
1. **Unresolved Identity Model:** Phase 1 implementation cannot proceed until the cryptographic JWT/JWKS and API key specification in ADR-004 is approved.
2. **Tenant ID Foreign Key Dependency:** Multi-tenant RLS requires the `tenants` table to exist before child table migrations can execute.

### 7.2 Recommended Implementation Sequence
1. **Phase 1: Security and Identity Hardening**
   - Implement cryptographically signed JWT validation with RS256/ES256 and JWKS rotation support.
   - Implement database-backed, hashed API key verification.
   - Enforce tenant membership validation from verified claims, rejecting unauthenticated `X-Tenant-Id` headers.
   - Correct CORS configuration to disallow wildcards when credentials are enabled.
   - Secure `/api/v1/source/upload` with RBAC dependency.
2. **Phase 2: Schema Reconciliation and Data Integrity**
   - Apply additive migrations for `tenants`, `collector_executions`, and `audit_events`.
   - Add `tenant_id` foreign keys and configure PostgreSQL RLS.
   - Update `DiscoveryJob` retry handler to persist attempt records into `collector_executions`.
   - Instrument state transitions and sensitive operations with `audit_events`.
3. **Phase 3: Worker Lease Resilience and Engine Convergence**
   - Formalize worker leasing and heartbeat renewal using Redis.
   - Route all scan invocations through canonical `Assessment` workflow aggregate.
   - Deprecate `/api/v1/targets/{id}/scans` in favor of `/api/v1/assessments`.
4. **Phase 4: Container (OCI) Layer Scanning Expansion**
   - Implement safe OCI layer extraction sandbox.
   - Implement container SBOM and cryptographic manifest scanner.
5. **Phase 5: Enterprise Reporting and UI Verification**
   - Deliver enterprise executive and migration report generators.
   - Verify complete end-to-end multi-tenant isolation.
