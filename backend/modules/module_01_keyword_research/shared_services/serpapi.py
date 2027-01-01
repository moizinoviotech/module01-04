"""Authorized Google SERP lookup through SerpAPI. Never invents organic rows."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv

from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    domain_matches,
    normalize_domain,
    normalize_keyword,
    url_hostname,
)

SERPAPI_ENDPOINT = "https://serpapi.com/search.json"
SERPAPI_LOCATIONS_ENDPOINT = "https://serpapi.com/locations.json"
_LOCATION_CACHE: dict[str, list[dict[str, Any]]] = {}
COUNTRY_NAMES = {
    "US": "United States",
    "GB": "United Kingdom",
    "UK": "United Kingdom",
}
GOOGLE_DOMAINS = {
    "US": "google.com",
    "GB": "google.co.uk",
    "UK": "google.co.uk",
}


class SerpApiError(RuntimeError):
    """Raised when SerpAPI is configured but the live request fails."""


def _load_serp_env() -> None:
    """Pick up SERP keys from backend/.env even if the server started earlier."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def serp_api_key() -> str:
    key = (os.getenv("SERP_API_KEY") or os.getenv("SERPAPI_API_KEY") or "").strip()
    if key:
        return key
    _load_serp_env()
    return (os.getenv("SERP_API_KEY") or os.getenv("SERPAPI_API_KEY") or "").strip()


def serp_provider() -> str:
    provider = (os.getenv("SERP_PROVIDER") or "").strip()
    if not provider:
        _load_serp_env()
        provider = (os.getenv("SERP_PROVIDER") or "serpapi").strip()
    return provider.lower()


def serpapi_configured() -> bool:
    return bool(serp_api_key()) and serp_provider() in {"serpapi", "serp_api", "serp"}


def maps_api_key() -> str:
    key = serp_api_key()
    if key:
        return key
    key = (os.getenv("MAPS_RANK_API_KEY") or "").strip()
    if key:
        return key
    _load_serp_env()
    return (os.getenv("MAPS_RANK_API_KEY") or "").strip() or serp_api_key()


def maps_provider() -> str:
    provider = (os.getenv("MAPS_RANK_PROVIDER") or "").strip().lower()
    if provider:
        return provider
    return serp_provider() or "serpapi"


def maps_configured() -> bool:
    return bool(maps_api_key()) and maps_provider() in {
        "serpapi",
        "serp_api",
        "serp",
        "google_maps",
        "googlemaps",
    }


def country_code(value: str | None) -> str:
    raw = (value or "US").strip()
    if raw.lower() in {"default", ""}:
        return "us"
    if len(raw) == 2:
        return raw.lower()
    aliases = {"united states": "us", "united kingdom": "gb"}
    return aliases.get(raw.lower(), "us")


def google_domain_for(country: str | None, override: str | None = None) -> str:
    if override and override.strip():
        return override.strip().lower()
    return GOOGLE_DOMAINS.get((country or "US").strip().upper(), "google.com")


def location_for(city: str | None = None, country: str | None = None, location: str | None = None) -> str | None:
    if location and location.strip():
        return location.strip()
    country_name = COUNTRY_NAMES.get((country or "").strip().upper())
    city_name = (city or "").strip()
    if city_name and country_name:
        return f"{city_name}, {country_name}"
    if city_name:
        return city_name
    return country_name


def _country_name(country: str | None) -> str | None:
    raw = (country or "").strip()
    if not raw:
        return COUNTRY_NAMES["US"]
    return COUNTRY_NAMES.get(raw.upper()) or raw


def _location_country_code(country: str | None) -> str:
    return country_code(country).upper()


