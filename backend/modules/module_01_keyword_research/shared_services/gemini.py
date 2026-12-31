"""Authorized AI answer lookups through the Gemini API. Never invents answers or mentions."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
SUPPORTED_PROVIDERS = {"gemini"}
DEFAULT_MODEL = "gemini-3.5-flash-lite"
_URL_PATTERN = re.compile(r"https?://[^\s<>\"')\]]+")


class GeminiApiError(RuntimeError):
    """Raised when Gemini is configured but the live request fails."""


def _load_ai_env() -> None:
    """Pick up AI keys from backend/.env even if the server started earlier."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def ai_search_api_key() -> str:
    key = (os.getenv("AI_SEARCH_API_KEY") or "").strip()
    if key:
        return key
    _load_ai_env()
    return (os.getenv("AI_SEARCH_API_KEY") or "").strip()


def ai_search_provider() -> str:
    provider = (os.getenv("AI_SEARCH_PROVIDER") or "").strip()
    if not provider:
        _load_ai_env()
        provider = (os.getenv("AI_SEARCH_PROVIDER") or "gemini").strip()
    return provider.lower()


def ai_search_model() -> str:
    model = (os.getenv("AI_SEARCH_MODEL") or "").strip()
    if not model:
        _load_ai_env()
        model = (os.getenv("AI_SEARCH_MODEL") or DEFAULT_MODEL).strip()
    return model


def ai_source_configured() -> bool:
    return bool(ai_search_api_key()) and ai_search_provider() in SUPPORTED_PROVIDERS


async def fetch_answer(
    prompt: str, *, model: str | None = None
) -> tuple[str, list[dict[str, Any]], str | None, bool]:
    """Ask Gemini a single question and return the answer text plus grounding sources."""
    key = ai_search_api_key()
    if not key:
        raise GeminiApiError("AI_SEARCH_API_KEY is missing")
    name = (model or ai_search_model()).strip() or DEFAULT_MODEL
    url = f"{GEMINI_API_BASE}/{name}:generateContent"
    base_payload: dict[str, Any] = {"contents": [{"parts": [{"text": prompt}]}]}
    data: dict[str, Any] = {}
    status_code = 0
    grounding_note = None
    grounded_ok = False
    for attempt_tools in (True, False):
        payload = dict(base_payload)
        if attempt_tools:
            payload["tools"] = [{"google_search": {}}]
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, params={"key": key}, json=payload)
        status_code = response.status_code
        try:
            data = response.json()
        except ValueError as exc:
            raise GeminiApiError(f"Gemini returned a non-JSON response ({response.status_code})") from exc
        if status_code < 400:
            grounded_ok = attempt_tools
            break
        if not attempt_tools:
            break
        message = data.get("error", {}).get("message") if isinstance(data, dict) else None
        grounding_note = message or f"Grounded request failed ({status_code})"
    if status_code >= 400:
        detail = data.get("error", {}).get("message") if isinstance(data, dict) else None
        raise GeminiApiError(detail or f"Gemini request failed ({status_code})")
    candidates = data.get("candidates") or []
    first = candidates[0] if candidates and isinstance(candidates[0], dict) else {}
    parts = (first.get("content") or {}).get("parts") or []
    answer = "".join(str(part.get("text") or "") for part in parts if isinstance(part, dict)).strip()
    if not answer:
        raise GeminiApiError("Gemini returned an empty answer")
    chunks = (first.get("groundingMetadata") or {}).get("groundingChunks") or []
    sources = [
        {
            "url": (chunk.get("web") or {}).get("uri"),
            "title": (chunk.get("web") or {}).get("title"),
        }
        for chunk in chunks
        if isinstance(chunk, dict) and chunk.get("web")
    ]
    return answer, sources, grounding_note, grounded_ok


def _clean_url(url: str) -> str:
    return (url or "").rstrip(".,);]>\"'")


