# Quantum Flow PQC Platform — Implementation Roadmap

**Document Reference:** `docs/implementation/IMPLEMENTATION_ROADMAP.md`  
**Phase Baseline:** Phase 0 Preflight Audit Complete  
**Current Commit Baseline:** `b4b28194b580717c04ae420564ad8dd0fdac834d`  
**Date:** 2026-11-18  

---

## 1. Roadmap Architecture and Phasing Strategy

This document details the multi-phase implementation roadmap to transition the Quantum Flow PQC platform from its current hybrid prototype state into a hardened, production-grade, multi-tenant enterprise post-quantum cryptographic discovery and compliance platform.

The implementation is structured across 6 distinct phases to ensure zero disruption to existing baseline functionality, clean additive database migrations, strict cryptographic verification, and robust multi-tenant data isolation.

```
+---------------------------------------------------------------------------------------------------+
| Phase 0: Implementation Preflight & Security Foundation Audit (Completed)                         |
+---------------------------------------------------------------------------------------------------+
                                                  |
                                                  v
+---------------------------------------------------------------------------------------------------+
| Phase 1: Security & Identity Hardening (P0 Immediate Priority)                                    |
| - Cryptographic JWT/JWKS Authentication (RS256/ES256)                                             |
| - Hashed API Key Management (Argon2id / PBKDF2)                                                   |
| - Tenant Verification & Elimination of X-Tenant-Id Impersonation                                  |
| - CORS Hardening in Production (Eliminate Wildcard with Credentials)                              |
| - Authenticate Legacy /source/upload Route                                                        |
+---------------------------------------------------------------------------------------------------+
                                                  |
                                                  v
+---------------------------------------------------------------------------------------------------+
| Phase 2: Schema Reconciliation & Migration Baseline                                              |
| - Create Tenants Table & Backfill Default Migration Tenant                                        |
| - Implement collector_executions Durable Attempt Ledger                                           |
| - Implement Immutable audit_events Domain Ledger                                                  |
| - Composite Unique Constraint on targets(tenant_id, hostname)                                     |
| - Enable PostgreSQL Row-Level Security (RLS) on all Tenant Tables                                 |
+---------------------------------------------------------------------------------------------------+
                                                  |
                                                  v
+---------------------------------------------------------------------------------------------------+
| Phase 3: Engine Convergence & Worker Lease Resilience                                             |
| - Consolidate Workflow on Canonical Assessment Aggregate                                          |
| - Deprecate Legacy /scans Endpoints with Compatibility Adapter                                    |
| - Redis-Backed Distributed Worker Leases & Heartbeat Management                                   |
| - Refactor DiscoveryJob Retries to Populate collector_executions                                  |
+---------------------------------------------------------------------------------------------------+
                                                  |
                                                  v
+---------------------------------------------------------------------------------------------------+
| Phase 4: Container (OCI) Image Scanning Engine Expansion                                          |
| - Safe OCI Layer Tarball Extraction in Sandboxed Scratch Directory                                |
| - Static Cryptographic Library & Binary Symbol Inspector (OpenSSL, BoringSSL, libcrypto)          |
| - Container Package Manifest Scanner (CycloneDX v1.6 Container SBOM)                              |
| - Strict Zero-Code-Execution Enforcement                                                          |
+---------------------------------------------------------------------------------------------------+
                                                  |
                                                  v
+---------------------------------------------------------------------------------------------------+
| Phase 5: Enterprise Reporting & UI Verification                                                   |
| - Enterprise Executive PDF & Markdown Report Generator                                            |
| - Quantum Risk Migration Timeline & Cost Modeling Charts                                          |
| - Cryptographic Bill of Materials (CBOM) CycloneDX v1.6 Export                                    |
| - End-to-End Multi-Tenant Isolation & Penetration Verification                                    |
+---------------------------------------------------------------------------------------------------+
```

---

## 2. Phase-by-Phase Execution Details

