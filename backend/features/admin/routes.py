"""API routes for the Admin feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Admin feature router is available."""
    return {"feature": "admin", "status": "ok"}
