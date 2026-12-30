"""API routes for the Web Analytics feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/web-analytics", tags=["Web Analytics"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Web Analytics feature router is available."""
    return {"feature": "web-analytics", "status": "ok", "module_api": "/api/module-01/analytics/sites"}
