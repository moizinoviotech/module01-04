"""API routes for the Traffic Explorer feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/traffic-explorer", tags=["Traffic Explorer"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Traffic Explorer feature router is available."""
    return {"feature": "traffic-explorer", "status": "ok"}
