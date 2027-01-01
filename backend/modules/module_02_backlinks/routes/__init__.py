"""Aggregate Module 02 routers without changing public API paths."""
from fastapi import APIRouter

from modules.module_02_backlinks.ahrefs.routes import router as ahrefs_router
from modules.module_02_backlinks.authority.routes import router as authority_router
from modules.module_02_backlinks.backlink_gap.routes import router as backlink_gap_router
from modules.module_02_backlinks.dr_ur.routes import router as dr_ur_router
from modules.module_02_backlinks.reports.routes import router as reports_router
from modules.module_02_backlinks.risk_outreach.routes import router as risk_outreach_router
from modules.module_02_backlinks.unlinked.routes import router as unlinked_router

router = APIRouter(prefix="/api/module-02", tags=["Module 02 Backlinks"])
legacy_router = APIRouter(prefix="/api/v1/backlinks", tags=["Backlinks"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"feature": "module-02-backlinks", "status": "ok"}


@legacy_router.get("/health")
async def legacy_health() -> dict[str, str]:
    return {"feature": "backlinks", "status": "ok"}


def get_module_02_routers() -> list[APIRouter]:
    """Return every Module 02 router in registration order."""
    return [
        router,
        legacy_router,
        dr_ur_router,
        unlinked_router,
        backlink_gap_router,
        authority_router,
        risk_outreach_router,
        reports_router,
        ahrefs_router,
    ]
