"""API routes for the Gsc Insights feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/gsc-insights", tags=["Gsc Insights"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Gsc Insights feature router is available."""
    return {"feature": "gsc-insights", "status": "ok", "module_api": "/api/module-01/gsc/status"}
