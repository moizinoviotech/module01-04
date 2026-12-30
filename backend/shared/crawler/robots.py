"""robots.txt fetching, parsing, allow/disallow checks, and crawl-delay."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

FETCHED_SUCCESSFULLY = "fetched_successfully"
NOT_FOUND = "not_found"
TEMPORARILY_UNAVAILABLE = "temporarily_unavailable"
FETCH_ERROR = "fetch_error"
INVALID_RESPONSE = "invalid_response"

TEMPORARY_FETCH_STATES = {TEMPORARILY_UNAVAILABLE, FETCH_ERROR, INVALID_RESPONSE}
CACHEABLE_FETCH_STATES = {FETCHED_SUCCESSFULLY, NOT_FOUND}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class RobotsRule:
    allow: bool
    pattern: str
    length: int


@dataclass
class RobotsGroup:
    agents: list[str] = field(default_factory=list)
    rules: list[RobotsRule] = field(default_factory=list)
    crawl_delay: float | None = None


@dataclass
class RobotsPolicy:
    """Parsed robots.txt rules for one user-agent token."""

    user_agent: str
    groups: list[RobotsGroup] = field(default_factory=list)
    sitemaps: list[str] = field(default_factory=list)
    fetched_ok: bool = True
    allow_all: bool = False
    deny_all: bool = False
    raw_text: str = ""
    fetch_state: str = FETCHED_SUCCESSFULLY
    fetch_error: str | None = None
    status_code: int | None = None

    def crawl_delay(self) -> float | None:
        group = self._best_group()
        if group is None:
            return None
        return group.crawl_delay

    def temporarily_unavailable(self) -> bool:
        return self.fetch_state in TEMPORARY_FETCH_STATES

    def can_fetch(self, url: str) -> bool:
        if self.temporarily_unavailable() or self.deny_all:
            return False
        if self.allow_all:
            return True
        parsed = urlparse(url)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        group = self._best_group()
        if group is None or not group.rules:
            return True
        matched: RobotsRule | None = None
        for rule in group.rules:
            if _rule_matches(rule.pattern, path):
                if matched is None or rule.length > matched.length:
                    matched = rule
                elif rule.length == matched.length and rule.allow:
                    matched = rule
        if matched is None:
            return True
        return matched.allow

    def _best_group(self) -> RobotsGroup | None:
        token = self.user_agent.lower()
        specific: RobotsGroup | None = None
        wildcard: RobotsGroup | None = None
        for group in self.groups:
            agents = [agent.lower() for agent in group.agents]
            if any(token == agent or token.startswith(agent) for agent in agents if agent != "*"):
                specific = _merge_groups(specific, group)
            elif "*" in agents:
                wildcard = _merge_groups(wildcard, group)
        return specific or wildcard


def _merge_groups(existing: RobotsGroup | None, incoming: RobotsGroup) -> RobotsGroup:
    if existing is None:
        return RobotsGroup(
            agents=list(incoming.agents),
            rules=list(incoming.rules),
            crawl_delay=incoming.crawl_delay,
        )
    existing.rules.extend(incoming.rules)
    if incoming.crawl_delay is not None:
        existing.crawl_delay = incoming.crawl_delay
    return existing


def _rule_matches(pattern: str, path: str) -> bool:
    if pattern == "":
        return True
    regex = ""
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char == "*":
            regex += ".*"
        elif char == "$" and index == len(pattern) - 1:
            regex += "$"
        else:
            regex += re.escape(char)
        index += 1
    if not pattern.endswith("$"):
        regex += ".*"
    return re.match("^" + regex, path) is not None


def looks_like_invalid_robots(text: str) -> bool:
    stripped = (text or "").lstrip().lower()
    return stripped.startswith("<!doctype") or stripped.startswith("<html") or stripped.startswith("<head")


def parse_robots_txt(text: str, user_agent: str) -> RobotsPolicy:
    """Parse robots.txt content into a policy for the given user-agent token."""
    if looks_like_invalid_robots(text):
        return RobotsPolicy(
            user_agent=user_agent,
            fetched_ok=False,
            deny_all=False,
            raw_text=text or "",
            fetch_state=INVALID_RESPONSE,
            fetch_error="robots_response_was_html",
        )
    policy = RobotsPolicy(
        user_agent=user_agent,
        raw_text=text or "",
        fetch_state=FETCHED_SUCCESSFULLY,
        fetched_ok=True,
    )
    current = RobotsGroup()
    started = False

    def flush() -> None:
        nonlocal current, started
        if started:
            policy.groups.append(current)
        current = RobotsGroup()
        started = False

    for raw_line in (text or "").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field_name, value = line.split(":", 1)
        field_name = field_name.strip().lower()
        value = value.strip()
        if field_name == "sitemap":
            if value:
                policy.sitemaps.append(value)
            continue
        if field_name == "user-agent":
            if started and current.rules:
                flush()
            elif started and current.agents and not current.rules and current.crawl_delay is None:
                pass
            elif started:
                flush()
            current.agents.append(value)
            started = True
            continue
        if not started:
            continue
        if field_name == "disallow":
            # An empty Disallow value means "allow everything" and is not a match-all rule.
            if value:
                current.rules.append(RobotsRule(allow=False, pattern=value, length=len(value)))
        elif field_name == "allow":
            if value:
                current.rules.append(RobotsRule(allow=True, pattern=value, length=len(value)))
        elif field_name == "crawl-delay":
            try:
                current.crawl_delay = float(value)
            except ValueError:
                continue
    flush()
    return policy


def policy_for_status(status_code: int | None, user_agent: str, error: str | None = None) -> RobotsPolicy:
    """Build a fallback policy from the robots.txt HTTP outcome.

    - 2xx is parsed by the caller
    - 4xx means robots.txt is missing, so crawling is allowed
    - 5xx is temporarily unavailable
    - timeouts, SSL errors, and other fetch errors are fetch_error
    """
    policy = RobotsPolicy(user_agent=user_agent, fetched_ok=False, status_code=status_code, fetch_error=error)
    if status_code is not None and 400 <= status_code < 500:
        policy.allow_all = True
        policy.fetched_ok = True
        policy.fetch_state = NOT_FOUND
        return policy
    if status_code is not None and status_code >= 500:
        policy.fetch_state = TEMPORARILY_UNAVAILABLE
        policy.raw_text = error or f"robots_http_{status_code}"
        return policy
    lowered = (error or "").lower()
    if "timeout" in lowered:
        policy.fetch_state = TEMPORARILY_UNAVAILABLE
    else:
        policy.fetch_state = FETCH_ERROR
    policy.raw_text = error or "robots_fetch_failed"
    return policy


class RobotsCache:
    """In-memory robots.txt cache with a freshness window."""

    def __init__(self, ttl_seconds: int = 86400) -> None:
        self.ttl = timedelta(seconds=ttl_seconds)
        self._entries: dict[str, tuple[datetime, RobotsPolicy]] = {}

    def get(self, origin: str, user_agent: str) -> RobotsPolicy | None:
        key = f"{origin}|{user_agent}"
        entry = self._entries.get(key)
        if not entry:
            return None
        stored_at, policy = entry
        ttl = self.ttl if policy.fetch_state in CACHEABLE_FETCH_STATES else timedelta(seconds=30)
        if _utcnow() - stored_at > ttl:
            return None
        return policy

    def set(self, origin: str, user_agent: str, policy: RobotsPolicy) -> None:
        self._entries[f"{origin}|{user_agent}"] = (_utcnow(), policy)


class RobotsClient:
    """Fetch and evaluate robots.txt using the shared HTTP fetcher."""

    def __init__(self, fetcher: Any, user_agent: str, cache: RobotsCache | None = None) -> None:
        self.fetcher = fetcher
        self.user_agent = user_agent
        self.cache = cache or RobotsCache()

    async def policy_for(self, url: str) -> RobotsPolicy:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        cached = self.cache.get(origin, self.user_agent)
        if cached:
            return cached
        robots_url = f"{origin}/robots.txt"
        result = await self.fetcher.fetch(robots_url, purpose="robots", check_robots=False)
        if result.blocked_reason == "ssrf_blocked":
            policy = RobotsPolicy(
                user_agent=self.user_agent,
                fetched_ok=False,
                fetch_state=FETCH_ERROR,
                fetch_error=result.error or "ssrf_blocked",
                status_code=result.status_code,
            )
        elif result.ok and result.status_code and 200 <= result.status_code < 300:
            policy = parse_robots_txt(result.text, self.user_agent)
            policy.status_code = result.status_code
        else:
            policy = policy_for_status(result.status_code, self.user_agent, result.error)
        if policy.fetch_state not in CACHEABLE_FETCH_STATES:
            logger.warning(
                "robots.txt fetch for %s classified as %s: %s",
                origin,
                policy.fetch_state,
                policy.fetch_error or policy.raw_text,
            )
        self.cache.set(origin, self.user_agent, policy)
        return policy

    async def allowed(self, url: str) -> tuple[bool, RobotsPolicy]:
        policy = await self.policy_for(url)
        return policy.can_fetch(url), policy
