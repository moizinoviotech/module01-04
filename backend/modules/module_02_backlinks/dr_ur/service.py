"""AH-M01 Domain Rating / URL Rating service."""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.dr_ur.ratings import (
    DISCLAIMER,
    canonical_metric_page,
    empty_licensed_score,
    graph_strength,
    inbound_link_rows,
    indexed_page_rows,
    internal_link_rows,
    internal_strength,
    normalize_domain,
    normalize_page,
    outbound_link_rows,
    public_licensed_score,
    referring_domain_rows,
    risk_signal_rows,
    strong_pages,
)
from modules.module_02_backlinks.dr_ur.repository import Module02Error, get_rating_repository
from modules.module_02_backlinks.shared.crawler_links import crawl_domain_links
from modules.module_02_backlinks.shared.discover_backlinks import discover_backlinks
from shared.crawler.store import get_store

LICENSED_SOURCES = {"authorized_import", "licensed_provider", "ahrefs_api", "ahrefs_public", "moz_api"}
NO_CRAWLER_BACKLINKS = (
    "No indexed crawler links for this domain yet. Crawl the site to build its internal "
    "link graph and outbound links. External backlinks come from Ahrefs Site Explorer when "
    "the key allows it, then live-verified hrefs on mention-search pages. Public Ahrefs keys "
    "cannot list backlinks. Scores and rows are not invented."
)


def _url_rating_payload(observation: dict[str, Any] | None, page: str | None) -> dict[str, Any]:
    payload = public_licensed_score(observation, "ur") if page else empty_licensed_score("ur")
    if payload.get("score") is None:
        payload["message"] = (
            "Ahrefs URL Rating needs a paid Site Explorer API key. "
            "A public key cannot fetch UR. Internal page strength and SERP URL position "
            "are not URL Rating. The score stays empty and is not invented."
        )
    return payload


def _history_item(observation: dict[str, Any] | None, metric: str) -> dict[str, Any]:
    payload = public_licensed_score(observation, metric)
    if observation:
        payload["id"] = observation.get("id")
        payload["source"] = observation.get("source")
    return payload


def _score_delta(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any] | None:
    left_score = None if not left else left.get("score")
    right_score = None if not right else right.get("score")
    if left_score is None or right_score is None:
        return None
    return {
        "left": float(left_score),
        "right": float(right_score),
        "delta": round(float(left_score) - float(right_score), 2),
    }


