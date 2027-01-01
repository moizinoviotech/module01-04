"""Extract visible page text from crawler HTML for Module 02 analysis."""
from __future__ import annotations

from bs4 import BeautifulSoup

_NOISE_ROLES = {"navigation", "banner", "contentinfo", "complementary", "search"}


def html_to_text(html: str | None) -> str:
    """Extract visible text from crawler HTML without storing a second copy."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]):
        tag.decompose()
    for tag in list(soup.find_all(True)):
        attrs = getattr(tag, "attrs", None) or {}
        role = str(attrs.get("role") or "").strip().lower()
        if role in _NOISE_ROLES:
            tag.decompose()
    return soup.get_text(" ", strip=True)
