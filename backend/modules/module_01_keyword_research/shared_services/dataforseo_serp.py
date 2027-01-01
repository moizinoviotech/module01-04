"""DataForSEO live Google organic and Maps SERP. Never invents rankings."""
from __future__ import annotations

from typing import Any

from modules.module_01_keyword_research.keywords_explorer.text_utils import url_hostname
from modules.module_01_keyword_research.shared_services.dataforseo_keywords import (
    DataForSeoApiError,
    _post_dataforseo,
    dataforseo_configured,
    dataforseo_language_code,
    dataforseo_location_code,
    dataforseo_missing_fields,
)

DATAFORSEO_ORGANIC_URL = "https://api.dataforseo.com/v3/serp/google/organic/live/regular"
DATAFORSEO_MAPS_URL = "https://api.dataforseo.com/v3/serp/google/maps/live/advanced"


def _item_type(item: dict[str, Any]) -> str:
    return str(item.get("type") or "").lower()


def parse_dataforseo_organic(payload: Any, *, query: str) -> dict[str, Any]:
    organic: list[dict[str, Any]] = []
    related_questions: list[dict[str, Any]] = []
    features: list[str] = []
    featured_snippet = False
    local_pack = False
    tasks = payload.get("tasks") if isinstance(payload, dict) else []
    if not isinstance(tasks, list):
        tasks = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        for result in task.get("result") or []:
            if not isinstance(result, dict):
                continue
            for item in result.get("items") or []:
                if not isinstance(item, dict):
                    continue
                kind = _item_type(item)
                if kind == "organic":
                    url = item.get("url")
                    position = item.get("rank_group") or item.get("rank_absolute")
                    try:
                        rank = int(position) if position is not None else len(organic) + 1
                    except (TypeError, ValueError):
                        rank = len(organic) + 1
                    organic.append(
                        {
                            "position": rank,
                            "title": item.get("title"),
                            "url": url,
                            "displayed_link": item.get("breadcrumb") or url,
                            "snippet": item.get("description"),
                            "domain": item.get("domain") or url_hostname(url),
                        }
                    )
                elif kind in {"featured_snippet", "answer_box"}:
                    featured_snippet = True
                    if "featured_snippet" not in features:
                        features.append("featured_snippet")
                elif kind in {"people_also_ask", "people_also_ask_element"}:
                    if "people_also_ask" not in features:
                        features.append("people_also_ask")
                    question = item.get("title") or item.get("question")
                    if question:
                        related_questions.append({"question": question, "snippet": item.get("description"), "url": item.get("url")})
                    for extra in item.get("items") or []:
                        if isinstance(extra, dict) and extra.get("title"):
                            related_questions.append(
                                {
                                    "question": extra.get("title"),
                                    "snippet": extra.get("description") or extra.get("snippet"),
                                    "url": extra.get("url"),
                                }
                            )
                elif kind in {"local_pack", "local_pack_item", "map"}:
                    local_pack = True
                    if "local_pack" not in features:
                        features.append("local_pack")
                elif kind and kind not in features:
                    features.append(kind)
    return {
        "status": "available" if organic else "unavailable",
        "provider": "dataforseo",
        "query": query,
        "organic_results": organic,
        "ads": [],
        "related_questions": related_questions,
        "related_searches": [],
        "local_results": [],
        "features": features,
        "featured_snippet": featured_snippet,
        "local_pack": local_pack,
        "search_information": {},
        "message": None if organic else (
            "DataForSEO returned no organic Google results. Positions stay empty and are not invented."
        ),
        "disclaimer": (
            "Organic rows come from DataForSEO Google organic SERP. Missing rankings stay unavailable."
        ),
    }