class DomainUrlRatingService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_rating_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise Module02Error(
                "Module 02 tables are missing. Apply database/features/backlinks.sql."
            )
        self._ready = True

    async def lookup(
        self,
        domain: str | None = None,
        url: str | None = None,
        *,
        table_scope: str = "page",
    ) -> dict[str, Any]:
        await self.ensure_ready()
        normalized_domain = normalize_domain(domain or url or "")
        page = canonical_metric_page(url, normalized_domain) if url else None
        if not normalized_domain:
            raise Module02Error("Enter a domain, for example coffee.example")
        store = get_store()
        if hasattr(store, "list_links_for_host"):
            links = await store.list_links_for_host(normalized_domain)
            urls = await store.list_urls_for_host(normalized_domain)
            stored_pages = await store.list_pages_meta_for_host(normalized_domain)
        else:
            links = await store.list_links()
            urls = await store.list_urls()
            stored_pages = await store.list_pages()
        domain_obs = await self.repo.latest_observation("domain", normalized_domain, "dr")
        page_obs = await self.repo.latest_observation("url", page, "ur") if page else None
        referring = referring_domain_rows(links, domain=normalized_domain)
        table_page = None if table_scope == "domain" else page
        inbound = inbound_link_rows(links, domain=normalized_domain, page=table_page)
        internal_links = internal_link_rows(links, domain=normalized_domain, page=table_page)
        outbound = outbound_link_rows(links, domain=normalized_domain)
        pages = strong_pages(links, domain=normalized_domain)
        indexed = indexed_page_rows(urls, stored_pages, domain=normalized_domain)
        risks = risk_signal_rows(links, urls, domain=normalized_domain)
        dr_history = [
            _history_item(item, "dr")
            for item in await self.repo.list_observations("domain", normalized_domain, "dr")
        ]
        ur_history = (
            [_history_item(item, "ur") for item in await self.repo.list_observations("url", page, "ur")]
            if page
            else []
        )
        crawler_empty = not referring and not pages and not internal_links and not outbound["links"] and not indexed
        return {
            "domain": normalized_domain,
            "url": page,
            "disclaimer": DISCLAIMER,
            "domain_rating": public_licensed_score(domain_obs, "dr"),
            "url_rating": _url_rating_payload(page_obs, page),
            "internal_domain_strength": internal_strength(links, domain=normalized_domain, metric="domain_strength"),
            "internal_page_strength": internal_strength(links, page=page, metric="page_strength") if page else None,
            "internal_graph_strength": graph_strength(links, domain=normalized_domain, metric="internal_graph"),
            "internal_page_graph_strength": (
                graph_strength(links, domain=normalized_domain, page=page, metric="page_graph") if page else None
            ),
            "crawler_profile": {
                "referring_domains": referring,
                "inbound_links": inbound,
                "internal_links": internal_links,
                "outbound_links": outbound["links"],
                "outbound_domains": outbound["domains"],
                "strong_pages": pages,
                "indexed_pages": indexed,
                "risk_signals": risks,
                "empty_reason": "no_crawler_backlinks" if crawler_empty else None,
                "empty_message": NO_CRAWLER_BACKLINKS if crawler_empty else None,
            },
            "observation_history": {
                "dr": dr_history,
                "ur": ur_history,
            },
        }

    async def crawl(self, domain: str, url: str | None = None) -> dict[str, Any]:
        await self.ensure_ready()
        normalized_domain = normalize_domain(domain or url or "")
        if not normalized_domain:
            raise Module02Error("Enter a domain, for example coffee.example")
        start = url or domain
        page = canonical_metric_page(url or domain, normalized_domain)
        crawl = await crawl_domain_links(normalized_domain, start_url=start)
        ahrefs_refresh = None
        try:
            from modules.module_02_backlinks.ahrefs.client import ahrefs_configured
            from modules.module_02_backlinks.ahrefs.service import harvest_ahrefs_profile

            if ahrefs_configured():
                ahrefs_refresh = await harvest_ahrefs_profile(normalized_domain, page)
        except Exception as exc:  # noqa: BLE001
            ahrefs_refresh = {
                "status": "unavailable",
                "provider": "ahrefs",
                "message": f"Ahrefs harvest failed ({exc.__class__.__name__}). Backlinks stay empty and are not invented.",
            }
        try:
            discovery = await discover_backlinks(normalized_domain, page_url=page)
        except Exception as exc:  # noqa: BLE001
            discovery = {
                "started": False,
                "domain": normalized_domain,
                "verified_links": 0,
                "message": f"Backlink discovery failed ({exc.__class__.__name__}). Links stay empty and are not invented.",
            }
        payload = await self.lookup(domain=normalized_domain, url=page, table_scope="domain")
        payload["crawl"] = crawl
        payload["backlink_discovery"] = discovery
        payload["ahrefs"] = ahrefs_refresh
        payload["serp_domain_presence"] = discovery.get("serp_domain_presence")
        payload["serp_url_presence"] = discovery.get("serp_url_presence")
        if discovery.get("message") or (ahrefs_refresh or {}).get("message"):
            crawl["message"] = " ".join(
                part
                for part in (
                    crawl.get("message"),
                    (ahrefs_refresh or {}).get("message"),
                    discovery.get("message"),
                )
                if part
            )
        return payload

    async def compare(
        self,
        left: str,
        right: str,
        *,
        left_url: str | None = None,
        right_url: str | None = None,
    ) -> dict[str, Any]:
        left_payload = await self.lookup(domain=left, url=left_url)
        right_payload = await self.lookup(domain=right, url=right_url)
        licensed_dr = _score_delta(left_payload.get("domain_rating"), right_payload.get("domain_rating"))
        licensed_ur = _score_delta(left_payload.get("url_rating"), right_payload.get("url_rating"))
        internal_domain = _score_delta(
            left_payload.get("internal_domain_strength"),
            right_payload.get("internal_domain_strength"),
        )
        internal_page = _score_delta(
            left_payload.get("internal_page_strength"),
            right_payload.get("internal_page_strength"),
        )
        winner = None
        if licensed_dr:
            if licensed_dr["delta"] > 0:
                winner = {"metric": "licensed_dr", "side": "left", "domain": left_payload["domain"]}
            elif licensed_dr["delta"] < 0:
                winner = {"metric": "licensed_dr", "side": "right", "domain": right_payload["domain"]}
            else:
                winner = {"metric": "licensed_dr", "side": "tie"}
        return {
            "disclaimer": DISCLAIMER,
            "left": left_payload,
            "right": right_payload,
            "delta": {
                "licensed_dr": licensed_dr,
                "licensed_ur": licensed_ur,
                "internal_domain_strength": internal_domain,
                "internal_page_strength": internal_page,
            },
            "winner": winner,
        }

    async def history(self, domain: str | None = None, url: str | None = None) -> dict[str, Any]:
        payload = await self.lookup(domain=domain, url=url)
        return {
            "domain": payload["domain"],
            "url": payload["url"],
            "observation_history": payload["observation_history"],
        }

    async def import_observation(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self.ensure_ready()
        source = str(payload.get("source") or "").strip()
        if source not in LICENSED_SOURCES:
            raise Module02Error(
                "Licensed DR/UR rows need an authorized source such as authorized_import."
            )
        licensed = bool(payload.get("licensed"))
        score = payload.get("score")
        if licensed and score is None:
            raise Module02Error("A licensed observation needs a numeric score.")
        if not licensed and score is not None:
            raise Module02Error("Unlicensed scores are withheld and cannot be stored.")
        metric = str(payload.get("metric") or "").strip().lower()
        if metric not in {"dr", "ur"}:
            raise Module02Error("metric must be dr or ur")
        target_type = "domain" if metric == "dr" else "url"
        raw_target = payload.get("target") or payload.get("domain") or payload.get("url")
        target = normalize_domain(raw_target) if metric == "dr" else normalize_page(raw_target)
        if not target:
            raise Module02Error("A domain or URL target is required")
        provider = str(payload.get("provider") or "").strip()
        if licensed and not provider:
            raise Module02Error("A licensed observation needs a provider name.")
        saved = await self.repo.save_observation(
            target_type=target_type,
            target=target,
            metric=metric,
            score=float(score) if score is not None else None,
            status="available" if licensed else "unlicensed",
            provider=provider or None,
            scale=payload.get("scale") or "0-100",
            licensed=licensed,
            source=source,
            observed_at=payload.get("observed_at"),
        )
        return public_licensed_score(saved, metric)


_service: DomainUrlRatingService | None = None


def get_domain_url_rating_service() -> DomainUrlRatingService:
    global _service
    if _service is None:
        _service = DomainUrlRatingService()
    return _service


def reset_domain_url_rating_service() -> None:
    global _service
    _service = None
