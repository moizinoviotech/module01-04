"""Application entry point for the Ahrefs clone backend API."""
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from config import settings, validate_runtime_settings
from modules.module_03_technical_audit.bot_analytics.capture import install_bot_capture
from shared.crawler.store import init_store
from shared.database.connection import database_health


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage startup and shutdown resources."""
    validate_runtime_settings()
    await init_store()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
install_bot_capture(app)


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, Any]:
    """Return service and database health."""
    database = await database_health()
    status = "ok" if database.get("ok") else "degraded"
    return {"status": status, "database": database}


@app.get("/health/db", tags=["system"])
async def database_health_check() -> dict[str, Any]:
    """Return database connectivity details without secrets."""
    return await database_health()


@app.get("/crawler", response_class=HTMLResponse, tags=["crawler"])
async def crawler_info() -> str:
    """Public information page for SEOPlatformBot."""
    return f"""
    <html>
      <head><title>SEOPlatformBot</title></head>
      <body>
        <h1>SEOPlatformBot</h1>
        <p>SEOPlatformBot is the global web crawler for this SEO platform.</p>
        <p>User-Agent: {settings.global_user_agent}</p>
        <p>Robots.txt token: SEOPlatformBot</p>
        <p>We obey robots.txt allow/disallow rules and Crawl-delay.</p>
        <p>Site Audit crawler: <a href="/crawler/site-audit">SEOPlatformSiteAudit</a></p>
      </body>
    </html>
    """


@app.get("/crawler/site-audit", response_class=HTMLResponse, tags=["crawler"])
async def site_audit_crawler_info() -> str:
    """Public information page for SEOPlatformSiteAudit."""
    return f"""
    <html>
      <head><title>SEOPlatformSiteAudit</title></head>
      <body>
        <h1>SEOPlatformSiteAudit</h1>
        <p>SEOPlatformSiteAudit crawls a user-selected website for a project SEO audit.</p>
        <p>User-Agent: {settings.site_audit_user_agent}</p>
        <p>Robots.txt token: SEOPlatformSiteAudit</p>
        <p>Default crawl speed is conservative and configurable, starting at 30 URLs/minute.</p>
        <p>We obey robots.txt and Crawl-delay and do not bypass website restrictions.</p>
      </body>
    </html>
    """


def register_routers() -> None:
    """Include feature routers on the application."""
    from features.global_crawler.routes import router as global_crawler_router
    from features.site_audit.routes import audit_router, router as site_audit_router
    from modules.module_01_keyword_research.routes import get_module_01_routers
    from modules.module_02_backlinks.routes import get_module_02_routers
    from modules.module_03_technical_audit.routes import get_module_03_routers
    from shared.tavily_routes import router as tavily_router

    app.include_router(global_crawler_router)
    app.include_router(tavily_router)
    app.include_router(audit_router)
    app.include_router(site_audit_router)
    for module_router in get_module_01_routers():
        app.include_router(module_router)
    for module_router in get_module_02_routers():
        app.include_router(module_router)
    for module_router in get_module_03_routers():
        app.include_router(module_router)

    if settings.DEBUG and settings.ENABLE_DEV_FIXTURES:
        from fastapi import APIRouter

        from shared.dev_fixtures import seed_site_audit_fixture

        fixtures = APIRouter(prefix="/api/dev/fixtures", tags=["Development fixtures"])

        @fixtures.post("/site-audit")
        async def create_site_audit_fixture() -> dict[str, Any]:
            if not (settings.DEBUG and settings.ENABLE_DEV_FIXTURES):
                raise HTTPException(status_code=404, detail="Not found")
            return await seed_site_audit_fixture()

        app.include_router(fixtures)


register_routers()