### Phase 0: Implementation Preflight & Security Foundation Audit
- **Status:** Completed
- **Deliverables:**
  - [PHASE_0_PREFLIGHT_REPORT.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/implementation/PHASE_0_PREFLIGHT_REPORT.md)
  - [SECURITY_GAP_REGISTER.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/implementation/SECURITY_GAP_REGISTER.md)
  - [ADR_PROPOSALS.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/implementation/ADR_PROPOSALS.md)
  - [IMPLEMENTATION_ROADMAP.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/implementation/IMPLEMENTATION_ROADMAP.md)
- **Key Outcome:** Baseline commit `b4b28194b580717c04ae420564ad8dd0fdac834d` audited. Architecture reconciled. 10 security findings cataloged. Zero application code modified during preflight.

---

### Phase 1: Security & Identity Hardening
- **Objective:** Eliminate all critical authentication bypass vulnerabilities, prevent arbitrary tenant impersonation, and fix production CORS misconfiguration.
- **Estimated Duration:** 2 Sprints
- **Prerequisites:** Approval of ADR-004.
- **Work Breakdown:**
  1. **Task 1.1: Cryptographic JWT & JWKS Verification**
     - Replace prefix checking in `services/api/app/core/security.py` with `PyJWT`.
     - Implement JWKS key fetcher with caching, key ID (`kid`) matching, and automated rotation.
     - Enforce RS256/ES256 signature verification, rejecting `none` algorithm and unsigned tokens.
     - Validate standard claims: `exp`, `nbf`, `iss`, `aud`, and `sub`.
  2. **Task 1.2: Hashed API Key Management**
     - Create `api_keys` schema storing hashed secrets (Argon2id or PBKDF2-HMAC-SHA256).
     - Update `verify_api_key` in `security.py` to perform constant-time hash comparisons.
     - Implement key revocation and expiration enforcement.
  3. **Task 1.3: Tenant Identity Claim Resolution**
     - Extract `tenant_id` exclusively from cryptographically signed token claims (`custom:tenant_id` or `tid`).
     - Remove untrusted extraction of `X-Tenant-Id` header for tenant switching without relational membership validation.
  4. **Task 1.4: CORS Hardening**
     - Modify `services/api/app/core/config.py` to disallow `*` wildcard when `ENVIRONMENT=production` and `allow_credentials=True`.
     - Update `.env` to specify explicit authorized origin whitelists.
     - Re-run `tests/security/test_cors_security.py` to confirm test passes.
  5. **Task 1.5: Authenticate `/api/v1/source/upload`**
     - Add `SecurityIdentity` dependency to `upload_source_archive` in `services/api/app/api/v1/endpoints/source.py`.
     - Enforce `assessments:create` permission check.
- **Verification Gate:**
  - `pytest tests/security/ -v` passes with 100% success rate (24/24 tests pass, resolving `test_cors_security.py` failure).
  - Penetration testing script confirming rejection of `prod_valid_*` and unhashed keys.

---

### Phase 2: Schema Reconciliation & Migration Baseline
- **Objective:** Implement first-class relational multi-tenancy, PostgreSQL RLS, durable execution attempt history, and immutable audit logging.
- **Estimated Duration:** 2 Sprints
- **Prerequisites:** Phase 1 complete; approval of ADR-002, ADR-003, ADR-005.
- **Work Breakdown:**
  1. **Task 2.1: Tenant Entity & Model Foreign Keys**
     - Add `Tenant` ORM model in `services/api/app/db/models/tenant.py`.
     - Create Alembic migration `006_add_tenants_and_foreign_keys.py` (parent: `5b3e9f2a1c0d`).
     - Insert default migration tenant (`00000000-0000-0000-0000-000000000001`).
     - Add `tenant_id` to `targets`, `assessments`, `discovery_jobs`, `observations`.
     - Replace global unique constraint on `targets.hostname` with composite unique constraint `(tenant_id, hostname)`.
  2. **Task 2.2: Collector Executions Attempt Ledger**
     - Add `CollectorExecution` ORM model in `services/api/app/db/models/collector_execution.py`.
     - Create Alembic migration `007_create_collector_executions.py`.
     - Define foreign keys to `discovery_jobs(id)` and `tenants(id)`.
  3. **Task 2.3: Immutable Audit Events Ledger**
     - Add `AuditEvent` ORM model in `services/api/app/db/models/audit_event.py` conforming to Section 12.2 of Database Design.
     - Create Alembic migration `008_create_audit_events.py`.
     - Configure PostgreSQL table privileges: grant only `INSERT` and `SELECT` to application role.
  4. **Task 2.4: PostgreSQL Row-Level Security (RLS)**
     - Create Alembic migration `009_enable_row_level_security.py`.
     - Enable RLS on `targets`, `assessments`, `discovery_jobs`, `collector_executions`, `observations`, and `audit_events`.
     - Create RLS policy checking `tenant_id = current_setting('app.current_tenant_id', true)::uuid`.
     - Update `get_db_session` in `services/api/app/db/session.py` to set `app.current_tenant_id` from the authenticated `SecurityIdentity`.
