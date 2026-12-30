"""API routes for the Brand Radar feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/brand-radar", tags=["Brand Radar"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Brand Radar feature router is available."""
    return {"feature": "brand-radar", "status": "ok"}
