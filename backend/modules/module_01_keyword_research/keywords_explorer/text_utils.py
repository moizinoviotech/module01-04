"""Text normalization helpers for keyword processing."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from urllib.parse import urlparse

from shared.crawler.url_normalizer import hostname_of, normalize_url

STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "of", "to", "in",
    "on", "for", "with", "at", "by", "from", "as", "is", "are", "was", "were",
    "be", "been", "being", "this", "that", "these", "those", "it", "its", "into",
    "over", "after", "before", "about", "than", "too", "very", "can", "will",
    "just", "not", "no", "yes", "you", "your", "our", "we", "they", "them",
    "their", "i", "me", "my", "he", "she", "his", "her", "do", "does", "did",
    "have", "has", "had", "up", "out", "off", "again", "further", "once",
}

SEED_MODIFIERS = {
    "best", "top", "cheap", "buy", "review", "reviews", "vs", "versus",
    "guide", "new", "free", "online", "near", "me",
}

TOKEN_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)?", re.UNICODE)
DOMAIN_RE = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$"
)


def normalize_keyword(value: str | None) -> str:
    """Return a lowercase keyword that keeps letters and numbers from any language."""
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = text.replace("_", " ").replace("-", " ")
    cleaned: list[str] = []
    for char in text:
        category = unicodedata.category(char)
        if category[0] in {"L", "N"} or char.isspace() or char == "'":
            cleaned.append(char)
        else:
            cleaned.append(" ")
    return re.sub(r"\s+", " ", "".join(cleaned)).strip()


def tokenize(value: str | None) -> list[str]:
    """Split normalized text into letter/number tokens from any language."""
    return TOKEN_RE.findall(normalize_keyword(value))


TOKEN_VARIANT_GROUPS = (
    frozenset({"glass", "glasses", "eyeglass", "eyeglasses", "sunglass", "sunglasses"}),
    frozenset({"gen", "generation", "generations"}),
)


def token_variants(token: str) -> set[str]:
    """Return a token plus a simple singular/plural/ordinal variant."""
    value = (token or "").strip().lower()
    if not value:
        return set()
    variants = {value}
    if value.endswith("ies") and len(value) > 4:
        variants.add(value[:-3] + "y")
    elif value.endswith("ses") and len(value) > 4:
        variants.add(value[:-2])
    elif value.endswith("s") and not value.endswith("ss") and len(value) > 3:
        variants.add(value[:-1])
    elif not value.endswith("s"):
        variants.add(value + "s")
    if value.isdigit():
        variants.update({f"{value}st", f"{value}nd", f"{value}rd", f"{value}th"})
    elif len(value) > 2 and value[-2:] in {"st", "nd", "rd", "th"} and value[:-2].isdigit():
        variants.add(value[:-2])
    for group in TOKEN_VARIANT_GROUPS:
        if variants & group:
            variants.update(group)
    return variants


def split_compound_token(token: str, vocabulary: set[str] | None = None) -> list[str]:
    """Split a concatenated token when the parts exist in the crawler vocabulary."""
    value = (token or "").strip().lower()
    if not value:
        return []
    vocab = {item.lower() for item in (vocabulary or set()) if item}
    expanded_vocab = set(vocab)
    for item in list(vocab):
        expanded_vocab.update(token_variants(item))
    if value in expanded_vocab or not expanded_vocab:
        return [value]
    for index in range(3, len(value) - 2):
        left, right = value[:index], value[index:]
        left_ok = left in expanded_vocab
        right_parts = split_compound_token(right, expanded_vocab) if right not in expanded_vocab else [right]
        right_ok = right in expanded_vocab or bool(token_variants(right) & expanded_vocab) or (
            len(right_parts) > 1 and all(
                part in expanded_vocab or bool(token_variants(part) & expanded_vocab) for part in right_parts
            )
        )
        if left_ok and right_ok:
            return [left, *right_parts]
    return [value]


def expand_seed_tokens(seed: str | None, vocabulary: set[str] | None = None) -> list[str]:
    """Tokenize a seed and split compound forms such as mobilephone."""
    expanded: list[str] = []
    seen: set[str] = set()
    for token in tokenize(seed):
        for part in split_compound_token(token, vocabulary):
            if part not in seen:
                seen.add(part)
                expanded.append(part)
    return expanded


def token_matches_vocabulary(token: str, vocabulary: set[str]) -> bool:
    """Match a seed token to page tokens, including simple plural variants."""
    page_variants: set[str] = set()
    for item in vocabulary:
        page_variants.update(token_variants(item))
    return bool(token_variants(token) & page_variants)


def seed_token_overlap(
    seed: str | None,
    vocabulary: set[str],
    *,
    seed_vocabulary: set[str] | None = None,
) -> int:
    """Count how many expanded seed tokens appear in a page or keyword vocabulary."""
    tokens = expand_seed_tokens(seed, seed_vocabulary or vocabulary)
    return sum(1 for token in tokens if token_matches_vocabulary(token, vocabulary))


def content_tokens(value: str | None) -> list[str]:
    """Return tokens with stop words removed."""
    return [token for token in tokenize(value) if token not in STOP_WORDS]


def jaccard(left: list[str] | set[str], right: list[str] | set[str]) -> float:
    """Jaccard similarity between two token collections."""
    a = set(left)
    b = set(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def sequence_similarity(left: str, right: str) -> float:
    """Lightweight string similarity used when no local embedding model exists."""
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


_MULTI_PART_TLDS = {
    "co.uk", "org.uk", "ac.uk", "gov.uk",
    "com.au", "net.au", "org.au",
    "co.jp", "com.br", "com.mx", "co.in",
    "com.sg", "com.hk", "co.nz", "co.za",
}


def root_domain(hostname: str | None) -> str:
    """Return the registrable root domain for a hostname."""
    host = (hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    parts = [part for part in host.split(".") if part]
    if len(parts) < 2:
        return host
    suffix = ".".join(parts[-2:])
    if suffix in _MULTI_PART_TLDS and len(parts) >= 3:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def parse_domain_input(value: str | None) -> dict[str, str | bool] | None:
    """Parse a domain or full URL into hostname, root domain, start URL, and path."""
    raw = (value or "").strip()
    if not raw:
        return None
    candidate = raw if "://" in raw else f"https://{raw}"
    normalized = normalize_url(candidate)
    parsed = urlparse(normalized or candidate)
    host = hostname_of(normalized) if normalized else hostname_of(candidate)
    if not host:
        host = (parsed.hostname or "").lower().rstrip(".")
    if not host or not DOMAIN_RE.match(host):
        return None
    path = parsed.path or "/"
    root = root_domain(host)
    return {
        "input": raw,
        "hostname": host,
        "root_domain": root,
        "start_url": normalized or candidate,
        "path": "" if path in {"", "/"} else path.rstrip("/") or path,
        "include_subdomains": host == root or host == f"www.{root}",
    }


def normalize_domain(value: str | None) -> str | None:
    """Validate and normalize a user-supplied domain or URL to a hostname."""
    parsed = parse_domain_input(value)
    return str(parsed["hostname"]) if parsed else None


def url_hostname(value: str | None) -> str:
    """Return the normalized hostname of a URL or bare hostname."""
    raw = (value or "").strip()
    if not raw:
        return ""
    candidate = raw if "://" in raw else f"https://{raw}"
    try:
        return (urlparse(candidate).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def domain_matches(hostname: str | None, requested: str, *, include_subdomains: bool = False) -> bool:
    """Match a crawled hostname to a requested domain, including optional www and subdomains."""
    if not hostname:
        return False
    host = hostname.lower().rstrip(".")
    target = requested.lower().rstrip(".")
    if host == target:
        return True
    if host == f"www.{target}" or target == f"www.{host}":
        return True
    if target.startswith("www.") and host == target[4:]:
        return True
    if include_subdomains:
        root = root_domain(target)
        return host == root or host.endswith(f".{root}")
    return False


def url_matches_domain(value: str | None, requested: str) -> bool:
    """Match a URL's hostname to a requested domain without substring false positives."""
    return domain_matches(url_hostname(value), requested)


