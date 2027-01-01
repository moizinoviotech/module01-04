"""Aggregate Module 03 routers without changing public API paths."""
from fastapi import APIRouter

from modules.module_03_technical_audit.bot_analytics.routes import router as bot_analytics_router
from modules.module_03_technical_audit.indexnow.routes import router as indexnow_router
from modules.module_03_technical_audit.seo_patches.routes import router as seo_patches_router
from modules.module_03_technical_audit.seo_toolbar.routes import router as seo_toolbar_router

router = APIRouter(prefix="/api/module-03", tags=["Module 03 Technical Audit"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"feature": "module-03-technical-audit", "status": "ok"}


def get_module_03_routers() -> list[APIRouter]:
    """Return every Module 03 router in registration order."""
    return [router, bot_analytics_router, seo_patches_router, indexnow_router, seo_toolbar_router]
