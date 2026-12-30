"""Temporary development/admin gate for global crawler control routes."""
from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, status

from config import settings


def require_crawler_admin(
    x_crawler_admin_secret: str | None = Header(default=None, alias="X-Crawler-Admin-Secret"),
) -> None:
    """Require the server-side crawler admin secret.

    This is a temporary development control. It is not a replacement for
    Supabase Auth or project-level authorization.
    """
    configured = settings.CRAWLER_ADMIN_SECRET
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Global crawler start is disabled until CRAWLER_ADMIN_SECRET is configured",
        )
    provided = x_crawler_admin_secret or ""
    if not hmac.compare_digest(provided, configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Crawler admin secret required",
        )
