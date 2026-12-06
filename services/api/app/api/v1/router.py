"""Quantum Flow Technologies — API v1 Router Aggregator."""

from fastapi import APIRouter, Depends

from services.api.app.api.v1.endpoints import (
    assessments,
    assets,
    auth,
    config,
    health,
    jobs,
    observations,
    risk,
    scans,
    source,
    targets,
)
from services.api.app.core.security import get_current_identity

api_v1_router = APIRouter()

# 1. Public diagnostic health probes (No authentication required)
api_v1_router.include_router(health.router)

# 2. Authentication and identity token issuance
api_v1_router.include_router(auth.router)

# 3. Protected domain endpoint routers (Fail-closed authentication enforced across all routes)
api_v1_router.include_router(
    assessments.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    jobs.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    targets.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    scans.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    observations.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    assets.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    risk.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    source.router, dependencies=[Depends(get_current_identity)]
)
api_v1_router.include_router(
    config.router, dependencies=[Depends(get_current_identity)]
)
