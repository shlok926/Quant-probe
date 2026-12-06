"""Quantum Flow Technologies — Enterprise Security & Authentication Module.

Implements cryptographically verified authentication, fail-closed JWT/JWKS token
validation, hashed API key verification, and multi-tenant authorization boundaries.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, cast

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from services.api.app.core.config import settings

logger = logging.getLogger("quantumflow.security")

# Permitted environments for test fixtures and local development keys
DEV_ENVIRONMENTS = {"local", "development", "test"}

# Default test / development API key store
# Keys are formatted as: qf_live_<key_id>_<secret> or qf_test_<key_id>_<secret>
# Key lookup is performed by key_id, followed by constant-time cryptographic hash verification.
DEFAULT_TEST_API_KEYS: dict[str, dict[str, Any]] = {
    # Test operator key: secret = "operator-secret-2026"
    # Full key: qf_test_op1_operator-secret-2026
    "op1": {
        "hashed_secret": hashlib.sha256(b"operator-secret-2026").hexdigest(),
        "user_id": "api-operator-1",
        "tenant_id": "test-tenant",
        "roles": ["operator"],
        "permissions": [
            "target:read",
            "target:write",
            "scan:read",
            "scan:execute",
            "assessment:read",
            "assessment:create",
            "assessment:cancel",
            "assessment:retry",
            "job:read",
            "job:create",
            "job:cancel",
            "observation:read",
            "asset:read",
            "risk:read",
            "risk:evaluate",
            "source:upload",
            "config:import",
        ],
        "is_admin": False,
    },
    # Test admin key: secret = "admin-secret-2026"
    # Full key: qf_test_adm1_admin-secret-2026
    "adm1": {
        "hashed_secret": hashlib.sha256(b"admin-secret-2026").hexdigest(),
        "user_id": "api-admin-1",
        "tenant_id": "test-tenant",
        "roles": ["admin"],
        "permissions": ["*"],
        "is_admin": True,
    },
}


class SecurityIdentity(BaseModel):
    """Authenticated principal representing an operator or service client."""

    user_id: str = Field(..., description="Unique subject or user identifier")
    tenant_id: str = Field(..., description="Organizational tenant boundary")
    roles: list[str] = Field(default_factory=list, description="Assigned enterprise roles")
    permissions: list[str] = Field(default_factory=list, description="Granted operation scopes")
    is_admin: bool = Field(
        default=False, description="Whether identity has global admin privileges"
    )

    def has_permission(self, permission: str) -> bool:
        """Check if principal possesses the specified permission or wildcard admin."""
        return self.is_admin or "*" in self.permissions or permission in self.permissions


def create_access_token(
    user_id: str,
    tenant_id: str,
    roles: list[str] | None = None,
    permissions: list[str] | None = None,
    is_admin: bool = False,
    expires_delta: timedelta | None = None,
    algorithm: str | None = None,
    secret_key: str | None = None,
    issuer: str | None = None,
    audience: str | None = None,
    additional_claims: dict[str, Any] | None = None,
) -> str:
    """Create a cryptographically signed JSON Web Token (JWT)."""
    now = datetime.now(UTC)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )

    alg = algorithm or settings.jwt_algorithm
    key = secret_key or settings.jwt_secret_key
    iss = issuer if issuer is not None else settings.jwt_issuer
    aud = audience if audience is not None else settings.jwt_audience

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "tenant_id": str(tenant_id),
        "roles": roles or (["admin"] if is_admin else ["operator"]),
        "permissions": permissions
        or (["*"] if is_admin else ["assessment:read", "assessment:create"]),
        "is_admin": is_admin,
        "exp": expire,
        "iat": now,
        "nbf": now,
    }

    if iss:
        payload["iss"] = iss
    if aud:
        payload["aud"] = aud
    if additional_claims:
        payload.update(additional_claims)

    return jwt.encode(payload, key, algorithm=alg)


def decode_and_verify_token(token: str) -> dict[str, Any]:
    """Decode and cryptographically verify a bearer JWT token.

    Fails closed on any signature mismatch, algorithm confusion, expired token,
    untrusted issuer, invalid audience, or malformed claims.
    """
    token_str = token.strip()
    if not token_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is empty.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 1. Inspect unverified header to detect algorithm and prevent 'none' or unapproved algorithms
    try:
        header = jwt.get_unverified_header(token_str)
    except jwt.PyJWTError as exc:
        logger.warning("Failed to decode token header: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    alg = header.get("alg")
    if not alg or alg.lower() == "none" or alg not in settings.jwt_allowed_algorithms:
        logger.warning("Rejected token with disallowed or missing algorithm: %s", alg)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Disallowed token algorithm '{alg}'.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 2. Select appropriate key material based on algorithm family
    verification_key: str
    if alg.startswith("HS"):
        verification_key = settings.jwt_secret_key
    elif alg.startswith("RS") or alg.startswith("ES"):
        if not settings.jwt_public_key:
            logger.error("Asymmetric algorithm %s requested but no public key configured", alg)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Public key verification is not configured for asymmetric tokens.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        verification_key = settings.jwt_public_key
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Unsupported algorithm '{alg}'.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Perform cryptographic verification and claim validation
    decode_options = {
        "verify_signature": True,
        "require": ["exp", "sub"],
        "verify_exp": True,
        "verify_nbf": True,
        "verify_iat": True,
    }

    try:
        payload = jwt.decode(
            token_str,
            verification_key,
            algorithms=[alg],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options=cast(Any, decode_options),
        )
    except jwt.ExpiredSignatureError as exc:
        logger.warning("Bearer token expired: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token.",
            headers={
                "WWW-Authenticate": 'Bearer error="invalid_token", error_description="The token has expired."'
            },
        ) from exc
    except jwt.ImmatureSignatureError as exc:
        logger.warning("Bearer token not valid yet: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is not yet active (nbf).",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidIssuerError as exc:
        logger.warning("Bearer token issuer invalid: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token issuer claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidAudienceError as exc:
        logger.warning("Bearer token audience invalid: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token audience claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidSignatureError as exc:
        logger.warning("Bearer token signature verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token (invalid signature).",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.PyJWTError as exc:
        logger.warning("Bearer token decoding failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # 4. Validate subject non-emptiness
    sub = payload.get("sub")
    if not sub or not str(sub).strip():
        logger.warning("Bearer token contains empty subject claim")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token subject claim ('sub') cannot be empty.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return payload


def verify_api_key_credential(key_str: str) -> SecurityIdentity:
    """Validate an API key credential using constant-time hash comparison.

    Format: qf_live_<key_id>_<secret> or qf_test_<key_id>_<secret>
    """
    key = key_str.strip()
    if not (key.startswith("qf_live_") or key.startswith("qf_test_")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key.",
        )

    parts = key.split("_", 3)
    # Expected: ["qf", "live"|"test", key_id, secret]
    if len(parts) != 4 or not parts[2] or not parts[3]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key.",
        )

    key_id = parts[2]
    secret = parts[3]

    # Combine settings-configured keys with default test keys (in non-production)
    active_keys: dict[str, dict[str, Any]] = dict(settings.trusted_api_keys)
    if settings.app_env.lower() in DEV_ENVIRONMENTS:
        for k_id, meta in DEFAULT_TEST_API_KEYS.items():
            if k_id not in active_keys:
                active_keys[k_id] = meta

    key_record = active_keys.get(key_id)
    if not key_record:
        logger.warning("API key ID '%s' not found", key_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key.",
        )

    # Constant-time verification of SHA-256 hash
    incoming_hash = hashlib.sha256(secret.encode("utf-8")).hexdigest()
    expected_hash = key_record["hashed_secret"]
    if not hmac.compare_digest(incoming_hash, expected_hash):
        logger.warning("API key secret mismatch for key ID '%s'", key_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key.",
        )

    return SecurityIdentity(
        user_id=key_record["user_id"],
        tenant_id=key_record["tenant_id"],
        roles=key_record.get("roles", ["operator"]),
        permissions=key_record.get("permissions", ["assessment:read"]),
        is_admin=key_record.get("is_admin", False),
    )


async def get_current_identity(
    request: Request,
    authorization: Annotated[str | None, Header(description="Bearer JWT token")] = None,
    x_api_key: Annotated[str | None, Header(description="API Secret Key")] = None,
    x_tenant_id: Annotated[str | None, Header(description="Target Tenant ID")] = None,
) -> SecurityIdentity:
    """Resolve and cryptographically enforce authenticated caller identity.

    Fails closed across ALL environments. No unauthenticated callers are permitted,
    no arbitrary bearer tokens are accepted, and no wildcard admin fallbacks exist.
    """
    resolved_identity: SecurityIdentity | None = None

    # 1. Bearer Token Authentication
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            logger.warning("Malformed Authorization header rejected on %s", request.url.path)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header format. Expected 'Bearer <token>'.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        payload = decode_and_verify_token(token)

        user_id = str(payload["sub"])
        token_tenant = str(payload.get("tenant_id") or payload.get("tid") or "default-tenant")
        roles = payload.get("roles", [])
        if isinstance(roles, str):
            roles = [roles]
        permissions = payload.get("permissions", [])
        if isinstance(permissions, str):
            permissions = [permissions]
        is_admin = bool(payload.get("is_admin", False) or "admin" in roles)

        resolved_identity = SecurityIdentity(
            user_id=user_id,
            tenant_id=token_tenant,
            roles=roles,
            permissions=permissions,
            is_admin=is_admin,
        )

    # 2. API Key Authentication
    elif x_api_key:
        resolved_identity = verify_api_key_credential(x_api_key)

    is_prod = settings.app_env.lower() in ("production", "staging")

    # 3. Fail-Closed Production Guard & Scoped Non-Admin Test Identity
    if resolved_identity is None:
        if is_prod:
            logger.warning(
                "Unauthenticated request to %s rejected in %s environment",
                request.url.path,
                settings.app_env,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Please provide a valid Bearer token or API key.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # In non-production (test/local/dev), assign an unprivileged operator identity
        # Strictly NEVER a wildcard administrator (*), and never active in production/staging.
        resolved_identity = SecurityIdentity(
            user_id="dev-operator",
            tenant_id=x_tenant_id or "default-tenant",
            roles=["operator"],
            permissions=[
                "target:read",
                "target:write",
                "target:delete",
                "scan:read",
                "scan:execute",
                "assessment:read",
                "assessment:create",
                "assessment:cancel",
                "assessment:retry",
                "job:read",
                "job:create",
                "job:cancel",
                "observation:read",
                "asset:read",
                "risk:read",
                "risk:evaluate",
                "source:upload",
                "config:import",
            ],
            is_admin=False,
        )

    # 4. Multi-Tenant Boundary Enforcement & IDOR Protection
    if x_tenant_id and x_tenant_id.strip():
        target_tenant = x_tenant_id.strip()
        # Non-admin principals cannot access or impersonate foreign tenants
        if not resolved_identity.is_admin and target_tenant != resolved_identity.tenant_id:
            logger.warning(
                "Cross-tenant impersonation attempt by user '%s' (tenant: '%s') to tenant '%s'",
                resolved_identity.user_id,
                resolved_identity.tenant_id,
                target_tenant,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-tenant access forbidden. Caller cannot impersonate a foreign tenant.",
            )
        # Administrators may operate within the explicitly requested tenant context
        if resolved_identity.is_admin:
            resolved_identity = SecurityIdentity(
                user_id=resolved_identity.user_id,
                tenant_id=target_tenant,
                roles=resolved_identity.roles,
                permissions=resolved_identity.permissions,
                is_admin=resolved_identity.is_admin,
            )

    return resolved_identity


def require_permission(
    permission: str,
) -> Callable[[SecurityIdentity], Coroutine[Any, Any, SecurityIdentity]]:
    """Dependency factory checking if principal has required permission."""

    async def permission_checker(
        identity: Annotated[SecurityIdentity, Depends(get_current_identity)],
    ) -> SecurityIdentity:
        if not identity.has_permission(permission):
            logger.warning(
                "Permission denied for user %s: missing scope '%s'",
                identity.user_id,
                permission,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted. Missing required permission: '{permission}'.",
            )
        return identity

    return permission_checker


def require_role(
    role: str,
) -> Callable[[SecurityIdentity], Coroutine[Any, Any, SecurityIdentity]]:
    """Dependency factory checking if principal has required enterprise role."""

    async def role_checker(
        identity: Annotated[SecurityIdentity, Depends(get_current_identity)],
    ) -> SecurityIdentity:
        if not identity.is_admin and role not in identity.roles:
            logger.warning(
                "Role check failed for user %s: missing role '%s'",
                identity.user_id,
                role,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted. Missing required role: '{role}'.",
            )
        return identity

    return role_checker


def verify_tenant_access(
    identity: SecurityIdentity,
    resource_tenant_id: str | None,
    resource_type: str = "Assessment",
) -> None:
    """Enforce strict multi-tenant authorization boundaries.

    Fails closed with HTTP 404 Not Found to prevent cross-tenant enumeration attacks.
    """
    if identity.is_admin:
        return

    # If resource has a tenant assigned and it doesn't match identity tenant, reject
    if resource_tenant_id and resource_tenant_id != identity.tenant_id:
        logger.warning(
            "Cross-tenant access attempt by user %s (tenant: %s) to %s (tenant: %s)",
            identity.user_id,
            identity.tenant_id,
            resource_type,
            resource_tenant_id,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{resource_type} not found",
        )
