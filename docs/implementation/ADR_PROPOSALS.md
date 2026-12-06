# Quantum Flow PQC Platform — Architectural Decision Records (ADRs)

**Document Reference:** `docs/implementation/ADR_PROPOSALS.md`  
**Phase:** Phase 0 — Preflight and Architecture Reconciliation  
**Status:** Proposed / Under Architectural Review  
**Date:** 2026-11-18  

---

## Index of Architectural Decision Records

- [ADR-001: Canonical Multi-Source Workflow Aggregate (`Assessment`) and Deprecation of Legacy `Scan`](#adr-001-canonical-multi-source-workflow-aggregate-assessment-and-deprecation-of-legacy-scan)
- [ADR-002: Adoption of `collector_executions` as Durable Execution Attempt Ledger for `DiscoveryJob`](#adr-002-adoption-of-collector_executions-as-durable-execution-attempt-ledger-for-discoveryjob)
- [ADR-003: Adoption of Append-Only `audit_events` Domain Ledger with Immutability Constraints](#adr-003-adoption-of-append-only-audit_events-domain-ledger-with-immutability-constraints)
- [ADR-004: Cryptographic JWT/JWKS Authentication and Salted Hash API Key Verification](#adr-004-cryptographic-jwtjwks-authentication-and-salted-hash-api-key-verification)
- [ADR-005: First-Class Relational Tenant Isolation and PostgreSQL Row-Level Security (RLS)](#adr-005-first-class-relational-tenant-isolation-and-postgresql-row-level-security-rls)
- [ADR-006: Container (OCI) Image Layer Extraction Sandbox Boundary and Zero-Code-Execution Rule](#adr-006-container-oci-image-layer-extraction-sandbox-boundary-and-zero-code-execution-rule)

---

## ADR-001: Canonical Multi-Source Workflow Aggregate (`Assessment`) and Deprecation of Legacy `Scan`

### Status
Proposed

### Context
In the early prototype phase of Quantum Flow, the system implemented a single-target TLS scanner represented by the `Scan` ORM model and exposed via `/api/v1/targets/{id}/scans`. As the platform evolved into an enterprise post-quantum cryptographic discovery engine capable of ingesting network endpoints, source repositories, dependency manifests, and container images, the `Assessment` model was introduced as a higher-level aggregate.
Currently, both models exist in parallel. Observations created via network TLS scans link to `scans.id`, while multi-source observations link to `assessments.id` via the `assessment_observations` join table. This dual model introduces ambiguity, duplicates scheduling logic, and prevents consistent multi-tenant reporting.

### Decision
1. **Designate `Assessment` as Authoritative:** The `Assessment` entity is established as the sole canonical multi-source workflow aggregate for all cryptographic discovery in Quantum Flow.
2. **Deprecate Legacy `Scan`:** The `scans` table and associated endpoints (`/api/v1/scans/*`, `/api/v1/targets/{id}/scans`) are formally deprecated.
3. **Bridge Compatibility Layer:** In Phase 1 and 2, legacy scan endpoints will create an underlying single-target `Assessment` with an associated `DiscoveryJob` (collector type `network_tls`). The API will return backward-compatible response schemas while redirecting clients to `/api/v1/assessments`.
4. **Observation Provenance Harmonization:** The `observations` table will be updated to add `assessment_id UUID REFERENCES assessments(id)`. The `scan_id` foreign key will be made nullable and eventually phased out.

### Consequences
- **Positive:** Single unified state machine for all scan types; simplified reporting; consistent evidence provenance.
- **Negative:** Requires updating frontend clients and integration tests that rely on legacy `/scans` endpoints.
- **Mitigation:** Provide a deprecation window with `Sunset` HTTP response headers and automatic schema adapter translation.

---

## ADR-002: Adoption of `collector_executions` as Durable Execution Attempt Ledger for `DiscoveryJob`

### Status
Proposed

### Context
The platform dispatches units of work via the `DiscoveryJob` model. In distributed production environments, workers may experience network timeouts, container evictions, or transient failures. Currently, `DiscoveryJob` has fields `retry_count`, `max_retries`, `worker_id`, `started_at`, `completed_at`, and `error_message`. When a job retries, the worker overwrites these fields, erasing historical diagnostic data, failure timestamps, and worker IDs.
The architecture document [Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md) Section 9.1 specified a `collector_executions` attempt ledger, which has not yet been implemented in the ORM.

### Decision
1. **Implement `collector_executions` Table:** Introduce a child table `collector_executions` linked to `discovery_jobs(id)`.
2. **Append-Only Attempt History:** Every worker invocation, whether initial or a retry, inserts a new immutable record into `collector_executions` recording:
   - `id`: UUID Primary Key
   - `discovery_job_id`: UUID Foreign Key
   - `tenant_id`: UUID Foreign Key
   - `attempt_number`: Integer
   - `worker_id`: String(100)
   - `status`: String(30) (`running`, `completed`, `failed`, `timed_out`)
   - `started_at`, `completed_at`: Timestamps
   - `duration_ms`: Integer
   - `error_code`, `error_details`: Text / JSONB
   - `evidence_count`: Integer
3. **Keep `DiscoveryJob` as Operational State:** `DiscoveryJob` will maintain aggregate status (`pending`, `running`, `completed`, `failed`, `dead_letter`) and total retry counter, referencing `active_execution_id` for quick lookups.

### Consequences
- **Positive:** Complete forensic observability of worker crashes, flaky network conditions, and retry history; compliance with enterprise auditability standards.
- **Negative:** Slight increase in database write operations per job attempt.
- **Mitigation:** Compound index on `(discovery_job_id, attempt_number)` ensures high-speed lookups with negligible write overhead.

---

## ADR-003: Adoption of Append-Only `audit_events` Domain Ledger with Immutability Constraints

### Status
Proposed

### Context
Enterprise compliance frameworks (SOC 2 Type II, ISO 27001, FedRAMP) require complete, non-repudiable audit logs for all security operations, user role assignments, target creations, assessment executions, report downloads, and configuration updates. Currently, the application writes events to ephemeral standard output logs, which do not provide guaranteed database durability or cryptographic non-repudiation.
The database architecture specification defines the `audit_events` schema in Section 12.2.

### Decision
1. **Implement Authoritative `audit_events` Schema:** Create the `audit_events` table conforming strictly to Section 12.2 of [Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md).
2. **Database Immutability Constraints:**
   - Configure PostgreSQL role permissions so the application database user has only `INSERT` and `SELECT` privileges on `audit_events`.
   - Prevent `UPDATE` and `DELETE` via database triggers or table-level permissions.
3. **Audit Service Instrumentation:** Implement an asynchronous `AuditService` in the API core that intercepts API state mutations and logs actor identity, tenant context, IP address, user agent, action code, resource ID, before/after metadata, and timestamp.

### Consequences
- **Positive:** Regulatory compliance readiness, tamper-evident action recording, enhanced security posture.
- **Negative:** Storage volume growth over time.
- **Mitigation:** Implement time-based table partitioning on `occurred_at` (monthly partitions) with automated cold storage archiving.

---

## ADR-004: Cryptographic JWT/JWKS Authentication and Salted Hash API Key Verification

### Status
Proposed

### Context
The current authentication implementation in `services/api/app/core/security.py` relies on insecure substring heuristics (`qf_token_*`, `prod_valid_*`, and `qf_live_*`). Any user can forge tokens or API keys to bypass authentication and gain global administrative privileges (`SEC-001`, `SEC-002`).

### Decision
1. **Standardized Cryptographic JWT / JWKS:**
   - Validate bearer tokens using standard RS256/ES256 asymmetric cryptographic verification via `PyJWT`.
   - Fetch public keys dynamically from trusted OpenID Connect JWKS endpoints with in-memory caching and automatic key rotation.
   - Enforce standard claim verification: `exp` (expiration), `nbf` (not before), `iss` (issuer), `aud` (audience).
   - Reject the `none` algorithm and all unsigned or mismatched tokens.
2. **Hashed API Key Management:**
   - Implement `api_keys` table storing hashed secrets.
   - API keys are formatted as `qf_live_<public_id>_<secret>`. The secret is hashed using Argon2id or PBKDF2-HMAC-SHA256 prior to storage.
   - Incoming keys are looked up by `public_id` and verified using constant-time hash comparison (`secrets.compare_digest`).
   - Plaintext keys are shown to the user only once upon generation.
3. **Removal of Development Pseudo-Auth Fallbacks:**
   - Remove wildcard administrative token bypasses from development modes. For local development and automated testing, provide a mock JWKS generator or fixture that issues validly signed test tokens.

### Consequences
- **Positive:** Complete elimination of critical authentication bypass vulnerabilities; enterprise-grade identity federation.
- **Negative:** Existing development scripts and API clients using hardcoded strings will be rejected.
- **Mitigation:** Update development test suites and provide a CLI helper `python scripts/generate_dev_token.py` to mint signed local test tokens using a local mock key.

---

## ADR-005: First-Class Relational Tenant Isolation and PostgreSQL Row-Level Security (RLS)

### Status
Proposed

### Context
Multi-tenancy in Quantum Flow is currently handled through unverified HTTP headers (`X-Tenant-Id`) and JSON snapshot properties. The database lacks a `tenants` table and relational `tenant_id` foreign keys (`SEC-003`, `SEC-005`). This leaves the application vulnerable to cross-tenant data leakage if an application query omits a filter.

### Decision
1. **Relational Multi-Tenancy Baseline:**
   - Create the `tenants` table with columns `(id, slug, name, status, created_at, updated_at)`.
   - Add `tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE` to `targets`, `assessments`, `discovery_jobs`, `collector_executions`, `observations`, and `audit_events`.
   - Enforce composite uniqueness on `targets(tenant_id, hostname)`.
2. **PostgreSQL Row-Level Security (RLS):**
   - Enable RLS on all tenant-scoped tables (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`).
   - Define isolation policies:
     ```sql
     CREATE POLICY tenant_isolation_policy ON assessments
     AS RESTRICTIVE
     USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);
     ```
3. **Session-Level Context Binding:**
   - In `services/api/app/db/session.py`, establish the active tenant on each connection:
     `SET LOCAL app.current_tenant_id = :tenant_id;`
   - Superuser/platform administrator queries can bypass RLS only when explicitly running under a dedicated maintenance context.

### Consequences
- **Positive:** Defense-in-depth data isolation enforced at the database kernel level; zero risk of cross-tenant IDOR via application query omission.
- **Negative:** Requires schema migration, backfilling existing records with a default tenant ID, and managing session variables in connection pools.
- **Mitigation:** Migration 006 provides an automated migration script that creates a default tenant, backfills existing data, and enables RLS smoothly.

---

## ADR-006: Container (OCI) Image Layer Extraction Sandbox Boundary and Zero-Code-Execution Rule

### Status
Proposed

### Context
As outlined in `ENTERPRISE_REPORTING_AND_DOCKER_INNOVATION_ROADMAP.md` and user discussions with senior engineering, the platform needs to expand scanning capabilities to inspect Docker and OCI container images for post-quantum cryptographic vulnerabilities (e.g., embedded OpenSSL builds, legacy TLS certificates, dependency manifests).
Executing untrusted container images (`docker run`, entrypoints, init scripts) presents an unacceptable remote code execution (RCE) risk to the scanning infrastructure.

### Decision
1. **Strict Zero-Code-Execution Policy:**
   - The platform will NEVER execute untrusted container images, run container entrypoints, or invoke `docker run`.
   - Container scanning is performed purely via static image inspection and layer filesystem extraction.
2. **OCI Image Archive Extraction Sandbox:**
   - The worker pulls or accepts an OCI image tarball (`docker save` format or OCI image layout).
   - Image manifests (`manifest.json`) and layer tarballs (`layer.tar`) are extracted within a contained sandbox directory.
   - Decompression must use `SafeArchiveExtractor` to guard against zip-slips, directory traversals, symlink attacks, and decompression bombs.
3. **Targeted Cryptographic Inspection:**
   - Decompressed layers are inspected for:
     a) Dependency manifests (`package.json`, `requirements.txt`, `pom.xml`, `go.mod`, `Cargo.lock`).
     b) Cryptographic shared libraries (`libcrypto.so*`, `libssl.so*`) using binary header and symbol inspection.
     c) X.509 certificates and PEM files (`/etc/ssl/certs`, `/usr/local/share/ca-certificates`).
4. **Immediate Scratch Cleanup:**
   - All extracted layer filesystems must be unlinked immediately upon completion of static analysis.

### Consequences
- **Positive:** Enables comprehensive PQC assessment of containerized workloads without exposing the host to untrusted code execution.
- **Negative:** Cannot detect dynamically loaded libraries that are generated at container runtime.
- **Mitigation:** Runtime inspection belongs to live network TLS probes, which already assess the container's external endpoints. Static layer analysis provides complementary artifact-level SBOM and PQC posture.
