"""API routes for the SEO Tools feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/seo-tools", tags=["SEO Tools"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the SEO Tools feature router is available."""
    return {"feature": "seo-tools", "status": "ok"}
