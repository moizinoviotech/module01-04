"""Live Google organic/Maps lookup. SerpAPI first, DataForSEO fallback. Never invents ranks."""
from __future__ import annotations

from typing import Any

from modules.module_01_keyword_research.shared_services.dataforseo_keywords import dataforseo_configured
from modules.module_01_keyword_research.shared_services.dataforseo_serp import (
    search_google_dataforseo,
    search_google_maps_dataforseo,
)
from modules.module_01_keyword_research.shared_services.serpapi import (
    SerpApiError,
    maps_configured,
    search_google,
    search_google_maps,
    serpapi_configured,
)


def live_ranking_source_available() -> bool:
    return serpapi_configured() or dataforseo_configured()


def live_maps_source_available() -> bool:
    return maps_configured() or dataforseo_configured()


async def live_google_organic(
    q: str,
    *,
    location: str | None = None,
    hl: str = "en",
    gl: str = "us",
    google_domain: str = "google.com",
    device: str | None = None,
    num: int = 10,
    start: int = 0,
    market: str | None = None,
) -> dict[str, Any]:
    last_message = "No authorized ranking source is connected. Positions stay unavailable and are not invented."
    if serpapi_configured():
        try:
            payload = await search_google(
                q,
                location=location,
                hl=hl,
                gl=gl,
                google_domain=google_domain,
                device=device,
                num=num,
                start=start,
            )
            if payload.get("status") == "available":
                return payload
            last_message = payload.get("message") or last_message
        except (SerpApiError, ValueError) as exc:
            last_message = str(exc)
    if dataforseo_configured():
        payload = await search_google_dataforseo(
            q,
            market=market or gl,
            language=hl,
            device=device,
            num=max(int(num or 10), int(num or 10) + max(0, int(start or 0))),
        )
        if payload.get("status") == "available" or payload.get("organic_results"):
            if start:
                organic = list(payload.get("organic_results") or [])
                payload["organic_results"] = organic[max(0, int(start)) :]
            return payload
        last_message = payload.get("message") or last_message
        return payload
    return {
        "status": "unavailable",
        "provider": "none",
        "query": q,
        "organic_results": [],
        "ads": [],
        "related_questions": [],
        "related_searches": [],
        "local_results": [],
        "features": [],
        "featured_snippet": False,
        "local_pack": False,
        "message": last_message,
    }


async def live_google_maps(
    q: str,
    *,
    latitude: float,
    longitude: float,
    zoom: str = "15.1z",
) -> dict[str, Any]:
    last_message = "No authorized Maps ranking source is connected. Map ranks stay unavailable and are not invented."
    if maps_configured():
        try:
            payload = await search_google_maps(q, latitude=latitude, longitude=longitude, zoom=zoom)
            if payload.get("status") == "available":
                return payload
            last_message = payload.get("message") or last_message
        except (SerpApiError, ValueError) as exc:
            last_message = str(exc)
    if dataforseo_configured():
        zoom_int = 15
        try:
            zoom_int = int(str(zoom).replace("z", "").split(".")[0])
        except (TypeError, ValueError):
            zoom_int = 15
        payload = await search_google_maps_dataforseo(
            q,
            latitude=latitude,
            longitude=longitude,
            zoom=zoom_int,
        )
        return payload
    return {
        "status": "unavailable",
        "provider": "none",
        "engine": "google_maps",
        "query": q,
        "local_results": [],
        "message": last_message,
    }
