"""SERP Analysis logic for the Keywords Explorer feature."""
from typing import Any

from modules.module_01_keyword_research.shared_services.serpapi import (
    SerpApiError,
    country_code,
    google_domain_for,
    location_for,
    search_google,
)


async def serp_analysis(**kwargs: Any) -> dict[str, Any]:
    """Fetch Google SERP rows from SerpAPI when configured."""
    keyword = kwargs.get("keyword")
    if not keyword:
        return {
            "keyword": keyword,
            "serp_status": "unavailable",
            "results": [],
            "disclaimer": "A keyword is required before SERP analysis can run.",
        }
    try:
        payload = await search_google(
            str(keyword),
            location=location_for(kwargs.get("city"), kwargs.get("country") or kwargs.get("market")),
            hl=kwargs.get("language") or kwargs.get("hl") or "en",
            gl=country_code(kwargs.get("country") or kwargs.get("market") or kwargs.get("gl")),
            google_domain=google_domain_for(kwargs.get("country") or kwargs.get("market"), kwargs.get("google_domain")),
            device=kwargs.get("device"),
            num=int(kwargs.get("num") or 10),
        )
    except (SerpApiError, ValueError) as exc:
        return {
            "keyword": keyword,
            "serp_status": "unavailable",
            "results": [],
            "disclaimer": str(exc),
        }
    return {
        "keyword": keyword,
        "serp_status": payload.get("status") or "unavailable",
        "results": payload.get("organic_results") or [],
        "features": payload.get("features") or [],
        "related_questions": payload.get("related_questions") or [],
        "disclaimer": payload.get("disclaimer") or payload.get("message"),
        **{key: payload.get(key) for key in ("location", "hl", "gl", "google_domain", "message")},
    }