- **Verification Gate:**
  - Alembic migrations apply cleanly from head `5b3e9f2a1c0d` through to latest.
  - Multi-tenant integration tests verify complete data isolation across separate tenant contexts.

---

### Phase 3: Engine Convergence & Worker Lease Resilience
- **Objective:** Unify all scanning workflows under the canonical `Assessment` aggregate, formally deprecate legacy `Scan`, and introduce robust distributed worker leasing.
- **Estimated Duration:** 2 Sprints
- **Prerequisites:** Phase 2 complete; approval of ADR-001.
- **Work Breakdown:**
  1. **Task 3.1: Canonical Assessment Route Harmonization**
     - Update `/api/v1/targets/{id}/scans` to act as an adapter that creates an underlying single-target `Assessment`.
     - Add `Sunset: Sat, 01 Jan 2027 00:00:00 GMT` and `Deprecation: @1798761600` HTTP headers to legacy scan endpoints.
     - Update `Observation` model: add `assessment_id` and `collector_execution_id` foreign keys; make `scan_id` nullable.
  2. **Task 3.2: Distributed Worker Leases & Heartbeats**
     - Implement Redis-backed distributed lease manager with key expiration (`ttl = 60s`).
     - Worker processes renew lease periodically during active scans.
     - Implement automatic lease recovery / reaper service for abandoned jobs.
  3. **Task 3.3: Attempt Recording on Job Retries**
     - Refactor `DiscoveryJob` retry handler in `services/api/app/services/assessment_orchestrator.py` to insert execution attempt records into `collector_executions`.
     - Stop mutating existing job timing/error history on retry.
- **Verification Gate:**
  - `pytest tests/integration/test_assessment_orchestrator.py` and `test_assessment_concurrency.py` pass cleanly.
  - Abandoned worker jobs are automatically reaped and rescheduled without data corruption.

---

### Phase 4: Container (OCI) Image Scanning Engine Expansion
- **Objective:** Expand discovery capabilities to inspect Docker and OCI container images for post-quantum cryptographic vulnerabilities adhering strictly to zero-code-execution rules.
- **Estimated Duration:** 3 Sprints
- **Prerequisites:** Phase 3 complete; approval of ADR-006.
- **Work Breakdown:**
  1. **Task 4.1: OCI Archive Ingestion & Safe Decompression**
     - Support container image tarball uploads (`docker save` / OCI layout) via staged upload endpoints.
     - Implement `ContainerImageArchiveExtractor` leveraging `SafeArchiveExtractor` to guard against zip-slips and decompression bombs.
     - Extract layers into an isolated scratch volume.
  2. **Task 4.2: Static Cryptographic Library & Binary Inspector**
     - Traverse rootfs layers without executing any binaries.
     - Detect OpenSSL, BoringSSL, LibreSSL, and WolfSSL shared libraries (`libcrypto.so*`, `libssl.so*`).
     - Extract version strings, symbol tables, and compile-time cryptographic algorithms via ELF header parsing.
  3. **Task 4.3: Container Manifest & Certificate Scanner**
     - Scan layer file hierarchies for dependency manifests (`package.json`, `pom.xml`, `requirements.txt`).
     - Extract embedded TLS certificates (`/etc/ssl/certs`) and analyze public key algorithms (RSA key length, ECC curves).
  4. **Task 4.4: Cleanup & Lifecycle Enforcement**
     - Ensure container layer scratch directories are aggressively purged immediately upon scan termination or failure.
