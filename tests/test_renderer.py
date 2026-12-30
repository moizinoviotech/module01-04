"""Tests for optional Playwright rendering and browser SSRF checks."""
import pytest

from shared.crawler.parser import parse_html
from shared.crawler.renderer import FakeRenderer, PageRenderer, html_needs_render
from shared.crawler.runtime import set_renderer
from shared.crawler.safety import TargetBlockedError, validate_public_target


JS_HTML = """
<html>
  <head><title>Rendered</title></head>
  <body>
    <div id="app"></div>
    <script>
      document.getElementById('app').innerHTML = '<h1>Hello JS</h1><a href="/from-js">JS Link</a>';
    </script>
  </body>
</html>
"""


def test_html_needs_render_detects_javascript_shell():
    assert html_needs_render("<html><body><div id='app'></div><script src='/app.js'></script></body></html>")
    assert not html_needs_render("<html><body><h1>Hello world, this is a full page of content.</h1></body></html>")


@pytest.mark.asyncio
async def test_renderer_blocks_private_navigation():
    renderer = PageRenderer(resolver=lambda host: ["1.1.1.1"])
    result = await renderer.render("http://127.0.0.1/", user_agent="SEOPlatformBot/1.0")
    assert result.blocked_reason == "ssrf_blocked"
    await renderer.aclose()


@pytest.mark.asyncio
async def test_fake_renderer_extracts_javascript_generated_links():
    renderer = FakeRenderer(
        {
            "https://example.com/app": """
            <html><head><title>App</title><meta name="description" content="Rendered"></head>
            <body><h1>Hello JS</h1><a href="https://example.com/from-js">JS Link</a></body></html>
            """
        },
        resolver=lambda host: ["1.1.1.1"],
    )
    set_renderer(renderer)
    result = await renderer.render("https://example.com/app", user_agent="SEOPlatformBot/1.0")
    parsed = parse_html(result.text, result.final_url)
    assert parsed.title == "App"
    assert parsed.headings["h1"] == ["Hello JS"]
    assert any(link.url == "https://example.com/from-js" for link in parsed.links)


@pytest.mark.asyncio
async def test_playwright_executes_javascript_and_extracts_links():
    playwright = pytest.importorskip("playwright.async_api")
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.set_content(JS_HTML)
        html = await page.content()
        await browser.close()
    parsed = parse_html(html, "https://example.com/app")
    assert parsed.title == "Rendered"
    assert "Hello JS" in parsed.headings["h1"]
    assert any(link.url.endswith("/from-js") for link in parsed.links)


def test_subresource_private_url_is_rejected():
    with pytest.raises(TargetBlockedError):
        validate_public_target("http://169.254.169.254/latest/meta-data")
    with pytest.raises(TargetBlockedError):
        validate_public_target("http://[::1]/secret")
