"""API routes for the Backlinks feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/backlinks", tags=["Backlinks"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Backlinks feature router is available."""
    return {"feature": "backlinks", "status": "ok"}
