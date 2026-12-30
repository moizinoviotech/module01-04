"""API routes for the Content Explorer feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/content-explorer", tags=["Content Explorer"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Content Explorer feature router is available."""
    return {"feature": "content-explorer", "status": "ok"}
