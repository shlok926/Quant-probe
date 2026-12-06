"""Quantum Flow Technologies — Comprehensive Authentication & Authorization Security Tests.

Validates:
- Cryptographic JWT signature verification (RS256/HS256)
- Disallowed algorithm rejection (including alg=none)
- Temporal claims enforcement (exp, nbf, iat)
- Issuer and audience claims verification
- Cross-tenant IDOR protection via X-Tenant-Id
- Elimination of predictable prefix and development wildcard fallbacks
- Full API route security coverage (fail-closed 401 on protected endpoints)
- Constant-time API key cryptographic hash verification
"""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from services.api.app.core.config import Settings, settings
from services.api.app.core.security import (
    SecurityIdentity,
    create_access_token,
    decode_and_verify_token,
    verify_api_key_credential,
)


class TestJWTTokenVerification:
    """Validate cryptographic JWT signature verification and claims validation."""

    def test_valid_signed_token_accepted(self) -> None:
        """A properly signed token with valid temporal claims is accepted."""
        token = create_access_token(
            user_id="analyst-user",
            tenant_id="tenant-123",
            roles=["operator"],
            permissions=["assessment:read"],
        )
        payload = decode_and_verify_token(token)
        assert payload["sub"] == "analyst-user"
        assert payload["tenant_id"] == "tenant-123"
        assert payload["roles"] == ["operator"]
        assert payload["permissions"] == ["assessment:read"]
        assert payload["is_admin"] is False

    def test_missing_or_empty_token_rejected(self) -> None:
        """Empty or whitespace-only token string is rejected with 401."""
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token("   ")
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_malformed_token_rejected(self) -> None:
        """Arbitrary unparseable string is rejected with 401."""
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token("not.a.valid.jwt.structure")
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_expired_token_rejected(self) -> None:
        """Token with exp in the past is strictly rejected."""
        past_token = create_access_token(
            user_id="expired-user",
            tenant_id="tenant-123",
            expires_delta=timedelta(seconds=-10),
        )
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(past_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]
        assert "expired" in str(exc_info.value.detail).lower()  # type: ignore[attr-defined]

    def test_incorrect_signature_rejected(self) -> None:
        """Token signed with an untrusted alien key is rejected."""
        alien_key = "alien-untrusted-key-that-does-not-match-settings-32b"
        forged_token = create_access_token(
            user_id="attacker",
            tenant_id="tenant-victim",
            secret_key=alien_key,
        )
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(forged_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]
        assert "signature" in str(exc_info.value.detail).lower()  # type: ignore[attr-defined]

    def test_none_algorithm_rejected(self) -> None:
        """Tokens with alg=none are rejected without evaluating signature."""
        now = datetime.now(UTC)
        payload = {
            "sub": "attacker",
            "tenant_id": "tenant-victim",
            "is_admin": True,
            "exp": now + timedelta(hours=1),
            "iat": now,
            "nbf": now,
        }
        # Craft an unsigned token with alg='none'
        unsigned_token = jwt.encode(payload, key="", algorithm="none")
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(unsigned_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]
        assert "disallowed" in str(exc_info.value.detail).lower()  # type: ignore[attr-defined]

    def test_disallowed_algorithm_rejected(self) -> None:
        """Tokens signed with algorithms not in jwt_allowed_algorithms are rejected."""
        now = datetime.now(UTC)
        payload = {
            "sub": "attacker",
            "tenant_id": "tenant-1",
            "exp": now + timedelta(hours=1),
            "iat": now,
            "nbf": now,
        }
        # Encode with HS384 which is not in default allowed [HS256, RS256, ES256]
        hs384_token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS384")
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(hs384_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_wrong_issuer_rejected(self) -> None:
        """Tokens from an untrusted issuer are rejected."""
        token = create_access_token(
            user_id="user1",
            tenant_id="tenant-1",
            issuer="untrusted-identity-provider",
        )
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]
        assert "issuer" in str(exc_info.value.detail).lower()  # type: ignore[attr-defined]

    def test_wrong_audience_rejected(self) -> None:
        """Tokens meant for a different audience are rejected."""
        token = create_access_token(
            user_id="user1",
            tenant_id="tenant-1",
            audience="foreign-backend-service",
        )
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]
        assert "audience" in str(exc_info.value.detail).lower()  # type: ignore[attr-defined]

    def test_immature_token_nbf_future_rejected(self) -> None:
        """Token with not-before claim in the future is rejected."""
        now = datetime.now(UTC)
        payload = {
            "sub": "user-future",
            "tenant_id": "tenant-1",
            "exp": now + timedelta(hours=2),
            "nbf": now + timedelta(hours=1),
            "iat": now,
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        }
        future_token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(future_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]
        assert "not yet active" in str(exc_info.value.detail).lower()  # type: ignore[attr-defined]

    def test_missing_sub_claim_rejected(self) -> None:
        """Token missing subject claim is rejected."""
        now = datetime.now(UTC)
        payload = {
            "tenant_id": "tenant-1",
            "exp": now + timedelta(hours=1),
            "iat": now,
            "nbf": now,
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        }
        no_sub_token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(no_sub_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_empty_sub_claim_rejected(self) -> None:
        """Token with empty whitespace subject claim is rejected."""
        now = datetime.now(UTC)
        payload = {
            "sub": "   ",
            "tenant_id": "tenant-1",
            "exp": now + timedelta(hours=1),
            "iat": now,
            "nbf": now,
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        }
        blank_sub_token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(blank_sub_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_modified_payload_tampering_rejected(self) -> None:
        """Altering a signed token's payload byte invalidates cryptographic signature."""
        token = create_access_token(
            user_id="user1",
            tenant_id="tenant-1",
            is_admin=False,
        )
        parts = token.split(".")
        # Tamper with the middle payload segment
        tampered_token = f"{parts[0]}.{parts[1][:-2]}AA.{parts[2]}"
        with pytest.raises(Exception) as exc_info:
            decode_and_verify_token(tampered_token)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_predictable_prefix_tokens_rejected(self) -> None:
        """Legacy prefix strings (qf_token_*, prod_valid_*) are rejected as invalid tokens."""
        forged_tokens = [
            "qf_token_tenant-victim_admin-user",
            "qf_token_default-tenant_service-account",
            "prod_valid_token_bypass",
            "prod_valid_anything",
        ]
        for fake_token in forged_tokens:
            with pytest.raises(Exception) as exc_info:
                decode_and_verify_token(fake_token)
            assert exc_info.value.status_code == 401  # type: ignore[attr-defined]


class TestIdentityAndTenantBoundaries:
    """Validate tenant boundaries and cross-tenant impersonation protection."""

    @pytest.mark.asyncio
    async def test_cross_tenant_impersonation_blocked_with_403(
        self,
        unauthenticated_async_client: AsyncClient,
    ) -> None:
        """Non-admin user cannot use X-Tenant-Id header to access a different tenant."""
        token = create_access_token(
            user_id="analyst-1",
            tenant_id="tenant-alpha",
            is_admin=False,
        )
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": "tenant-bravo",  # Untrusted override attempt
        }
        resp = await unauthenticated_async_client.get("/api/v1/targets", headers=headers)
        assert resp.status_code == 403
        assert "Cross-tenant access forbidden" in resp.json()["error"]["message"]

    @pytest.mark.asyncio
    async def test_admin_can_scope_to_requested_tenant(
        self,
        unauthenticated_async_client: AsyncClient,
    ) -> None:
        """Global administrator can specify X-Tenant-Id context legitimately."""
        admin_token = create_access_token(
            user_id="admin-1",
            tenant_id="system-tenant",
            is_admin=True,
        )
        headers = {
            "Authorization": f"Bearer {admin_token}",
            "X-Tenant-Id": "tenant-scoped",
        }
        resp = await unauthenticated_async_client.get("/api/v1/targets", headers=headers)
        # Should not fail with 403; returns 200 OK
        assert resp.status_code == 200

    def test_permission_evaluation(self) -> None:
        """Identity permission checks correctly distinguish assigned and wildcard scopes."""
        op_identity = SecurityIdentity(
            user_id="u1",
            tenant_id="t1",
            roles=["operator"],
            permissions=["target:read", "assessment:create"],
            is_admin=False,
        )
        assert op_identity.has_permission("target:read") is True
        assert op_identity.has_permission("assessment:create") is True
        assert op_identity.has_permission("system:admin") is False

        admin_identity = SecurityIdentity(
            user_id="admin",
            tenant_id="t1",
            roles=["admin"],
            permissions=["*"],
            is_admin=True,
        )
        assert admin_identity.has_permission("anything:arbitrary") is True


class TestAPIKeySecurity:
    """Validate constant-time cryptographic hash verification of API keys."""

    def test_valid_api_key_accepted(self) -> None:
        """Configured test operator key matches constant-time hash and resolves identity."""
        # op1 secret: "operator-secret-2026"
        key = "qf_test_op1_operator-secret-2026"
        identity = verify_api_key_credential(key)
        assert identity.user_id == "api-operator-1"
        assert identity.tenant_id == "test-tenant"
        assert identity.is_admin is False
        assert identity.has_permission("scan:read") is True

    def test_invalid_api_key_secret_rejected(self) -> None:
        """Wrong secret for valid key ID fails hash verification with 401."""
        key = "qf_test_op1_wrong-secret-guess"
        with pytest.raises(Exception) as exc_info:
            verify_api_key_credential(key)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_unknown_key_id_rejected(self) -> None:
        """Key with non-existent key ID fails with 401."""
        key = "qf_test_unknown999_secret"
        with pytest.raises(Exception) as exc_info:
            verify_api_key_credential(key)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]

    def test_admin_substring_does_not_grant_admin_privileges(self) -> None:
        """Containing 'admin' in key text does NOT elevate permissions."""
        # Malicious operator key attempting old substring exploit
        key = "qf_test_op1_operator-secret-2026_admin"
        with pytest.raises(Exception) as exc_info:
            verify_api_key_credential(key)
        assert exc_info.value.status_code == 401  # type: ignore[attr-defined]


