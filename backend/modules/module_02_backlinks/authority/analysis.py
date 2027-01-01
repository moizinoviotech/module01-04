"""Crawler authority and network graph from indexed links.

This is not Ahrefs Authority Score, not Domain Rating, and not Google PageRank.
Referring IPs are withheld: fetched-page host IPs are not backlink referring IPs.
"""
from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlparse

from modules.module_02_backlinks.dr_ur.ratings import (
    INTERNAL_PROVIDER,
    SCALE,
    graph_strength,
    internal_strength,
    normalize_domain,
    normalize_url,
    outbound_link_rows,
    referring_domain_rows,
    _host_matches,
)

AUTHORITY_METHOD = "crawler_authority_v1"
MAX_REFERRING = 12
MAX_OUTBOUND = 12
MAX_PAGES = 8
MAX_EDGES = 40

REFERRING_IPS = {
    "status": "unavailable",
    "count": None,
    "items": [],
    "message": (
        "Referring IPs need a third-party backlink index. "
        "Host IPs of fetched pages are not referring IPs and are not shown."
    ),
}

DISCLAIMER = (
    "Crawler authority is a 0-100 blend of indexed inbound links and the internal site graph. "
    "It is not Ahrefs Authority Score, not Domain Rating, and not Google PageRank. "
    "The network is drawn from this project's crawler store and live-verified hrefs only."
)


def crawler_authority(links: list[dict[str, Any]], *, domain: str) -> dict[str, Any]:
    """Blend inbound-link strength and internal graph. Never labeled as Ahrefs."""
    inbound = internal_strength(links, domain=domain, metric="crawler_authority")
    graph = graph_strength(links, domain=domain, metric="internal_graph")
    scores = [float(item["score"]) for item in (inbound, graph) if item.get("score") is not None]
    signals = dict(inbound.get("signals") or {})
    signals["inbound_score"] = inbound.get("score")
    signals["graph_score"] = graph.get("score")
    base = {
        "metric": "crawler_authority",
        "provider": INTERNAL_PROVIDER,
        "scale": SCALE,
        "licensed": False,
        "method": AUTHORITY_METHOD,
        "signals": signals,
        "disclaimer": DISCLAIMER,
    }
    if not scores:
        return {
            **base,
            "score": None,
            "status": "unavailable",
            "observed_at": None,
        }
    return {
        **base,
        "score": round(sum(scores) / len(scores), 1),
        "status": "estimated",
        "observed_at": inbound.get("observed_at") or graph.get("observed_at"),
    }


def _page_id(url: str) -> str:
    return (normalize_url(url) or url).rstrip("/") or url


def _page_label(url: str) -> str:
    parsed = urlparse(url if "://" in url else f"https://{url}")
    path = parsed.path or "/"
    if path in {"", "/"}:
        return "/"
    return path[:36]


def build_network(domain: str, links: list[dict[str, Any]]) -> dict[str, Any]:
    """Nodes and edges from indexed links touching the tracked domain."""
    tracked = normalize_domain(domain)
    nodes: dict[str, dict[str, Any]] = {
        tracked: {
            "id": tracked,
            "kind": "tracked",
            "label": tracked,
            "inbound": 0,
            "outbound": 0,
        }
    }
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    page_inbound: dict[str, int] = {}

    def ensure(node_id: str, kind: str, label: str) -> dict[str, Any]:
        current = nodes.get(node_id)
        if current is None:
            nodes[node_id] = {
                "id": node_id,
                "kind": kind,
                "label": label,
                "inbound": 0,
                "outbound": 0,
            }
            return nodes[node_id]
        if current["kind"] != "tracked" and kind != current["kind"] and kind in {"referring", "outbound"}:
            current["kind"] = "both"
        return current

    def add_edge(source_id: str, target_id: str, kind: str) -> None:
        key = (source_id, target_id, kind)
        if key in seen_edges or len(edges) >= MAX_EDGES:
            return
        if source_id not in nodes or target_id not in nodes:
            return
        seen_edges.add(key)
        edges.append({"from": source_id, "to": target_id, "kind": kind})

    referring = referring_domain_rows(links, domain=tracked, limit=MAX_REFERRING)
    outbound = outbound_link_rows(links, domain=tracked, limit=MAX_OUTBOUND)

    for row in referring:
        host = str(row.get("referring_domain") or "")
        if not host:
            continue
        node = ensure(host, "referring", host)
        node["inbound"] = int(row.get("inbound_links") or 0)
        nodes[tracked]["inbound"] += int(row.get("inbound_links") or 0)
        add_edge(host, tracked, "inbound")

    for row in outbound.get("domains") or []:
        host = str(row.get("domain") or "")
        if not host:
            continue
        node = ensure(host, "outbound", host)
        node["outbound"] = int(row.get("outbound_links") or 0)
        nodes[tracked]["outbound"] += int(row.get("outbound_links") or 0)
        add_edge(tracked, host, "outbound")

    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(source, tracked) or not _host_matches(target, tracked):
            continue
        target_id = _page_id(target)
        page_inbound[target_id] = page_inbound.get(target_id, 0) + 1

    ranked_pages = sorted(page_inbound.items(), key=lambda item: (-item[1], item[0]))[:MAX_PAGES]
    keep_pages = {page_id for page_id, _ in ranked_pages}
    for page_id, inbound in ranked_pages:
        node = ensure(page_id, "page", _page_label(page_id))
        node["inbound"] = inbound

    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(source, tracked) or not _host_matches(target, tracked):
            continue
        source_id = _page_id(source)
        target_id = _page_id(target)
        if source_id not in keep_pages or target_id not in keep_pages:
            continue
        add_edge(source_id, target_id, "internal")

    placed = layout_nodes(list(nodes.values()))
    return {
        "domain": tracked,
        "nodes": placed,
        "edges": edges,
        "counts": {
            "nodes": len(placed),
            "edges": len(edges),
            "referring_domains": len(referring),
            "outbound_domains": len(outbound.get("domains") or []),
            "internal_pages": len(keep_pages),
        },
    }


def layout_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Place the tracked domain in the center, others on rings."""
    cx, cy = 280.0, 220.0
    groups: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        groups.setdefault(str(node.get("kind") or "other"), []).append(node)

    placed: list[dict[str, Any]] = []

    def ring(items: list[dict[str, Any]], radius: float, start_deg: float, sweep_deg: float) -> None:
        count = len(items)
        if count <= 0:
            return
        for index, item in enumerate(items):
            angle = start_deg if count == 1 else start_deg + sweep_deg * index / (count - 1)
            rad = math.radians(angle)
            placed.append(
                {
                    **item,
                    "x": round(cx + radius * math.cos(rad), 1),
                    "y": round(cy + radius * math.sin(rad), 1),
                }
            )

    for item in groups.get("tracked") or []:
        placed.append({**item, "x": cx, "y": cy})
    ring(groups.get("referring") or [], 170, 200, 140)
    ring(groups.get("outbound") or [], 170, 20, 140)
    ring(groups.get("both") or [], 190, 150, 50)
    ring(groups.get("page") or [], 85, -80, 280)
    return placed
