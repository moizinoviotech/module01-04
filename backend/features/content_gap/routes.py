"""API routes for the Content Gap feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/content-gap", tags=["Content Gap"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Content Gap feature router is available."""
    return {"feature": "content-gap", "status": "ok"}