def sources_from_answer_text(answer: str) -> list[dict[str, Any]]:
    """Measure URLs written directly in the answer text as cited sources."""
    sources = []
    seen: set[str] = set()
    for match in _URL_PATTERN.findall(answer or ""):
        url = _clean_url(match)
        if not url or url in seen:
            continue
        seen.add(url)
        sources.append({"url": url, "title": None, "origin": "answer_text"})
    return sources


def competitor_domains(
    sources: list[dict[str, Any]], domain: str | None, limit: int = 3
) -> str | None:
    """List distinct source domains cited instead of the tracked domain."""
    target = (domain or "").strip().replace("www.", "").lower()
    if not target:
        return None
    seen: list[str] = []
    for source in sources:
        host = (urlparse(str(source.get("url") or "")).hostname or "").lower().replace("www.", "")
        if not host or host == "google.com" or host.endswith(".google.com") or _host_matches(host, target) or host in seen:
            continue
        seen.append(host)
        if len(seen) >= limit:
            break
    return ", ".join(seen) or None


def _host_matches(hostname: str | None, domain: str) -> bool:
    host = (hostname or "").lower().replace("www.", "")
    target = domain.lower().replace("www.", "")
    return bool(target) and (host == target or host.endswith(f".{target}"))


def _contains_term(text: str, term: str) -> bool:
    needle = (term or "").strip()
    if not needle:
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", text or "", flags=re.IGNORECASE) is not None


def detect_mentions(answer: str, brand: str | None = None, domain: str | None = None) -> dict[str, Any]:
    """Measure whether the real answer text mentions the brand or cites the domain."""
    text = answer or ""
    lowered = text.lower()
    brand_text = (brand or "").strip()
    brand_found = _contains_term(text, brand_text)
    domain_text = (domain or "").strip().replace("www.", "").lower()
    cited_url = None
    if domain_text:
        for match in _URL_PATTERN.findall(text):
            url = _clean_url(match)
            if _host_matches(urlparse(url).hostname, domain_text):
                cited_url = cited_url or url
                break
    domain_found = bool(domain_text) and (cited_url is not None or _contains_term(text, domain_text))
    mentioned = brand_found or domain_found
    mention_type = "brand" if brand_found else "citation" if domain_found else "none"
    snippet = None
    anchor = brand_text.lower() if brand_found else domain_text if domain_found else ""
    if anchor:
        index = lowered.find(anchor.lower())
        start = max(0, index - 80)
        end = min(len(text), index + len(anchor) + 140)
        snippet = " ".join(text[start:end].split())
    return {
        "mentioned": mentioned,
        "mention_type": mention_type,
        "brand_found": brand_found,
        "domain_found": domain_found,
        "cited_url": cited_url,
        "snippet": snippet,
    }


def _measure_ai_result(
    *,
    prompt: str,
    answer: str,
    sources: list[dict[str, Any]],
    brand: str | None,
    domain: str | None,
    provider: str,
    model: str | None,
    grounding_note: str | None,
    citation_status: str,
    disclaimer: str,
    message: str | None = None,
) -> dict[str, Any]:
    detection = detect_mentions(answer, brand=brand, domain=domain)
    domain_text = (domain or "").strip().replace("www.", "").lower()
    if domain_text and not detection["domain_found"]:
        for source in sources:
            if _host_matches(urlparse(str(source.get("url") or "")).hostname, domain_text):
                detection["domain_found"] = True
                detection["mentioned"] = True
                detection["mention_type"] = "brand" if detection["brand_found"] else "citation"
                detection["cited_url"] = source.get("url")
                if not detection["snippet"]:
                    detection["snippet"] = source.get("title")
                break
    competitor = competitor_domains(sources, domain_text) if domain_text and not detection["domain_found"] else None
    return {
        "status": "available",
        "provider": provider,
        "model": model,
        "prompt": prompt,
        "answer": answer,
        **detection,
        "competitor": competitor,
        "sources": sources,
        "grounding_note": grounding_note,
        "citation_status": citation_status,
        "message": message,
        "disclaimer": disclaimer,
    }


