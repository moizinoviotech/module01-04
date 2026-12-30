"""API routes for the Local SEO feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/local-seo", tags=["Local SEO"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Local SEO feature router is available."""
    return {"feature": "local-seo", "status": "ok", "module_api": "/api/module-01/map-rank/projects"}
