# Quantum Flow PQC Platform — Security Gap Register

**Document Reference:** `docs/implementation/SECURITY_GAP_REGISTER.md`  
**Phase:** Phase 0 — Security Foundation Audit  
**Classification:** Internal Technical Security Register  
**Audit Baseline Commit:** `b4b28194b580717c04ae420564ad8dd0fdac834d`  
**Date:** 2026-11-18  

---

## 1. Register Overview

This document provides a comprehensive register of security gaps, architectural vulnerabilities, and configuration flaws identified during the Phase 0 preflight audit of the Quantum Flow PQC platform. Each finding is catalogued with technical root cause analysis, exploitability metrics, reproduction evidence, actionable remediations, required regression tests, and verifiable acceptance criteria.

### Summary of Findings by Severity

| Finding ID | Title | Severity | CVSS v3.1 | Affected Component | Status |
|---|---|---|---|---|---|
| **SEC-001** | Insecure Pseudo-Authentication and Prefix Matching | Critical | 9.8 | `services/api/app/core/security.py` | Open |
| **SEC-002** | Unhashed, Unauthenticated API Key Verification | Critical | 9.8 | `services/api/app/core/security.py` | Open |
| **SEC-003** | Arbitrary Tenant Impersonation via Untrusted Headers | Critical | 9.1 | `services/api/app/core/security.py` | Open |
| **SEC-004** | Wildcard CORS Configuration with Credentials Allowed in Production | Critical | 8.8 | `services/api/app/main.py`, `.env` | Open |
| **SEC-005** | Missing Relational Tenant Isolation and PostgreSQL RLS | High | 8.5 | `services/api/app/db/models/` | Open |
| **SEC-006** | Unauthenticated Legacy Source Archive Upload Route | High | 7.5 | `services/api/app/api/v1/endpoints/source.py` | Open |
| **SEC-007** | Global Hostname Unique Constraint Causing Cross-Tenant Collisions | Medium | 6.5 | `services/api/app/db/models/target.py` | Open |
| **SEC-008** | Ephemeral Discovery Job Attempt Tracking & Overwrite on Retry | Medium | 5.3 | `services/api/app/db/models/discovery_job.py` | Open |
| **SEC-009** | Missing Append-Only Audit Event Persistence | Medium | 5.3 | `services/api/app/db/models/` | Open |
| **SEC-010** | Unconstrained Staged Archive Disk Lifespan and Cleanup Failure | Low | 4.3 | `services/api/app/services/staged_upload_service.py` | Open |

---

## 2. Detailed Vulnerability Findings

### SEC-001: Insecure Pseudo-Authentication and Prefix Matching