def phrase_matches(phrase: str | None, text: str | None) -> bool:
    """Match a normalized phrase on token boundaries, not inside longer words."""
    needle = normalize_keyword(phrase)
    haystack = normalize_keyword(text)
    if not needle or not haystack:
        return False
    return f" {needle} " in f" {haystack} "


def seed_tokens_match(seed: str | None, text: str | None) -> bool:
    """Return True when every seed token appears as a whole token in text."""
    haystack = set(tokenize(text))
    tokens = expand_seed_tokens(seed, haystack)
    if not tokens:
        return False
    return all(token_matches_vocabulary(token, haystack) for token in tokens)


def distinctive_seed_tokens(seed: str | None, vocabulary: set[str] | None = None) -> list[str]:
    """Return seed tokens that carry topical meaning, ignoring ranking modifiers."""
    tokens = expand_seed_tokens(seed, vocabulary) or content_tokens(seed) or tokenize(seed)
    distinctive = [token for token in tokens if token not in SEED_MODIFIERS and token not in STOP_WORDS]
    return distinctive or tokens


def seed_keyword_matches(
    seed: str | None,
    text: str | None,
    vocabulary: set[str] | None = None,
) -> bool:
    """Match a keyword to a seed using distinctive tokens and plural variants."""
    haystack = set(tokenize(text))
    needed = distinctive_seed_tokens(seed, vocabulary or haystack)
    if not needed:
        return False
    return all(token_matches_vocabulary(token, haystack) for token in needed)


def distinctive_token_overlap(
    seed: str | None,
    vocabulary: set[str],
    *,
    seed_vocabulary: set[str] | None = None,
) -> int:
    """Count distinctive seed tokens present in a page or keyword vocabulary."""
    tokens = distinctive_seed_tokens(seed, seed_vocabulary or vocabulary)
    return sum(1 for token in tokens if token_matches_vocabulary(token, vocabulary))
