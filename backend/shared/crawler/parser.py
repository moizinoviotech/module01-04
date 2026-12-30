"""HTML parsing and on-page metadata extraction."""
from __future__ import annotations

from bs4 import BeautifulSoup

from shared.crawler.models import ParsedImage, ParsedLink, ParsedPage
from shared.crawler.url_normalizer import hostname_of, normalize_url


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html or "", "lxml")


def extract_metadata(html: str, page_url: str) -> ParsedPage:
    """Extract title, description, canonical, headings, images, and links."""
    soup = _soup(html)
    base_tag = soup.find("base", href=True)
    base_url = None
    if base_tag:
        base_url = normalize_url(base_tag.get("href", ""), page_url) or page_url
    resolve_base = base_url or page_url

    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()

    description = ""
    robots_meta = ""
    canonical = None
    for meta in soup.find_all("meta"):
        name = (meta.get("name") or meta.get("property") or "").strip().lower()
        content = (meta.get("content") or "").strip()
        if name in {"description", "og:description"} and not description:
            description = content
        if name == "robots" and content:
            robots_meta = content

    canonical_tag = soup.find("link", rel=lambda value: value and "canonical" in value)
    if canonical_tag and canonical_tag.get("href"):
        canonical = normalize_url(canonical_tag["href"], resolve_base)

    headings: dict[str, list[str]] = {f"h{level}": [] for level in range(1, 7)}
    for level in range(1, 7):
        for heading in soup.find_all(f"h{level}"):
            text = heading.get_text(" ", strip=True)
            if text:
                headings[f"h{level}"].append(text)

    page_host = hostname_of(page_url)
    links: list[ParsedLink] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        normalized = normalize_url(anchor.get("href", ""), resolve_base)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        rel = " ".join(anchor.get("rel") or []).lower()
        links.append(
            ParsedLink(
                url=normalized,
                anchor_text=anchor.get_text(" ", strip=True),
                rel=rel,
                nofollow="nofollow" in rel,
                is_internal=hostname_of(normalized) == page_host,
            )
        )

    stylesheets: list[str] = []
    for link in soup.find_all("link", href=True):
        rel = " ".join(link.get("rel") or []).lower()
        if "stylesheet" in rel:
            normalized = normalize_url(link.get("href", ""), resolve_base)
            if normalized and normalized not in stylesheets:
                stylesheets.append(normalized)

    scripts: list[str] = []
    for script in soup.find_all("script", src=True):
        normalized = normalize_url(script.get("src", ""), resolve_base)
        if normalized and normalized not in scripts:
            scripts.append(normalized)

    images: list[ParsedImage] = []
    seen_images: set[str] = set()
    for image in soup.find_all("img"):
        src = image.get("src") or image.get("data-src") or ""
        normalized = normalize_url(src, resolve_base)
        if not normalized or normalized in seen_images:
            continue
        seen_images.add(normalized)
        images.append(ParsedImage(src=normalized, alt=(image.get("alt") or "").strip()))

    return ParsedPage(
        url=page_url,
        title=title,
        meta_description=description,
        canonical_url=canonical,
        robots_meta=robots_meta,
        headings=headings,
        images=images,
        links=links,
        stylesheets=stylesheets,
        scripts=scripts,
        base_url=base_url,
    )


def parse_html(html: str, page_url: str) -> ParsedPage:
    """Public parser entry point used by both crawlers."""
    return extract_metadata(html, page_url)
