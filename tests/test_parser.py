"""Tests for HTML parsing, metadata, and link extraction."""
from shared.crawler.parser import parse_html
from shared.crawler.url_discovery import discover_from_page, parse_sitemap


HTML = """
<html>
  <head>
    <title> Sample Page </title>
    <meta name="description" content="A short summary">
    <link rel="canonical" href="/canonical">
    <base href="https://example.com/dir/">
  </head>
  <body>
    <h1>Main heading</h1>
    <h2>Section</h2>
    <a href="page.html">Relative</a>
    <a href="https://example.com/page.html">Duplicate</a>
    <a href="https://other.test/x" rel="nofollow">External</a>
    <img src="img.png" alt="Diagram">
    <img src="blank.png">
  </body>
</html>
"""


def test_parser_extracts_metadata_links_and_images():
    parsed = parse_html(HTML, "https://example.com/dir/index.html")
    assert parsed.title == "Sample Page"
    assert parsed.meta_description == "A short summary"
    assert parsed.canonical_url == "https://example.com/canonical"
    assert parsed.headings["h1"] == ["Main heading"]
    assert parsed.headings["h2"] == ["Section"]
    assert any(image.src.endswith("/dir/img.png") and image.alt == "Diagram" for image in parsed.images)
    urls = [link.url for link in parsed.links]
    assert "https://example.com/dir/page.html" in urls
    assert urls.count("https://example.com/dir/page.html") == 1


def test_discovery_skips_nofollow_and_splits_external_links():
    parsed = parse_html(HTML, "https://example.com/dir/index.html")
    internal, external = discover_from_page(
        parsed,
        scope=lambda url: "example.com" in url,
        follow_nofollow=False,
    )
    assert "https://example.com/dir/page.html" in internal
    assert "https://other.test/x" not in internal
    assert "https://other.test/x" not in external


def test_parser_extracts_stylesheets_and_scripts():
    parsed = parse_html(
        """
        <html><head>
          <link rel="stylesheet" href="/app.css">
          <script src="/app.js"></script>
        </head><body></body></html>
        """,
        "https://example.com/",
    )
    assert "https://example.com/app.css" in parsed.stylesheets
    assert "https://example.com/app.js" in parsed.scripts


def test_parse_sitemap_and_index():
    pages, nested = parse_sitemap(
        """
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://example.com/a</loc></url>
        </urlset>
        """
    )
    assert pages == ["https://example.com/a"]
    assert nested == []
    pages, nested = parse_sitemap(
        """
        <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <sitemap><loc>https://example.com/sitemap-1.xml</loc></sitemap>
        </sitemapindex>
        """
    )
    assert pages == []
    assert nested == ["https://example.com/sitemap-1.xml"]