- **Finding ID:** SEC-001
- **Severity:** Critical
- **CVSS v3.1 Score:** 9.8 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`)
- **Affected File & Function:** [security.py:79-114](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/core/security.py#L79-L114) (`get_current_identity`)
- **Technical Explanation:**
  The API authentication dependency `get_current_identity` validates bearer tokens by inspecting string prefixes rather than performing cryptographic signature verification. In development environments (`DEV_ENVIRONMENTS`), any token string starting with `qf_token_` is accepted. If the token contains `admin`, it automatically assigns `is_admin=True` and wildcard permissions `["*"]`. In production (`is_prod=True`), any token starting with `prod_valid_` is accepted without verifying cryptographic integrity, expiration (`exp`), issuer (`iss`), audience (`aud`), or validating against a JSON Web Key Set (JWKS).
  ```python
  # Vulnerable logic in services/api/app/core/security.py:
  if is_prod:
      if not token.startswith("prod_valid_"):
          raise HTTPException(status_code=401, detail="Invalid token")
      tenant_id = request.headers.get("X-Tenant-Id", "default")
      return SecurityIdentity(user_id="prod_user", tenant_id=tenant_id, ...)
  ```
  An external attacker can mint arbitrary tokens (e.g., `Bearer prod_valid_attacker`) and bypass all authentication controls.
- **Reproduction / Evidence:**
  Send an HTTP request with an arbitrary bearer token starting with `prod_valid_`:
  ```bash
  curl -i -X GET http://localhost:8000/api/v1/assessments \
    -H "Authorization: Bearer prod_valid_arbitrary_string" \
    -H "X-Tenant-Id: victim-tenant-id"
  ```
  The endpoint returns HTTP 200 OK and executes the request within the context of `victim-tenant-id`.
- **Recommended Remediation:**
  1. Replace prefix matching with standard OpenID Connect (OIDC) / OAuth 2.0 JWT validation using `PyJWT` or `authlib`.
  2. Implement JWKS caching with automated key rotation from trusted OIDC discovery endpoints (`/.well-known/openid-configuration`).
  3. Validate cryptographic signatures strictly against authorized algorithms (`RS256`, `ES256`). Disallow the `none` algorithm.
  4. Enforce mandatory claim validation for `exp`, `nbf`, `iss`, `aud`, and `sub`.
- **Required Regression Tests:**
  - `test_jwt_signature_verification_valid_key`
  - `test_jwt_signature_verification_tampered_payload_rejected`
  - `test_jwt_algorithm_none_rejected`
  - `test_jwt_expired_token_rejected`
  - `test_prefix_token_rejected_in_all_environments`
- **Acceptance Criteria:**
  - Zero prefix-based or hardcoded tokens are accepted under any environment setting.
  - An unsigned or improperly signed token returns HTTP 401 Unauthorized.

---

### SEC-002: Unhashed, Unauthenticated API Key Verification

- **Finding ID:** SEC-002
- **Severity:** Critical
- **CVSS v3.1 Score:** 9.8 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`)
- **Affected File & Function:** [security.py:126-155](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/core/security.py#L126-L155) (`verify_api_key`)
- **Technical Explanation:**
  The `verify_api_key` dependency verifies `X-API-Key` headers purely through substring heuristics:
  ```python
  # Vulnerable logic in services/api/app/core/security.py:
  if not api_key.startswith("qf_live_"):
      raise HTTPException(status_code=401, detail="Invalid API key")
  is_admin = "admin" in api_key
  ```
  The system neither hashes incoming API keys nor validates them against a database or secrets vault. Any remote caller providing `X-API-Key: qf_live_admin_bypass` receives immediate administrative authorization (`is_admin=True`, permissions `["*"]`).
- **Reproduction / Evidence:**
  Execute a request using any fabricated API key containing `admin`:
  ```bash
  curl -i -X GET http://localhost:8000/api/v1/targets \
    -H "X-API-Key: qf_live_admin_unauthorized"
  ```
  The system returns HTTP 200 OK and grants full access to system targets.
- **Recommended Remediation:**
  1. Create an `api_keys` database model containing `(id, tenant_id, key_prefix, hashed_key, permissions, expires_at, revoked_at)`.
  2. Use secure cryptographic hashing (Argon2id or PBKDF2 with SHA-256) to store API key secrets.
  3. API keys must follow the format `qf_live_<public_id>_<secret>`. The validator performs a lookup by `public_id`, verifies expiration/revocation, and executes constant-time hash verification.
- **Required Regression Tests:**
  - `test_api_key_lookup_and_hash_verification`
  - `test_revoked_api_key_rejected`
  - `test_expired_api_key_rejected`
  - `test_arbitrary_prefix_key_rejected`
- **Acceptance Criteria:**
  - API keys are verified via constant-time database hash comparison.
  - Plaintext or pattern-matched keys are rejected with HTTP 401.

---

### SEC-003: Arbitrary Tenant Impersonation via Untrusted Headers

- **Finding ID:** SEC-003
- **Severity:** Critical
- **CVSS v3.1 Score:** 9.1 (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:C/C:H/I:H/A:N`)
- **Affected File & Function:** [security.py:95-103](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/core/security.py#L95-L103) (`get_current_identity`)
- **Technical Explanation:**
  In production mode, the tenant context is derived from client-controlled headers:
  ```python
  tenant_id = request.headers.get("X-Tenant-Id", "default")
  ```
  The user's authentic identity is not verified against an authorization database to ensure they are a member of the requested tenant. An authenticated user belonging to Tenant A can supply `X-Tenant-Id: tenant-b-uuid` to read and modify resources belonging to Tenant B (Insecure Direct Object Reference / Cross-Tenant IDOR).
- **Reproduction / Evidence:**
  Send two requests with identical authentication credentials but different `X-Tenant-Id` headers:
  ```bash
  curl -i -X GET http://localhost:8000/api/v1/assessments \
    -H "Authorization: Bearer <valid_token>" \
    -H "X-Tenant-Id: tenant-alpha"

  curl -i -X GET http://localhost:8000/api/v1/assessments \
    -H "Authorization: Bearer <valid_token>" \
    -H "X-Tenant-Id: tenant-beta"
  ```
  Both requests succeed, returning isolated datasets for two completely separate tenants using the exact same user identity.
- **Recommended Remediation:**
  1. Extract `tenant_id` exclusively from cryptographically signed JWT claims (e.g., `tid` or `custom:tenant_id`).
  2. If multi-tenant switching is supported via `X-Tenant-Id`, validate the user's membership against a relational `tenant_memberships` table in PostgreSQL before establishing the session context.
  3. Reject requests if the authenticated user is not an active member of the specified tenant.
- **Required Regression Tests:**
  - `test_cross_tenant_access_rejected_when_not_member`
  - `test_tenant_extracted_from_verified_jwt_claim`
  - `test_arbitrary_x_tenant_id_header_ignored_or_rejected`
- **Acceptance Criteria:**
  - Tenant context cannot be manipulated via unverified HTTP headers.
  - Cross-tenant data access attempts return HTTP 403 Forbidden.

---

### SEC-004: Wildcard CORS Configuration with Credentials Allowed in Production

- **Finding ID:** SEC-004
- **Severity:** Critical
- **CVSS v3.1 Score:** 8.8 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:U/C:H/I:H/A:N`)
- **Affected File & Function:** [main.py:162-168](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/main.py#L162-L168) (`CORSMiddleware`), [config.py:116](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/core/config.py#L116), `.env:CORS_ORIGINS=*`
- **Technical Explanation:**
  The application environment file `.env` configures `ENVIRONMENT=production` and `CORS_ORIGINS=*`. In `main.py`, `CORSMiddleware` is configured with `allow_origins=settings.cors_origins` and `allow_credentials=True`. When a wildcard origin is combined with `allow_credentials=True`, Starlette dynamically reflects the incoming request's `Origin` header in the `Access-Control-Allow-Origin` response header.
  This allows any malicious website visited by an authenticated user to perform credentialed AJAX requests against the Quantum Flow API and exfiltrate cryptographic findings, target topology, and assessment reports.
- **Reproduction / Evidence:**
  Observed during security test execution (`pytest tests/security/test_cors_security.py`):
  ```
  FAILED tests/security/test_cors_security.py::test_cors_disallows_untrusted_origin
  AssertionError: assert 'http://malicious-site.example.com' != 'http://malicious-site.example.com'
  ```
- **Recommended Remediation:**
  1. Add validator in `config.py` that raises a startup validation error if `CORS_ORIGINS` contains `*` while `ENVIRONMENT=production`.
  2. Set strict, explicit allowed origins in production (e.g., `https://app.quantumflow.internal`).
  3. When `allow_credentials=True`, enforce that origins are validated against an explicit whitelist.
- **Required Regression Tests:**
  - `test_cors_disallows_untrusted_origin`
  - `test_config_raises_on_wildcard_cors_in_production`
- **Acceptance Criteria:**
  - Untrusted origins receive no `Access-Control-Allow-Origin` response header.
  - Startup fails if wildcard CORS is configured in production.

---

### SEC-005: Missing Relational Tenant Isolation and PostgreSQL RLS

- **Finding ID:** SEC-005
- **Severity:** High
- **CVSS v3.1 Score:** 8.5 (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:C/C:H/I:H/A:N`)
- **Affected File & Function:** [assessment.py](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/db/models/assessment.py), [discovery_job.py](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/db/models/discovery_job.py), [target.py](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/db/models/target.py), [observation.py](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/db/models/observation.py)
- **Technical Explanation:**
  The database schema currently lacks relational multi-tenancy. None of the core entities (`assessments`, `discovery_jobs`, `targets`, `observations`) possess a `tenant_id` foreign key. There is no `tenants` table. Consequently, isolation relies entirely on application-level filtering. A missing `WHERE` clause in any database query results in immediate cross-tenant data exposure. Furthermore, PostgreSQL Row-Level Security (RLS) is not enabled, leaving the database defenseless against query leakage.
- **Reproduction / Evidence:**
  Inspect Alembic migration history and model definitions. Querying `SELECT * FROM assessments` returns all assessment records across the entire platform without partition.
- **Recommended Remediation:**
  1. Create the `tenants` table.
  2. Add `tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE` to all tenant-scoped tables.
  3. Enable PostgreSQL Row-Level Security (`ALTER TABLE assessments ENABLE ROW LEVEL SECURITY`).
  4. Create RLS policies enforcing `tenant_id = current_setting('app.current_tenant_id', true)::uuid`.
  5. In `services/api/app/db/session.py`, set `app.current_tenant_id` on every acquired database connection.
- **Required Regression Tests:**
  - `test_postgres_rls_blocks_query_without_tenant_context`
  - `test_cross_tenant_sql_query_returns_empty`
- **Acceptance Criteria:**
  - Direct database queries cannot read rows belonging to other tenants.
  - Every tenant-scoped entity carries a valid foreign key to `tenants`.

---

### SEC-006: Unauthenticated Legacy Source Archive Upload Route

- **Finding ID:** SEC-006
- **Severity:** High
- **CVSS v3.1 Score:** 7.5 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:H/A:N`)
- **Affected File & Function:** [source.py:27-56](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/api/v1/endpoints/source.py#L27-L56) (`upload_source_archive`)
- **Technical Explanation:**
  The route `POST /api/v1/source/upload` accepts `.zip` and `.tar.gz` archive uploads and extracts them into temporary directories on the server. Unlike `POST /api/v1/assessments/stage-upload`, which requires `SecurityIdentity` dependency injection, the `/source/upload` endpoint lacks any authentication or authorization dependencies:
  ```python
  # In services/api/app/api/v1/endpoints/source.py:
  @router.post("/upload")
  async def upload_source_archive(
      file: UploadFile = File(...),
      db: AsyncSession = Depends(get_db_session),
  ) -> dict[str, Any]:
  ```
  Any anonymous internet actor can upload arbitrary archives, consuming server disk space and initiating unauthenticated cryptographic scans.
- **Reproduction / Evidence:**
  Send an unauthenticated POST request to `/api/v1/source/upload`:
  ```bash
  curl -i -X POST http://localhost:8000/api/v1/source/upload \
    -F "file=@test_archive.zip"
  ```
  The endpoint accepts the file and returns HTTP 200 without requiring credentials.
- **Recommended Remediation:**
  1. Add `current_user: SecurityIdentity = Depends(get_current_identity)` to `upload_source_archive`.
  2. Enforce `permissions=["assessments:create"]`.
  3. Deprecate `/api/v1/source/upload` in favor of the canonical `/api/v1/assessments/stage-upload` workflow.
- **Required Regression Tests:**
  - `test_source_upload_unauthenticated_returns_401`
  - `test_source_upload_without_permission_returns_403`
- **Acceptance Criteria:**
  - Anonymous requests to `/api/v1/source/upload` are rejected with HTTP 401.

---

### SEC-007: Global Hostname Unique Constraint Causing Cross-Tenant Collisions

- **Finding ID:** SEC-007
- **Severity:** Medium
- **CVSS v3.1 Score:** 6.5 (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:L/I:L/A:L`)
- **Affected File & Function:** [target.py:29](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/db/models/target.py#L29) (`Target.hostname`)
- **Technical Explanation:**
  The `Target` model enforces a global unique constraint on `hostname`:
  ```python
  hostname: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
  ```
  If Tenant A registers a target (e.g., `api.example.com`), Tenant B is prevented from registering the same hostname. This facilitates target enumeration and allows malicious tenants to pre-register common hostnames, creating a denial-of-service condition for other organizations.
- **Reproduction / Evidence:**
  Tenant 1 creates target `api.enterprise.com`. Tenant 2 attempts to create the same target `api.enterprise.com`. Tenant 2 receives a database uniqueness violation error (HTTP 409 Conflict), leaking that another tenant is already assessing that domain.
- **Recommended Remediation:**
  1. Drop the unique constraint on `hostname`.
  2. Add composite unique constraint `UniqueConstraint("tenant_id", "hostname", name="uq_target_tenant_hostname")`.
- **Required Regression Tests:**
  - `test_multiple_tenants_can_register_identical_hostname`
  - `test_single_tenant_cannot_register_duplicate_hostname`
- **Acceptance Criteria:**
  - Different tenants can independently register identical hostnames.
  - Hostname registration errors do not reveal third-party tenant activities.

---

### SEC-008: Ephemeral Discovery Job Attempt Tracking & Overwrite on Retry

- **Finding ID:** SEC-008
- **Severity:** Medium
- **CVSS v3.1 Score:** 5.3 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:L/A:L`)
- **Affected File & Function:** [discovery_job.py:46-52](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/db/models/discovery_job.py#L46-L52) (`DiscoveryJob`)
- **Technical Explanation:**
  The `DiscoveryJob` model stores execution metadata directly on the job record (`worker_id`, `started_at`, `completed_at`, `error_message`, `retry_count`). When a job fails and is retried, the worker overwrites these fields. Diagnostic logs, failure timestamps, and previous worker IDs are permanently lost. In high-concurrency environments, this prevents post-incident forensic analysis and root-cause determination for distributed worker crashes.
- **Reproduction / Evidence:**
  Inspect `DiscoveryJob` updates during retries in `assessment_orchestrator.py`. The previous error message is overwritten by subsequent execution results.
- **Recommended Remediation:**
  1. Implement `collector_executions` table as an append-only attempt ledger (ADR-002).
  2. Each attempt creates a new `collector_executions` record linking `discovery_job_id`, `attempt_number`, `worker_id`, `error_details`, and timing.
- **Required Regression Tests:**
  - `test_discovery_job_retry_preserves_previous_execution_record`
- **Acceptance Criteria:**
  - Retrying a job preserves complete historical execution records for all attempts.

---

### SEC-009: Missing Append-Only Audit Event Persistence

- **Finding ID:** SEC-009
- **Severity:** Medium
- **CVSS v3.1 Score:** 5.3 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:L/A:L`)
- **Affected File & Function:** Entire API layer (`services/api/app/api/v1/endpoints/`)
- **Technical Explanation:**
  The architecture specification ([Database_Design_v1.0.md](file:///d:/Desktop/quantum-flow-pqc-platform/docs/03-database/Database_Design_v1.0.md) Section 12.2) mandates an append-only `audit_events` ledger for compliance, forensic accountability, and regulatory reporting (SOC 2, ISO 27001). Currently, state modifications (target creation, assessment initiation, report generation) are only emitted to standard stdout/stderr logs. Logs can be lost, rotated out, or suppressed, leaving no immutable database record of administrative actions.
- **Reproduction / Evidence:**
  Perform an assessment execution. Inspect the database. No records exist tracking which user initiated the action, their source IP, or the target scope.
- **Recommended Remediation:**
  1. Implement `audit_events` ORM model and database migration (ADR-003).
  2. Implement an asynchronous `AuditService` that logs events on all critical API actions.
  3. Grant only `INSERT` and `SELECT` permissions on `audit_events` to the application database user.
- **Required Regression Tests:**
  - `test_audit_event_logged_on_assessment_create`
  - `test_audit_event_logged_on_report_export`
  - `test_audit_events_immutable_against_update_and_delete`
- **Acceptance Criteria:**
  - Every state mutation generates an immutable `audit_events` record.

---

### SEC-010: Unconstrained Staged Archive Disk Lifespan and Cleanup Failure

- **Finding ID:** SEC-010
- **Severity:** Low
- **CVSS v3.1 Score:** 4.3 (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:N/I:N/A:L`)
- **Affected File & Function:** [staged_upload_service.py](file:///d:/Desktop/quantum-flow-pqc-platform/services/api/app/services/staged_upload_service.py)
- **Technical Explanation:**
  When a user uploads a `.zip` or `.tar.gz` archive for scanning, files are extracted to a local scratch directory (`staged_uploads/<assessment_id>`). If the extraction or subsequent AST analysis terminates abnormally (e.g., worker container OOM kill, unhandled exception), the temporary files remain on disk indefinitely. Repeated failed uploads can exhaust server disk space.
- **Reproduction / Evidence:**
  Induce a syntax parsing failure during archive scanning. Observe that temporary directory cleanup logic in `finally` blocks may not execute if the process is terminated abruptly via SIGKILL.
- **Recommended Remediation:**
  1. Implement an automated periodic cleanup task (cron/worker) that removes staged directories older than 2 hours.
  2. Implement per-tenant scratch storage quotas.
- **Required Regression Tests:**
  - `test_staged_upload_cleanup_on_failure`
  - `test_stale_upload_directory_purged_by_lifecycle_task`
- **Acceptance Criteria:**
  - Orphaned scratch directories older than the retention threshold are automatically deleted.
