"""Process-wide crawler runtime objects that tests can replace."""
from __future__ import annotations

from typing import Any

from config import settings
from shared.crawler.fetcher import HttpFetcher
from shared.crawler.renderer import PageRenderer
from shared.crawler.safety import resolve_hostname
from shared.crawler.store import get_store, reset_store

_resolver = resolve_hostname
_fetchers: dict[str, Any] = {}
_renderer: Any = None


def get_resolver():
    return _resolver


def set_resolver(resolver) -> None:
    global _resolver
    _resolver = resolver


def get_fetcher(kind: str = "global") -> Any:
    if kind in _fetchers:
        return _fetchers[kind]
    user_agent = (
        settings.global_user_agent if kind == "global" else settings.site_audit_user_agent
    )
    fetcher = HttpFetcher(user_agent=user_agent, resolver=_resolver)
    _fetchers[kind] = fetcher
    return fetcher


def set_fetcher(kind: str, fetcher: Any) -> None:
    _fetchers[kind] = fetcher


def get_renderer() -> Any:
    global _renderer
    if _renderer is None:
        _renderer = PageRenderer(resolver=_resolver)
    return _renderer


def set_renderer(renderer: Any) -> None:
    global _renderer
    _renderer = renderer


def reset_runtime() -> None:
    global _resolver, _renderer
    _resolver = resolve_hostname
    _fetchers.clear()
    _renderer = None
    reset_store()
    get_store()
