"""Quantum Flow Technologies — Authentication & Identity Endpoints.

Provides endpoints for issuing cryptographically signed access tokens and inspecting
the authenticated caller's identity context.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from services.api.app.core.config import settings
from services.api.app.core.security import (
    DEV_ENVIRONMENTS,
    SecurityIdentity,
    create_access_token,
    get_current_identity,
    verify_api_key_credential,
)

logger = logging.getLogger("quantumflow.auth")

router = APIRouter(prefix="/auth", tags=["Authentication & Identity"])


class TokenRequest(BaseModel):
    """Payload for requesting an access token."""

    api_key: str | None = Field(default=None, description="Client API Key")
    user_id: str | None = Field(default=None, description="Requested user subject (dev-only)")
    tenant_id: str | None = Field(default=None, description="Requested tenant boundary (dev-only)")


class TokenResponse(BaseModel):
    """Response containing signed JWT access token and claims metadata."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    tenant_id: str
    roles: list[str]
    permissions: list[str]


class UserProfileResponse(BaseModel):
    """Current authenticated identity profile."""

    user_id: str
    tenant_id: str
    roles: list[str]
    permissions: list[str]
    is_admin: bool


@router.post(
    "/token",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Issue Access Token",
    description="Exchange a valid API key or client credentials for a cryptographically signed JWT.",
)
async def issue_access_token(
    payload: TokenRequest,
    x_api_key: Annotated[str | None, Header(description="API Secret Key")] = None,
) -> TokenResponse:
    """Issue a cryptographically signed JWT bearer token."""
    key = payload.api_key or x_api_key
    identity: SecurityIdentity | None = None

    if key:
        identity = verify_api_key_credential(key)
    elif settings.app_env.lower() in DEV_ENVIRONMENTS and payload.user_id:
        # Development convenience token generator with explicit non-admin defaults
        identity = SecurityIdentity(
            user_id=payload.user_id,
            tenant_id=payload.tenant_id or "local-dev-tenant",
            roles=["operator"],
            permissions=["assessment:read", "assessment:create", "target:read"],
            is_admin=False,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid API key required to issue an access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(
        user_id=identity.user_id,
        tenant_id=identity.tenant_id,
        roles=identity.roles,
        permissions=identity.permissions,
        is_admin=identity.is_admin,
    )

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user_id=identity.user_id,
        tenant_id=identity.tenant_id,
        roles=identity.roles,
        permissions=identity.permissions,
    )


@router.get(
    "/me",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect Current Identity",
    description="Returns the authenticated caller's identity, tenant, assigned roles, and scopes.",
)
async def get_current_user_profile(
    identity: Annotated[SecurityIdentity, Depends(get_current_identity)],
) -> UserProfileResponse:
    """Return the currently authenticated caller's identity context."""
    return UserProfileResponse(
        user_id=identity.user_id,
        tenant_id=identity.tenant_id,
        roles=identity.roles,
        permissions=identity.permissions,
        is_admin=identity.is_admin,
    )
