"""API routes for the Link Intersect feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/link-intersect", tags=["Link Intersect"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Link Intersect feature router is available."""
    return {"feature": "link-intersect", "status": "ok"}
