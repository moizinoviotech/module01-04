"""API routes for the Dashboards feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/dashboards", tags=["Dashboards"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Dashboards feature router is available."""
    return {"feature": "dashboards", "status": "ok"}
