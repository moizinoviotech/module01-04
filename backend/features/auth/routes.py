"""API routes for the Auth feature."""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Auth feature router is available."""
    return {"feature": "auth", "status": "ok"}
