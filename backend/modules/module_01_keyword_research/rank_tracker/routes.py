"""API routes for the Rank Tracker feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/rank-tracker", tags=["Rank Tracker"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Rank Tracker feature router is available."""
    return {
        "feature": "rank-tracker",
        "status": "ok",
        "module_api": "/api/module-01/rank-tracker/projects",
    }
