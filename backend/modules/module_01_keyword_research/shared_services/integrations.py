"""External data-source adapters. Missing credentials stay disconnected."""
from __future__ import annotations

import os
from typing import Any

from modules.module_01_keyword_research.shared_services.serpapi import serpapi_configured


def _configured(*names: str) -> bool:
    return all(bool(os.getenv(name, "").strip()) for name in names)


def integration_status() -> dict[str, Any]:
    """Report whether each external provider is actually configured."""
    providers = {
        "google_search_console": {
            "connected": _configured("GSC_CLIENT_ID", "GSC_CLIENT_SECRET", "GSC_REFRESH_TOKEN"),
            "required_env": ["GSC_CLIENT_ID", "GSC_CLIENT_SECRET", "GSC_REFRESH_TOKEN"],
        },
        "google_analytics": {
            "connected": _configured("GA_CLIENT_ID", "GA_CLIENT_SECRET", "GA_REFRESH_TOKEN"),
            "required_env": ["GA_CLIENT_ID", "GA_CLIENT_SECRET", "GA_REFRESH_TOKEN"],
        },
        "serp_rankings": {
            "connected": serpapi_configured(),
            "required_env": ["SERP_API_KEY"],
        },
        "google_maps_rankings": {
            "connected": _configured("MAPS_RANK_PROVIDER", "MAPS_RANK_API_KEY"),
            "required_env": ["MAPS_RANK_PROVIDER", "MAPS_RANK_API_KEY"],
        },
        "ai_search_monitoring": {
            "connected": _configured("AI_SEARCH_PROVIDER", "AI_SEARCH_API_KEY"),
            "required_env": ["AI_SEARCH_PROVIDER", "AI_SEARCH_API_KEY"],
        },
    }
    for name, payload in providers.items():
        if name == "serp_rankings" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = "SerpAPI is configured. Live Google results can be fetched for any query."
            continue
        if payload["connected"]:
            payload["status"] = "configured_but_live_fetch_disabled"
            payload["detail"] = (
                "Credentials are present, but this implementation does not call external APIs "
                "until the integration is explicitly approved."
            )
            payload["connected"] = False
        else:
            payload["status"] = "disconnected"
            payload["detail"] = "Credentials are missing. No external data is fetched or invented."
    return {
        "providers": providers,
        "disclaimer": (
            "Internal estimates remain available. Volume, CPC, GSC, GA, Maps, "
            "and AI mentions stay unavailable until an authorized source is connected. "
            "Google SERP rows come from SerpAPI when SERP_API_KEY is set."
        ),
    }


def ranking_source_available() -> bool:
    return serpapi_configured()


def maps_source_available() -> bool:
    return False


def gsc_source_available() -> bool:
    return False


def ga_source_available() -> bool:
    return False


def ai_source_available() -> bool:
    return False
