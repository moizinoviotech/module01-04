"""External data-source adapters. Missing credentials stay disconnected."""
from __future__ import annotations

import os
from typing import Any

from modules.module_01_keyword_research.shared_services.gemini import ai_source_configured
from modules.module_01_keyword_research.shared_services.google_ads import (
    google_ads_configured,
    google_ads_missing_fields,
)
from modules.module_01_keyword_research.shared_services.google_analytics import (
    ga_configured,
    ga_missing_fields,
)
from modules.module_01_keyword_research.shared_services.serpapi import maps_configured, serpapi_configured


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
            "connected": ga_configured(),
            "required_env": ["GA_CLIENT_ID", "GA_CLIENT_SECRET", "GA_REFRESH_TOKEN", "GA_PROPERTY_ID"],
        },
        "serp_rankings": {
            "connected": serpapi_configured(),
            "required_env": ["SERP_API_KEY"],
        },
        "google_keyword_planner": {
            "connected": google_ads_configured(),
            "required_env": [
                "GOOGLE_ADS_DEVELOPER_TOKEN",
                "GOOGLE_ADS_CLIENT_ID",
                "GOOGLE_ADS_CLIENT_SECRET",
                "GOOGLE_ADS_REFRESH_TOKEN",
                "GOOGLE_ADS_CUSTOMER_ID",
            ],
        },
        "google_maps_rankings": {
            "connected": maps_configured(),
            "required_env": ["SERP_API_KEY"],
        },
        "ai_search_monitoring": {
            "connected": ai_source_configured() or serpapi_configured(),
            "required_env": ["AI_SEARCH_PROVIDER", "AI_SEARCH_API_KEY"],
        },
    }
    for name, payload in providers.items():
        if name == "serp_rankings" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = "SerpAPI is configured. Live Google results can be fetched for any query."
            continue
        if name == "google_maps_rankings" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = (
                "SerpAPI is configured. Live Google Maps rankings can be fetched "
                "for each Map Rank Tracker grid cell."
            )
            continue
        if name == "ai_search_monitoring" and payload["connected"]:
            payload["status"] = "connected"
            if ai_source_configured() and serpapi_configured():
                payload["detail"] = (
                    "Gemini and SerpAPI are configured. Live AI checks use Gemini search "
                    "grounding when it is available, otherwise Google AI Mode / AI Overview citations."
                )
            elif serpapi_configured():
                payload["detail"] = (
                    "SerpAPI is configured. Live AI checks fetch Google AI Mode / AI Overview "
                    "answers and cited sources, never invented mentions."
                )
            else:
                payload["detail"] = (
                    "Gemini is configured. Live AI answer checks fetch real answers; "
                    "mentions are measured from the returned text, never invented."
                )
            continue
        if name == "google_analytics" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = (
                "Google Analytics is configured. Live GA4 reports can be fetched for Web Analytics."
            )
            continue
        if name == "google_analytics":
            missing = ga_missing_fields()
            payload["status"] = "disconnected"
            payload["connected"] = False
            payload["missing"] = missing
            payload["detail"] = (
                "Google Analytics is disconnected. Missing: "
                + (", ".join(missing) if missing else "GA credentials")
                + ". A single API key cannot read GA4 property reports."
            )
            continue
        if name == "google_keyword_planner" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = (
                "Google Ads is configured. Measured search volume and CPC can be "
                "fetched from Keyword Planner for saved keywords."
            )
            continue
        if name == "google_keyword_planner":
            missing = google_ads_missing_fields()
            payload["status"] = "disconnected"
            payload["connected"] = False
            payload["missing"] = missing
            payload["detail"] = (
                "Keyword Planner is disconnected. Missing: "
                + (", ".join(missing) if missing else "Google Ads credentials")
                + ". A single API key is not enough for search volume or CPC."
            )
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
            "Internal estimates remain available. Volume, CPC, GSC, GA, "
            "and AI mentions stay unavailable until an authorized source is connected. "
            "Google SERP rows and Maps ranks come from SerpAPI when SERP_API_KEY is set."
        ),
    }


def ranking_source_available() -> bool:
    return serpapi_configured()


def volume_source_available() -> bool:
    return google_ads_configured()


def maps_source_available() -> bool:
    return maps_configured()


def gsc_source_available() -> bool:
    return False


def ga_source_available() -> bool:
    return ga_configured()


def ai_source_available() -> bool:
    return ai_source_configured() or serpapi_configured()