async def check_ai_answer(prompt: str, brand: str | None = None, domain: str | None = None) -> dict[str, Any]:
    """Fetch a real AI answer and measure mentions from the returned text and citations."""
    from modules.module_01_keyword_research.shared_services.serpapi import (
        SerpApiError,
        search_google_ai_answer,
        serpapi_configured,
    )

    text = (prompt or "").strip()
    if not text:
        raise ValueError("Prompt is required")
    gemini_ready = ai_source_configured()
    serp_ready = serpapi_configured()
    if not gemini_ready and not serp_ready:
        return {
            "status": "unavailable",
            "provider": "gemini",
            "prompt": text,
            "answer": None,
            "mentioned": None,
            "mention_type": None,
            "cited_url": None,
            "snippet": None,
            "sources": [],
            "citation_status": "unavailable",
            "message": "AI_SEARCH_API_KEY is missing. AI answers stay unavailable and are not invented.",
            "disclaimer": "Connect a Gemini API key to run live AI answer checks.",
        }

    grounding_note = None
    gemini_answer = None
    gemini_sources: list[dict[str, Any]] = []
    gemini_error = None
    if gemini_ready:
        try:
            gemini_answer, gemini_sources, grounding_note, grounded_ok = await fetch_answer(text)
            if gemini_sources:
                gemini_sources = [{**source, "origin": "grounding"} for source in gemini_sources]
            elif gemini_answer:
                gemini_sources = sources_from_answer_text(gemini_answer)
            if grounded_ok and gemini_answer:
                return _measure_ai_result(
                    prompt=text,
                    answer=gemini_answer,
                    sources=gemini_sources,
                    brand=brand,
                    domain=domain,
                    provider="gemini",
                    model=ai_search_model(),
                    grounding_note=None,
                    citation_status="available" if gemini_sources else "unavailable",
                    disclaimer="Answer text comes from the Gemini API. Mentions are measured from that text, never invented.",
                )
        except GeminiApiError as exc:
            gemini_error = str(exc)
            grounding_note = grounding_note or gemini_error

    if serp_ready:
        try:
            ai_search = await search_google_ai_answer(text)
        except SerpApiError as exc:
            ai_search = {"status": "unavailable", "message": str(exc), "answer": None, "sources": []}
        if ai_search.get("status") == "available" and ai_search.get("answer"):
            sources = list(ai_search.get("sources") or [])
            if not sources:
                sources = sources_from_answer_text(str(ai_search.get("answer") or ""))
            note = grounding_note
            if gemini_ready and grounding_note:
                note = (
                    "Gemini search grounding was unavailable, so this check used a live Google AI answer. "
                    + grounding_note
                )
            return _measure_ai_result(
                prompt=text,
                answer=str(ai_search.get("answer") or ""),
                sources=sources,
                brand=brand,
                domain=domain,
                provider=str(ai_search.get("provider") or "google_ai_mode"),
                model=None,
                grounding_note=note,
                citation_status="available" if sources else "unavailable",
                disclaimer=str(
                    ai_search.get("disclaimer")
                    or "Answer text and citations come from Google AI search. Mentions are measured, never invented."
                ),
            )

    if gemini_answer:
        sources = gemini_sources or sources_from_answer_text(gemini_answer)
        citation_status = "available" if sources else "unavailable"
        message = None
        if citation_status == "unavailable":
            message = (
                "Gemini returned an answer, but search citations are unavailable. "
                + (grounding_note or "No cited sources were returned.")
            )
        return _measure_ai_result(
            prompt=text,
            answer=gemini_answer,
            sources=sources,
            brand=brand,
            domain=domain,
            provider="gemini",
            model=ai_search_model(),
            grounding_note=grounding_note,
            citation_status=citation_status,
            disclaimer="Answer text comes from the Gemini API. Mentions are measured from that text, never invented.",
            message=message,
        )

    raise GeminiApiError(gemini_error or grounding_note or "AI answer check failed")
