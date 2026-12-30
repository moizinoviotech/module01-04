"""API routes for the Social Media feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/social-media", tags=["Social Media"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Social Media feature router is available."""
    return {"feature": "social-media", "status": "ok"}
