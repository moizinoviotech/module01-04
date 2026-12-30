"""API routes for the Projects feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/projects", tags=["Projects"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Projects feature router is available."""
    return {"feature": "projects", "status": "ok"}
