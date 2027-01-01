"""Known search and AI crawler directory.

Verification is always against official host domains via reverse DNS, never the
user-agent name alone.
"""
from __future__ import annotations

# token -> official reverse-DNS suffixes (PTR must end with one of these)
KNOWN_BOTS: dict[str, dict[str, object]] = {
    "googlebot": {
        "name": "Googlebot",
        "kind": "search",
        "provider": "Google",
        "hosts": ["googlebot.com", "google.com", "googleusercontent.com"],
    },
    "bingbot": {
        "name": "Bingbot",
        "kind": "search",
        "provider": "Bing",
        "hosts": ["search.msn.com", "bing.com", "microsoft.com"],
    },
    "slurp": {
        "name": "Yahoo Slurp",
        "kind": "search",
        "provider": "Yahoo",
        "hosts": ["yahoo.com", "yahoo.net"],
    },
    "duckduckbot": {
        "name": "DuckDuckBot",
        "kind": "search",
        "provider": "DuckDuckGo",
        "hosts": ["duckduckgo.com"],
    },
    "baiduspider": {
        "name": "Baiduspider",
        "kind": "search",
        "provider": "Baidu",
        "hosts": ["baidu.com", "baidu.jp"],
    },
    "yandexbot": {
        "name": "YandexBot",
        "kind": "search",
        "provider": "Yandex",
        "hosts": ["yandex.com", "yandex.ru", "yandex.net"],
    },
    "applebot": {
        "name": "Applebot",
        "kind": "search",
        "provider": "Apple",
        "hosts": ["apple.com", "applebot.apple.com"],
    },
    "gptbot": {
        "name": "GPTBot",
        "kind": "ai",
        "provider": "OpenAI",
        "hosts": ["openai.com"],
    },
    "oai-searchbot": {
        "name": "OAI-SearchBot",
        "kind": "ai",
        "provider": "OpenAI",
        "hosts": ["openai.com"],
    },
    "chatgpt-user": {
        "name": "ChatGPT-User",
        "kind": "ai",
        "provider": "OpenAI",
        "hosts": ["openai.com"],
    },
    "claudebot": {
        "name": "ClaudeBot",
        "kind": "ai",
        "provider": "Anthropic",
        "hosts": ["anthropic.com"],
    },
    "perplexitybot": {
        "name": "PerplexityBot",
        "kind": "ai",
        "provider": "Perplexity",
        "hosts": ["perplexity.ai"],
    },
    "google-extended": {
        "name": "Google-Extended",
        "kind": "ai",
        "provider": "Google",
        "hosts": ["google.com", "googlebot.com"],
    },
}


def match_claimed_bot(user_agent: str) -> dict[str, object] | None:
    """Find which known bot the user agent claims to be (claim only, no trust)."""
    ua = (user_agent or "").lower()
    if not ua:
        return None
    for token, bot in KNOWN_BOTS.items():
        if token in ua:
            return bot
    return None


def host_matches_bot(hostname: str, bot: dict[str, object]) -> bool:
    host = (hostname or "").lower().rstrip(".")
    if not host:
        return False
    for suffix in bot.get("hosts") or []:
        suffix = str(suffix).lower()
        if host == suffix or host.endswith(f".{suffix}"):
            return True
    return False