@pytest.mark.asyncio
class TestAPIRouteSecurityCoverage:
    """Verify that all domain API routes fail closed (HTTP 401) without credentials."""

    async def test_unauthenticated_protected_routes_fail_closed(
        self,
        unauthenticated_async_client: AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Unauthenticated requests to protected domain routes return HTTP 401 in production."""
        monkeypatch.setattr(settings, "app_env", "production")
        protected_endpoints = [
            ("GET", "/api/v1/targets"),
            ("POST", "/api/v1/targets"),
            ("GET", "/api/v1/jobs"),
            ("POST", "/api/v1/jobs"),
            ("GET", "/api/v1/assets"),
            ("GET", "/api/v1/risk-assessments"),
            ("POST", "/api/v1/assessments"),
            ("GET", "/api/v1/assessments"),
            ("POST", "/api/v1/source/upload"),
            ("POST", "/api/v1/config/import"),
            ("GET", "/api/v1/auth/me"),
        ]

        for method, path in protected_endpoints:
            if method == "GET":
                resp = await unauthenticated_async_client.get(path)
            elif method == "POST":
                resp = await unauthenticated_async_client.post(path, json={})
            assert (
                resp.status_code == 401
            ), f"Expected 401 for unauthenticated {method} {path}, got {resp.status_code}"
            assert "Authentication required" in resp.json()["error"]["message"]

    async def test_public_health_and_root_endpoints_accessible(
        self,
        unauthenticated_async_client: AsyncClient,
    ) -> None:
        """Health diagnostics and root metadata remain publicly accessible without credentials."""
        resp_root = await unauthenticated_async_client.get("/")
        assert resp_root.status_code == 200

        resp_live = await unauthenticated_async_client.get("/health/live")
        assert resp_live.status_code == 200
        assert resp_live.json()["status"] == "alive"

        resp_api_live = await unauthenticated_async_client.get("/api/v1/health/live")
        assert resp_api_live.status_code == 200
        assert resp_api_live.json()["status"] == "alive"


class TestProductionConfigurationGuards:
    """Validate strict fail-closed configuration validation for production environments."""

    def test_production_refuses_weak_or_default_secret(self) -> None:
        """Settings validation fails in production if JWT_SECRET_KEY is weak or default."""
        with pytest.raises(ValueError) as exc_info:
            Settings(
                app_env="production",
                jwt_secret_key="quantumflow-insecure-dev-secret-do-not-use-in-production-32bytes-min!",
                cors_origins=["http://localhost:3000"],
            )
        assert "JWT_SECRET_KEY" in str(exc_info.value)

    def test_production_refuses_wildcard_cors(self) -> None:
        """Settings validation fails in production if cors_origins contains wildcard."""
        with pytest.raises(ValueError) as exc_info:
            Settings(
                app_env="production",
                jwt_secret_key="strong-production-cryptographic-secret-256bits-minimum!",
                cors_origins=["*"],
            )
        assert "Wildcard CORS origin" in str(exc_info.value)

    def test_production_refuses_private_network_scanning(self) -> None:
        """Settings validation fails in production if private network scanning is enabled."""
        with pytest.raises(ValueError) as exc_info:
            Settings(
                app_env="production",
                jwt_secret_key="strong-production-cryptographic-secret-256bits-minimum!",
                cors_origins=["http://localhost:3000"],
                scan_allow_private_networks=True,
            )
        assert "SCAN_ALLOW_PRIVATE_NETWORKS" in str(exc_info.value)
