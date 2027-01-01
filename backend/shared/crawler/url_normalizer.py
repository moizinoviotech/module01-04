"""URL normalization, validation, and duplicate-key generation."""
from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlparse, urlunparse

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {80, 443}
TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "gbraid",
    "wbraid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "yclid",
    "srsltid",
    "_ga",
    "_gl",
}
TRACKING_PREFIXES = ("utm_",)
SKIP_PREFIXES = ("javascript:", "mailto:", "tel:", "data:", "ftp:", "file:", "blob:")
UNRESERVED_SAFE = "-._~"
_PERCENT_RE = re.compile(r"%[0-9A-Fa-f]{2}")


def _is_tracking_param(name: str) -> bool:
    lowered = name.lower()
    return lowered in TRACKING_PARAMS or lowered.startswith(TRACKING_PREFIXES)


def _decode_unreserved(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        char = chr(int(match.group(0)[1:], 16))
        if char.isalnum() or char in UNRESERVED_SAFE:
            return char
        return match.group(0).upper()

    return _PERCENT_RE.sub(replace, value)


def _normalize_path(path: str) -> str:
    if not path:
        return "/"
    trailing_slash = path.endswith("/") and path != "/"
    parts: list[str] = []
    for segment in path.split("/"):
        if segment in {"", "."}:
            continue
        if segment == "..":
            if parts:
                parts.pop()
            continue
        decoded = unquote(segment)
        encoded = quote(decoded, safe=UNRESERVED_SAFE + "!$&'()*+,;=:@")
        parts.append(_decode_unreserved(encoded))
    normalized = "/" + "/".join(parts)
    if trailing_slash and normalized != "/":
        normalized += "/"
    return normalized or "/"


def _normalize_query(query: str) -> str:
    if not query:
        return ""
    pairs = [
        (key, value)
        for key, value in parse_qsl(query, keep_blank_values=True)
        if not _is_tracking_param(key)
    ]
    pairs.sort(key=lambda item: (item[0], item[1]))
    return urlencode(pairs, doseq=True)


def normalize_url(raw_url: str, base_url: str | None = None) -> str | None:
    """Return a canonical HTTP(S) URL, or None if the value is not crawlable.

    Normalization steps:
    - resolve relative URLs against an optional base
    - accept only http/https
    - reject credentials in the URL
    - lowercase scheme and host, encode IDN hosts as punycode
    - drop default ports and fragments
    - collapse `.` / `..` path segments
    - remove common tracking query parameters and sort the rest
    """
    if not raw_url or not isinstance(raw_url, str):
        return None
    candidate = raw_url.strip()
    if not candidate or candidate.startswith("#"):
        return None
    lowered = candidate.lower()
    if lowered.startswith(SKIP_PREFIXES):
        return None
    if base_url:
        candidate = urljoin(base_url, candidate)
    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        return None
    if parsed.username or parsed.password:
        return None
    host = parsed.hostname
    if not host:
        return None
    try:
        host = host.encode("idna").decode("ascii").lower().rstrip(".")
    except (UnicodeError, UnicodeDecodeError):
        return None
    if not host:
        return None
    port = parsed.port
    if port is not None and port not in ALLOWED_PORTS:
        return None
    if port is None or (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        netloc = host
    else:
        netloc = f"{host}:{port}"
    path = _normalize_path(parsed.path or "/")
    query = _normalize_query(parsed.query)
    return urlunparse((scheme, netloc, path, "", query, ""))


def url_fingerprint(normalized_url: str) -> str:
    """Stable hash used as a duplicate-detection key."""
    return hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()


def hostname_of(url: str) -> str | None:
    parsed = urlparse(url)
    if not parsed.hostname:
        return None
    try:
        return parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    except (UnicodeError, UnicodeDecodeError):
        return None


def origin_of(url: str) -> str | None:
    normalized = normalize_url(url)
    if not normalized:
        return None
    parsed = urlparse(normalized)
    return f"{parsed.scheme}://{parsed.netloc}"


def is_same_host(url: str, host: str, include_subdomains: bool = False) -> bool:
    current = hostname_of(url)
    target = host.lower().rstrip(".")
    if not current:
        return False
    if current == target:
        return True
    return include_subdomains and current.endswith("." + target)


def is_homepage(url: str) -> bool:
    normalized = normalize_url(url)
    if not normalized:
        return False
    parsed = urlparse(normalized)
    return parsed.path in {"", "/"} and not parsed.query