async def lookup_locations(query: str, limit: int = 8) -> list[dict[str, Any]] | None:
    text = (query or "").strip()
    if not text:
        return []
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("SERP_LOCATION_LOOKUP") != "1":
        return None
    cache_key = f"{text.lower()}|{limit}"
    if cache_key in _LOCATION_CACHE:
        return list(_LOCATION_CACHE[cache_key])
    params = {"q": text, "limit": max(1, min(int(limit or 8), 10))}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(SERPAPI_LOCATIONS_ENDPOINT, params=params)
        payload = response.json()
    except Exception:
        return []
    rows = [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []
    _LOCATION_CACHE[cache_key] = rows
    return list(rows)


def choose_canonical_location(
    rows: list[dict[str, Any]],
    *,
    city: str | None = None,
    country: str | None = None,
) -> str | None:
    if not rows:
        return None
    wanted_country = _location_country_code(country)
    in_country = [
        row for row in rows
        if str(row.get("country_code") or "").upper() in {wanted_country, ""}
    ]
    pool = in_country or rows
    city_name = (city or "").strip().lower()
    if city_name:
        cities = [row for row in pool if str(row.get("target_type") or "") == "City"]
        exact = [
            row for row in cities
            if str(row.get("name") or "").strip().lower() == city_name
            or str(row.get("canonical_name") or "").strip().lower().startswith(f"{city_name},")
        ]
        if exact:
            return str(exact[0].get("canonical_name") or exact[0].get("name") or "") or None
        return None
    countries = [row for row in pool if str(row.get("target_type") or "") == "Country"]
    if countries:
        return str(countries[0].get("canonical_name") or countries[0].get("name") or "") or None
    return str(pool[0].get("canonical_name") or pool[0].get("name") or "") or None


async def resolve_search_location(
    *,
    city: str | None = None,
    country: str | None = None,
    location: str | None = None,
) -> dict[str, Any]:
    requested = location_for(city=city, country=country, location=location)
    country_name = _country_name(country)
    city_name = (city or "").strip()
    if not city_name and requested and "," in requested:
        city_name, _, maybe_country = requested.partition(",")
        city_name = city_name.strip()
        country_name = maybe_country.strip() or country_name
    if not requested:
        return {"location": None, "requested": None, "resolved": False, "warning": None}

    queries = [requested]
    if city_name:
        queries.append(city_name)
        if country_name:
            queries.append(f"{city_name}, {country_name}")
    elif country_name:
        queries.append(country_name)

    seen: set[str] = set()
    for query in queries:
        key = query.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        rows = await lookup_locations(query)
        if rows is None:
            return {"location": requested, "requested": requested, "resolved": False, "warning": None}
        canonical = choose_canonical_location(rows, city=city_name or None, country=country or country_name)
        if canonical:
            return {
                "location": canonical,
                "requested": requested,
                "resolved": True,
                "warning": None,
            }

    fallback = None
    if country_name:
        country_rows = await lookup_locations(country_name)
        if country_rows is None:
            return {"location": requested, "requested": requested, "resolved": False, "warning": None}
        fallback = choose_canonical_location(country_rows, country=country or country_name) or country_name
    warning = None
    if city_name and fallback:
        warning = (
            f'City "{city_name}" is not a supported Google location. '
            f'Rankings were collected for {fallback}. Update the city and recheck for a city-level search.'
        )
        return {"location": fallback, "requested": requested, "resolved": False, "warning": warning}
    return {"location": requested, "requested": requested, "resolved": False, "warning": warning}


def _organic_row(item: dict[str, Any], index: int) -> dict[str, Any]:
    link = item.get("link") or item.get("url")
    return {
        "position": item.get("position") or index,
        "title": item.get("title"),
        "url": link,
        "displayed_link": item.get("displayed_link"),
        "snippet": item.get("snippet"),
        "source": item.get("source"),
        "domain": url_hostname(link) or None,
    }


def serp_features_from_payload(payload: dict[str, Any]) -> list[str]:
    features: list[str] = []
    mapping = (
        ("answer_box", "featured_snippet"),
        ("knowledge_graph", "knowledge_graph"),
        ("related_questions", "people_also_ask"),
        ("local_results", "local_pack"),
        ("ads", "ads"),
        ("shopping_results", "shopping"),
        ("inline_videos", "video"),
        ("top_stories", "top_stories"),
        ("twitter_results", "twitter"),
    )
    for key, name in mapping:
        if payload.get(key):
            features.append(name)
    return features


def normalize_serp_payload(payload: dict[str, Any], query: dict[str, Any]) -> dict[str, Any]:
    organic = [
        _organic_row(item, index)
        for index, item in enumerate(payload.get("organic_results") or [], start=1)
        if isinstance(item, dict)
    ]
    related_questions = []
    for item in payload.get("related_questions") or []:
        if isinstance(item, dict):
            related_questions.append(
                {
                    "question": item.get("question") or item.get("title"),
                    "snippet": item.get("snippet"),
                    "url": item.get("link"),
                }
            )
    related_searches = []
    for item in payload.get("related_searches") or []:
        if isinstance(item, dict) and item.get("query"):
            related_searches.append(item["query"])
        elif isinstance(item, str):
            related_searches.append(item)
    ads = []
    for item in payload.get("ads") or []:
        if isinstance(item, dict):
            ads.append(
                {
                    "position": item.get("position"),
                    "title": item.get("title"),
                    "url": item.get("link"),
                    "displayed_link": item.get("displayed_link"),
                    "snippet": item.get("snippet") or item.get("description"),
                }
            )
    local_results = payload.get("local_results")
    if isinstance(local_results, dict):
        local_places = local_results.get("places") or []
    elif isinstance(local_results, list):
        local_places = local_results
    else:
        local_places = []
    return {
        "status": "available",
        "provider": "serpapi",
        "query": query.get("q"),
        "location": query.get("location"),
        "hl": query.get("hl"),
        "gl": query.get("gl"),
        "google_domain": query.get("google_domain"),
        "device": query.get("device"),
        "organic_results": organic,
        "ads": ads,
        "related_questions": related_questions,
        "related_searches": related_searches,
        "local_results": [
            {
                "title": place.get("title"),
                "address": place.get("address"),
                "rating": place.get("rating"),
                "reviews": place.get("reviews"),
            }
            for place in local_places
            if isinstance(place, dict)
        ],
        "features": serp_features_from_payload(payload),
        "featured_snippet": bool(payload.get("answer_box")),
        "local_pack": bool(payload.get("local_results")),
        "search_information": {
            "total_results": (payload.get("search_information") or {}).get("total_results"),
            "query_displayed": (payload.get("search_information") or {}).get("query_displayed"),
        },
        "disclaimer": "Organic rows come from SerpAPI Google Search. Search volume and CPC stay unavailable.",
    }


def find_domain_ranking(organic_results: list[dict[str, Any]], domain: str) -> dict[str, Any] | None:
    hits = find_all_domain_rankings(organic_results, domain)
    return hits[0] if hits else None


def find_all_domain_rankings(organic_results: list[dict[str, Any]], domain: str) -> list[dict[str, Any]]:
    target = normalize_domain(domain) or domain
    hits: list[dict[str, Any]] = []
    for row in organic_results:
        host = row.get("domain") or url_hostname(row.get("url"))
        if domain_matches(host, target, include_subdomains=True):
            hits.append(row)
    return hits


async def fetch_serpapi(params: dict[str, Any]) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                response = await client.get(SERPAPI_ENDPOINT, params=params)
        except httpx.TransportError as exc:
            last_error = exc
            if attempt < 2:
                await asyncio.sleep(0.8 * (attempt + 1))
                continue
            raise SerpApiError(f"SerpAPI request failed ({exc})") from exc
        try:
            payload = response.json()
        except ValueError as exc:
            last_error = exc
            if response.status_code in {429, 502, 503} and attempt < 2:
                await asyncio.sleep(0.8 * (attempt + 1))
                continue
            raise SerpApiError(f"SerpAPI returned a non-JSON response ({response.status_code})") from exc
        if response.status_code in {429, 502, 503} and attempt < 2:
            await asyncio.sleep(0.8 * (attempt + 1))
            continue
        if response.status_code >= 400:
            detail = payload.get("error") if isinstance(payload, dict) else None
            raise SerpApiError(detail or f"SerpAPI request failed ({response.status_code})")
        if not isinstance(payload, dict):
            raise SerpApiError("SerpAPI returned an unexpected payload")
        if payload.get("error"):
            raise SerpApiError(str(payload["error"]))
        return payload
    raise SerpApiError(str(last_error) if last_error else "SerpAPI request failed")


async def search_google(
    q: str,
    *,
    location: str | None = None,
    hl: str = "en",
    gl: str = "us",
    google_domain: str = "google.com",
    device: str | None = None,
    num: int = 10,
    start: int = 0,
) -> dict[str, Any]:
    query_text = (q or "").strip()
    if not query_text:
        raise ValueError("Search query is required")
    request_query = {
        "engine": "google",
        "q": query_text,
        "hl": (hl or "en").strip() or "en",
        "gl": country_code(gl),
        "google_domain": (google_domain or "google.com").strip() or "google.com",
        "num": max(1, min(int(num or 10), 100)),
        "start": max(0, int(start or 0)),
    }
    resolved = await resolve_search_location(location=location)
    resolved_location = resolved.get("location")
    if resolved_location:
        request_query["location"] = resolved_location
    if device in {"desktop", "mobile", "tablet"}:
        request_query["device"] = device
    if not serpapi_configured():
        return {
            "status": "unavailable",
            "provider": "serpapi",
            "query": query_text,
            "location": request_query.get("location"),
            "location_warning": resolved.get("warning"),
            "hl": request_query["hl"],
            "gl": request_query["gl"],
            "google_domain": request_query["google_domain"],
            "device": request_query.get("device"),
            "organic_results": [],
            "ads": [],
            "related_questions": [],
            "related_searches": [],
            "local_results": [],
            "features": [],
            "featured_snippet": None,
            "local_pack": None,
            "search_information": {},
            "message": "SERP_API_KEY is missing. Google results stay unavailable and are not invented.",
            "disclaimer": "Connect SerpAPI to fetch live Google results for any query.",
            "request_preview": f"{SERPAPI_ENDPOINT}?{urlencode({k: v for k, v in request_query.items()})}",
        }
    payload = await fetch_serpapi({**request_query, "api_key": serp_api_key()})
    normalized = normalize_serp_payload(payload, request_query)
    if resolved.get("warning"):
        normalized["location_warning"] = resolved["warning"]
    return normalized


def maps_ll(latitude: float, longitude: float, zoom: str = "15.1z") -> str:
    """Build the SerpAPI Google Maps `ll` value: @lat,lng,zoom."""
    return f"@{float(latitude):.7f},{float(longitude):.7f},{zoom}"


def normalize_maps_local_results(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw = payload.get("local_results")
    if isinstance(raw, dict):
        places = raw.get("places") or []
    elif isinstance(raw, list):
        places = raw
    else:
        places = []
    rows: list[dict[str, Any]] = []
    for index, place in enumerate(places, start=1):
        if not isinstance(place, dict):
            continue
        website = place.get("website") or place.get("link")
        position = place.get("position")
        try:
            rank = int(position) if position is not None else index
        except (TypeError, ValueError):
            rank = index
        rows.append(
            {
                "position": rank,
                "title": place.get("title"),
                "website": website,
                "domain": url_hostname(website) or None,
                "address": place.get("address"),
                "place_id": place.get("place_id"),
                "data_cid": place.get("data_cid"),
                "rating": place.get("rating"),
                "reviews": place.get("reviews"),
            }
        )
    return rows


def _maps_name_matches(title: str | None, business_name: str | None) -> bool:
    wanted = normalize_keyword(business_name)
    found = normalize_keyword(title)
    if not wanted or not found:
        return False
    if wanted == found:
        return True
    padded_title = f" {found} "
    padded_name = f" {wanted} "
    return padded_name in padded_title or padded_title in padded_name


def find_maps_ranking(
    local_results: list[dict[str, Any]],
    *,
    domain: str | None = None,
    business_name: str | None = None,
) -> dict[str, Any] | None:
    """Return the first Google Maps place that matches the tracked business."""
    target = normalize_domain(domain) if domain else None
    wanted_name = (business_name or "").strip() or None
    if not target and not wanted_name:
        return None
    for row in local_results:
        host = row.get("domain") or url_hostname(row.get("website"))
        domain_hit = bool(target and domain_matches(host, target, include_subdomains=True))
        name_hit = bool(wanted_name and _maps_name_matches(row.get("title"), wanted_name))
        if target and domain_hit:
            return row
        if not target and name_hit:
            return row
    return None


async def search_google_maps(
    q: str,
    *,
    latitude: float,
    longitude: float,
    zoom: str = "15.1z",
) -> dict[str, Any]:
    query_text = (q or "").strip()
    if not query_text:
        raise ValueError("Search query is required")
    request_query = {
        "engine": "google_maps",
        "q": query_text,
        "ll": maps_ll(latitude, longitude, zoom),
        "type": "search",
        "hl": "en",
    }
    preview = f"{SERPAPI_ENDPOINT}?{urlencode({k: v for k, v in request_query.items()})}"
    if not maps_configured():
        return {
            "status": "unavailable",
            "provider": "serpapi",
            "engine": "google_maps",
            "query": query_text,
            "ll": request_query["ll"],
            "local_results": [],
            "message": "SERP_API_KEY is missing. Google Maps ranks stay unavailable and are not invented.",
            "request_preview": preview,
        }
    payload = await fetch_serpapi({**request_query, "api_key": maps_api_key()})
    return {
        "status": "available",
        "provider": "serpapi",
        "engine": "google_maps",
        "query": query_text,
        "ll": request_query["ll"],
        "local_results": normalize_maps_local_results(payload),
        "search_information": payload.get("search_information") or {},
        "disclaimer": "Map ranks come from SerpAPI Google Maps local_results. Missing businesses stay unavailable.",
    }


_AI_CHROME = (
    "[Highlight start]",
    "[Highlight end]",
    "Go to product viewer dialog for this item.",
    "Go to product viewer dialog for this item",
)


def _clean_ai_text(value: str) -> str:
    text = value or ""
    for token in _AI_CHROME:
        text = text.replace(token, " ")
    return " ".join(text.split())


def flatten_ai_text_blocks(blocks: list[Any] | None) -> str:
    """Join measured AI answer blocks into plain text. Empty blocks stay empty."""
    lines: list[str] = []

    def walk(items: list[Any] | None) -> None:
        for block in items or []:
            if not isinstance(block, dict):
                continue
            text = _clean_ai_text(str(block.get("snippet") or block.get("text") or ""))
            title = _clean_ai_text(str(block.get("title") or ""))
            if title and title != text:
                lines.append(title)
            if text:
                lines.append(text)
            walk(block.get("text_blocks") or [])
            for item in block.get("list") or []:
                if not isinstance(item, dict):
                    continue
                bit = " ".join(
                    part
                    for part in (
                        _clean_ai_text(str(item.get("title") or "")),
                        _clean_ai_text(str(item.get("snippet") or item.get("text") or "")),
                    )
                    if part
                )
                if bit:
                    lines.append(bit)
                walk(item.get("text_blocks") or [])

    walk(blocks)
    return "\n".join(lines).strip()


def sources_from_ai_references(references: list[Any] | None, *, origin: str) -> list[dict[str, Any]]:
    """Keep only cited URLs that the AI answer actually returned."""
    sources: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ref in references or []:
        if not isinstance(ref, dict):
            continue
        url = str(ref.get("link") or ref.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        sources.append(
            {
                "url": url,
                "title": ref.get("title") or ref.get("source"),
                "origin": origin,
            }
        )
    return sources


def parse_google_ai_answer(payload: dict[str, Any], *, engine: str) -> dict[str, Any] | None:
    """Extract a measured Google AI answer and its cited references."""
    overview = payload.get("ai_overview") if isinstance(payload.get("ai_overview"), dict) else {}
    markdown = str(payload.get("reconstructed_markdown") or overview.get("reconstructed_markdown") or "").strip()
    blocks = payload.get("text_blocks") or overview.get("text_blocks") or []
    references = payload.get("references") or overview.get("references") or []
    flattened = flatten_ai_text_blocks(blocks if isinstance(blocks, list) else [])
    answer = flattened or _clean_ai_text(markdown)
    sources = sources_from_ai_references(references if isinstance(references, list) else [], origin=engine)
    if not answer and not sources:
        return None
    return {
        "status": "available",
        "provider": engine,
        "engine": engine,
        "answer": answer,
        "sources": sources,
        "page_token": overview.get("page_token") or payload.get("page_token"),
    }


async def search_google_ai_answer(q: str) -> dict[str, Any]:
    """Fetch a live Google AI Mode / AI Overview answer with cited sources."""
    query_text = (q or "").strip()
    if not query_text:
        raise ValueError("Search query is required")
    if not serpapi_configured():
        return {
            "status": "unavailable",
            "provider": "google_ai_mode",
            "query": query_text,
            "answer": None,
            "sources": [],
            "message": "SERP_API_KEY is missing. Google AI answers stay unavailable and are not invented.",
        }
    mode_payload = await fetch_serpapi(
        {
            "engine": "google_ai_mode",
            "q": query_text,
            "hl": "en",
            "gl": "us",
            "api_key": serp_api_key(),
        }
    )
    parsed = parse_google_ai_answer(mode_payload, engine="google_ai_mode")
    if parsed and parsed.get("answer"):
        parsed["query"] = query_text
        parsed["disclaimer"] = (
            "Answer text and citations come from Google AI Mode via SerpAPI. Mentions are measured, never invented."
        )
        return parsed
    search_payload = await fetch_serpapi(
        {
            "engine": "google",
            "q": query_text,
            "hl": "en",
            "gl": "us",
            "google_domain": "google.com",
            "api_key": serp_api_key(),
        }
    )
    parsed = parse_google_ai_answer(search_payload, engine="google_ai_overview")
    token = None
    if parsed:
        token = parsed.get("page_token")
    elif isinstance(search_payload.get("ai_overview"), dict):
        token = search_payload["ai_overview"].get("page_token")
    if (not parsed or not parsed.get("answer")) and token:
        overview_payload = await fetch_serpapi(
            {
                "engine": "google_ai_overview",
                "page_token": token,
                "api_key": serp_api_key(),
            }
        )
        parsed = parse_google_ai_answer(overview_payload, engine="google_ai_overview")
    if parsed and (parsed.get("answer") or parsed.get("sources")):
        parsed["query"] = query_text
        parsed["disclaimer"] = (
            "Answer text and citations come from Google AI Overview via SerpAPI. Mentions are measured, never invented."
        )
        return parsed
    return {
        "status": "unavailable",
        "provider": "google_ai_overview",
        "query": query_text,
        "answer": None,
        "sources": [],
        "message": "Google did not return an AI Overview or AI Mode answer for this prompt.",
    }
