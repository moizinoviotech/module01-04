"""API routes for the Bot Analytics feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/bot-analytics", tags=["Bot Analytics"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Bot Analytics feature router is available."""
    return {"feature": "bot-analytics", "status": "ok"}
