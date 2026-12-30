"""Site Audit JavaScript rendering uses the shared Playwright renderer."""
from __future__ import annotations

from typing import Any

from shared.crawler.runtime import get_renderer


async def javascript_rendering(url: str, user_agent: str) -> dict[str, Any]:
    """Render a page with the shared crawler renderer."""
    result = await get_renderer().render(url, user_agent=user_agent)
    return {
        "url": result.requested_url,
        "final_url": result.final_url,
        "status_code": result.status_code,
        "html": result.text,
        "error": result.error,
    }
