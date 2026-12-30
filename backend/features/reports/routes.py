"""API routes for the Reports feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Reports feature router is available."""
    return {"feature": "reports", "status": "ok"}
