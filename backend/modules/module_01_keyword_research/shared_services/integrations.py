"""External data-source adapters. Missing credentials stay disconnected."""
from __future__ import annotations

from typing import Any

from modules.module_01_keyword_research.shared_services.dataforseo_keywords import (
    dataforseo_configured,
    dataforseo_missing_fields,
)
from modules.module_01_keyword_research.shared_services.gemini import ai_source_configured
from modules.module_01_keyword_research.shared_services.google_ads import (
    google_ads_configured,
    google_ads_missing_fields,
)
from modules.module_01_keyword_research.shared_services.google_analytics import (
    ga_configured,
    ga_missing_fields,
)
from modules.module_01_keyword_research.shared_services.google_search_console import (
    gsc_configured,
    gsc_missing_fields,
)
from modules.module_01_keyword_research.shared_services.serpapi import maps_configured, serpapi_configured
from shared.tavily import tavily_enabled


def integration_status() -> dict[str, Any]:
    """Report whether each external provider is actually configured."""
    providers = {
        "google_search_console": {
            "connected": gsc_configured(),
            "required_env": ["GSC_CLIENT_ID", "GSC_CLIENT_SECRET", "GSC_REFRESH_TOKEN"],
        },
        "google_analytics": {
            "connected": ga_configured(),
            "required_env": ["GA_CLIENT_ID", "GA_CLIENT_SECRET", "GA_REFRESH_TOKEN", "GA_PROPERTY_ID"],
        },
        "serp_rankings": {
            "connected": serpapi_configured() or dataforseo_configured(),
            "required_env": ["SERP_API_KEY", "DATAFORSEO_API_KEY"],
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
        "dataforseo_keyword_volume": {
            "connected": dataforseo_configured(),
            "required_env": ["DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"],
        },
        "google_maps_rankings": {
            "connected": maps_configured() or dataforseo_configured(),
            "required_env": ["SERP_API_KEY", "DATAFORSEO_API_KEY"],
        },
        "ai_search_monitoring": {
            "connected": ai_source_configured() or serpapi_configured(),
            "required_env": ["AI_SEARCH_PROVIDER", "AI_SEARCH_API_KEY"],
        },
        "tavily_web_search": {
            "connected": tavily_enabled(),
            "required_env": ["TAVILY_API_KEY"],
        },
    }
    for name, payload in providers.items():
        if name == "serp_rankings" and payload["connected"]:
            payload["status"] = "connected"
            if serpapi_configured() and dataforseo_configured():
                payload["detail"] = (
                    "SerpAPI and DataForSEO are configured. Rank Tracker, cannibalization, "
                    "and Explorer SERP prefer SerpAPI, then DataForSEO Google organic."
                )
            elif dataforseo_configured():
                payload["detail"] = (
                    "DataForSEO is configured. Live Google organic rankings can be fetched "
                    "for Rank Tracker, cannibalization, and Explorer SERP."
                )
            else:
                payload["detail"] = "SerpAPI is configured. Live Google results can be fetched for any query."
            continue
        if name == "google_maps_rankings" and payload["connected"]:
            payload["status"] = "connected"
            if maps_configured() and dataforseo_configured():
                payload["detail"] = (
                    "SerpAPI and DataForSEO are configured. Map Rank Tracker prefers SerpAPI Google Maps, "
                    "then DataForSEO Google Maps."
                )
            elif dataforseo_configured():
                payload["detail"] = (
                    "DataForSEO is configured. Live Google Maps rankings can be fetched "
                    "for each Map Rank Tracker grid cell."
                )
            else:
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
        if name == "google_search_console" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = (
                "Search Console is configured. Live query, page, device, and country rows can be fetched."
            )
            continue
        if name == "google_search_console":
            missing = gsc_missing_fields()
            payload["status"] = "disconnected"
            payload["connected"] = False
            payload["missing"] = missing
            payload["detail"] = (
                "Search Console is disconnected. Missing: "
                + (", ".join(missing) if missing else "GSC credentials")
                + ". Live GSC rows are not invented."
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
        if name == "dataforseo_keyword_volume" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = (
                "DataForSEO is configured. Keyword Explorer uses Labs Keyword Ideas and "
                "Keyword Overview for ideas, volume, and CPC (~$0.01/request), plus Labs "
                "Keyword Difficulty. Rank Tracker, cannibalization, and Map Rank Tracker "
                "use DataForSEO SERP/Maps when SerpAPI is not connected. Google Ads Keywords "
                "Data stays unused unless DATAFORSEO_USE_GOOGLE_ADS_KEYWORDS is set."
            )
            continue
        if name == "tavily_web_search" and payload["connected"]:
            payload["status"] = "connected"
            payload["detail"] = (
                "Tavily is on as a temporary experiment. It seeds extra URLs into the local crawler "
                "for Module 01 domain/keyword crawls and Module 02 mention search. "
                "It is not Google ranking, volume, CPC, or Ahrefs DR/UR."
            )
            continue
        if name == "tavily_web_search":
            payload["status"] = "disconnected"
            payload["connected"] = False
            payload["detail"] = (
                "Tavily is off. Add TAVILY_API_KEY in backend/.env (and TAVILY_ENABLED=true) "
                "to compare crawl/search speed. This helper will not ship to production."
            )
            continue
        if name == "dataforseo_keyword_volume":
            missing = dataforseo_missing_fields()
            payload["status"] = "disconnected"
            payload["connected"] = False
            payload["missing"] = missing
            payload["detail"] = (
                "DataForSEO is disconnected. Missing: "
                + (", ".join(missing) if missing else "DataForSEO credentials")
                + ". Volume and CPC stay unavailable until login and password or API key are added."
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
            "Google SERP rows and Maps ranks come from SerpAPI when SERP_API_KEY is set, "
            "otherwise from DataForSEO when DATAFORSEO_API_KEY is set."
        ),
    }


def ranking_source_available() -> bool:
    return serpapi_configured() or dataforseo_configured()


def volume_source_available() -> bool:
    return google_ads_configured() or dataforseo_configured()


def maps_source_available() -> bool:
    return maps_configured() or dataforseo_configured()


def gsc_source_available() -> bool:
    return gsc_configured()


def ga_source_available() -> bool:
    return ga_configured()


def ai_source_available() -> bool:
    return ai_source_configured() or serpapi_configured()