- **Verification Gate:**
  - Unit tests validating layer extraction against known vulnerable container images.
  - Zero Docker daemon dependencies (`dockerd`) required on the host scanner; pure static layer analysis.

---

### Phase 5: Enterprise Reporting & UI Verification
- **Objective:** Deliver enterprise-grade executive and migration reports, visual risk charts, CycloneDX v1.6 CBOM exports, and end-to-end security sign-off.
- **Estimated Duration:** 2 Sprints
- **Prerequisites:** Phase 4 complete.
- **Work Breakdown:**
  1. **Task 5.1: Enterprise PDF & Markdown Report Generator**
     - Implement executive summary report templates conforming to `ENTERPRISE_REPORTING_AND_DOCKER_INNOVATION_ROADMAP.md`.
     - Generate high-level posture summaries, migration timeline charts, and compliance matrices (NIST IR 8547, CNSA 2.0).
  2. **Task 5.2: Cryptographic Bill of Materials (CBOM) CycloneDX v1.6 Export**
     - Enhance CBOM export to include container image layer provenance and software components.
     - Cryptographically sign report snapshots using Ed25519 digital signatures.
  3. **Task 5.3: End-to-End Penetration & Multi-Tenant Audit**
     - Execute exhaustive multi-tenant isolation tests.
     - Verify complete audit trail generation in `audit_events`.
- **Verification Gate:**
  - Enterprise report snapshots pass cryptographic integrity verification.
  - Independent security review confirms closure of all items in `SECURITY_GAP_REGISTER.md`.

---

## 3. Risk Management and Rollback Strategies

| Phase | Technical Risk | Mitigation Strategy | Rollback Plan |
|---|---|---|---|
| **Phase 1** | Existing test suites or scripts fail due to strict JWT validation. | Provide mock test token minting fixture in `conftest.py` with signed test keys. | Revert security dependency commit via Git; restore staging credentials. |
| **Phase 2** | Database migration failure during backfill of `tenant_id` on large tables. | Execute migration within atomic transactional block; test migration against full database snapshot. | Alembic downgrade script (`alembic downgrade -1`) with clean foreign key drops. |
| **Phase 3** | Breaking legacy frontend clients relying on `/api/v1/targets/{id}/scans`. | Maintain backward-compatible schema adapter translating legacy calls to canonical Assessment jobs. | Re-enable direct scan executor route if adapter encounters unhandled edge cases. |
| **Phase 4** | OCI layer decompression consumes excessive disk space. | Strict uncompressed size limits (max 5 GB per image) and automated TTL scratch cleanup daemon. | Terminate container scanning worker; purge scratch volume. |
| **Phase 5** | PDF generation engine incurs high latency or memory spikes. | Offload PDF report rendering to asynchronous worker jobs with dedicated memory ceilings. | Fallback to Markdown/JSON snapshot downloads. |

---

## 4. Implementation Readiness Checklist

- [x] Baseline Git commit SHA recorded: `b4b28194b580717c04ae420564ad8dd0fdac834d`
- [x] Architecture documents reconciled against codebase
- [x] All 10 security findings catalogued in `SECURITY_GAP_REGISTER.md`
- [x] 6 Architectural Decision Records (ADRs) authored in `ADR_PROPOSALS.md`
- [x] Safe baseline unit tests executed (26/26 passed)
- [x] Security test baseline executed (23 passed, 1 CORS failure identified)
- [x] Alembic migration head verified (`5b3e9f2a1c0d`)
- [ ] Stakeholder approval of ADR-001 through ADR-006 (Pending Architectural Review)
- [ ] Phase 1 implementation kickoff
