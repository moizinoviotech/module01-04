"""API routes for the Site Explorer feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/site-explorer", tags=["Site Explorer"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Site Explorer feature router is available."""
    return {"feature": "site-explorer", "status": "ok"}
