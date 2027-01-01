"""Authority Score & Network Graph from the crawler index."""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.authority.analysis import (
    DISCLAIMER,
    REFERRING_IPS,
    build_network,
    crawler_authority,
)
from modules.module_02_backlinks.dr_ur.ratings import (
    graph_strength,
    inbound_link_rows,
    internal_link_rows,
    normalize_domain,
    outbound_link_rows,
    referring_domain_rows,
    strong_pages,
)
from modules.module_02_backlinks.dr_ur.repository import Module02Error
from modules.module_02_backlinks.shared.harvest import harvest_indexed_links
from shared.crawler.store import get_store


class AuthorityNetworkService:
    async def lookup(self, domain: str) -> dict[str, Any]:
        tracked = normalize_domain(domain)
        if not tracked:
            raise Module02Error("Enter a domain, for example example.com")
        store = get_store()
        if hasattr(store, "list_links_for_host"):
            links = await store.list_links_for_host(tracked)
        else:
            links = await store.list_links()
        referring = referring_domain_rows(links, domain=tracked)
        outbound = outbound_link_rows(links, domain=tracked)
        internal = internal_link_rows(links, domain=tracked)
        inbound = inbound_link_rows(links, domain=tracked)
        pages = strong_pages(links, domain=tracked)
        network = build_network(tracked, links)
        empty = not referring and not outbound["links"] and not internal
        return {
            "status": "ok",
            "domain": tracked,
            "disclaimer": DISCLAIMER,
            "crawler_authority": crawler_authority(links, domain=tracked),
            "internal_graph_strength": graph_strength(links, domain=tracked, metric="internal_graph"),
            "ahrefs_authority_score": {
                "metric": "ahrefs_authority_score",
                "score": None,
                "status": "unlicensed",
                "licensed": False,
                "message": (
                    "Ahrefs Authority Score is not available from a public key or from the crawler. "
                    "The score stays empty and is not invented."
                ),
            },
            "referring_ips": REFERRING_IPS,
            "network": network,
            "profile": {
                "referring_domains": referring,
                "inbound_links": inbound,
                "internal_links": internal,
                "outbound_links": outbound["links"],
                "outbound_domains": outbound["domains"],
                "strong_pages": pages,
                "empty_reason": "no_indexed_links" if empty else None,
            },
        }

    async def crawl(self, domain: str) -> dict[str, Any]:
        tracked = normalize_domain(domain)
        if not tracked:
            raise Module02Error("Enter a domain, for example example.com")
        harvest = await harvest_indexed_links(tracked, discover=True)
        payload = await self.lookup(tracked)
        payload["harvest"] = harvest
        payload["backlink_discovery"] = harvest.get("discovery")
        crawls = harvest.get("crawls") or []
        payload["crawl"] = crawls[0] if crawls else {
            "started": False,
            "pages_indexed": 0,
            "message": harvest.get("reason") or "Crawl did not run.",
        }
        return payload


_service: AuthorityNetworkService | None = None


def get_authority_service() -> AuthorityNetworkService:
    global _service
    if _service is None:
        _service = AuthorityNetworkService()
    return _service


def reset_authority_service() -> None:
    global _service
    _service = None