def parse_dataforseo_maps(payload: Any, *, query: str) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    tasks = payload.get("tasks") if isinstance(payload, dict) else []
    if not isinstance(tasks, list):
        tasks = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        for result in task.get("result") or []:
            if not isinstance(result, dict):
                continue
            for item in result.get("items") or []:
                if not isinstance(item, dict):
                    continue
                url = item.get("url") or item.get("website")
                position = item.get("rank_group") or item.get("rank_absolute")
                try:
                    rank = int(position) if position is not None else len(rows) + 1
                except (TypeError, ValueError):
                    rank = len(rows) + 1
                rating = item.get("rating")
                rating_value = rating.get("value") if isinstance(rating, dict) else rating
                rows.append(
                    {
                        "position": rank,
                        "title": item.get("title"),
                        "website": url,
                        "domain": item.get("domain") or url_hostname(url),
                        "address": item.get("address"),
                        "place_id": item.get("place_id"),
                        "rating": rating_value,
                        "reviews": (rating.get("votes_count") if isinstance(rating, dict) else None),
                    }
                )
    return {
        "status": "available" if rows else "unavailable",
        "provider": "dataforseo",
        "engine": "google_maps",
        "query": query,
        "local_results": rows,
        "message": None if rows else (
            "DataForSEO returned no Google Maps results. Map ranks stay empty and are not invented."
        ),
        "disclaimer": (
            "Map ranks come from DataForSEO Google Maps SERP. Missing businesses stay unavailable."
        ),
    }


async def search_google_dataforseo(
    q: str,
    *,
    market: str | None = None,
    language: str | None = None,
    device: str | None = None,
    num: int = 10,
) -> dict[str, Any]:
    query = (q or "").strip()
    if not query:
        raise ValueError("Search query is required")
    if not dataforseo_configured():
        missing = dataforseo_missing_fields()
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "query": query,
            "organic_results": [],
            "ads": [],
            "related_questions": [],
            "related_searches": [],
            "local_results": [],
            "features": [],
            "featured_snippet": False,
            "local_pack": False,
            "message": (
                "DataForSEO credentials are missing. Google rankings stay unavailable "
                "and are not invented. Add " + ", ".join(missing) + " in backend/.env."
            ),
        }
    body: dict[str, Any] = {
        "keyword": query,
        "location_code": dataforseo_location_code(market),
        "language_code": language or dataforseo_language_code(),
        "depth": max(10, min(int(num or 10), 100)),
    }
    if device in {"desktop", "mobile"}:
        body["device"] = device
    try:
        payload = await _post_dataforseo(DATAFORSEO_ORGANIC_URL, body)
    except DataForSeoApiError as exc:
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "query": query,
            "organic_results": [],
            "ads": [],
            "related_questions": [],
            "related_searches": [],
            "local_results": [],
            "features": [],
            "featured_snippet": False,
            "local_pack": False,
            "message": f"DataForSEO organic SERP is unavailable ({exc}). Positions stay empty and are not invented.",
        }
    result = parse_dataforseo_organic(payload, query=query)
    result["hl"] = body["language_code"]
    result["gl"] = str(market or "").upper() or "US"
    result["device"] = body.get("device")
    return result


async def search_google_maps_dataforseo(
    q: str,
    *,
    latitude: float,
    longitude: float,
    zoom: int = 15,
) -> dict[str, Any]:
    query = (q or "").strip()
    if not query:
        raise ValueError("Search query is required")
    coordinate = f"{float(latitude):.7f},{float(longitude):.7f},{int(zoom)}z"
    if not dataforseo_configured():
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "engine": "google_maps",
            "query": query,
            "ll": coordinate,
            "local_results": [],
            "message": "DataForSEO credentials are missing. Google Maps ranks stay unavailable and are not invented.",
        }
    try:
        payload = await _post_dataforseo(
            DATAFORSEO_MAPS_URL,
            {
                "keyword": query,
                "location_coordinate": coordinate,
                "language_code": dataforseo_language_code(),
            },
        )
    except DataForSeoApiError as exc:
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "engine": "google_maps",
            "query": query,
            "ll": coordinate,
            "local_results": [],
            "message": f"DataForSEO Google Maps SERP is unavailable ({exc}). Ranks stay empty and are not invented.",
        }
    result = parse_dataforseo_maps(payload, query=query)
    result["ll"] = coordinate
    return result
