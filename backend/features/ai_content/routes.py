"""API routes for the Ai Content feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/ai-content", tags=["Ai Content"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Ai Content feature router is available."""
    return {"feature": "ai-content", "status": "ok"}
