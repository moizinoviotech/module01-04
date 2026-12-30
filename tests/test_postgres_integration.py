"""Real PostgreSQL integration tests against the configured Supabase project."""
from __future__ import annotations

from urllib.parse import urlparse
from uuid import uuid4

import pytest

from config import settings
from shared.crawler.statuses import FETCHED_SUCCESSFULLY
from shared.crawler.store import PostgresStore
from shared.database.connection import ping_sync, project_ref_from_settings

pytestmark = pytest.mark.skipif(
    not settings.DATABASE_URL or "qglahvasgmsdxnaxiltc" not in (settings.DATABASE_URL + settings.SUPABASE_URL),
    reason="Configured database is not the application Supabase project",
)


def test_application_points_at_qglahvasgmsdxnaxiltc():
    assert project_ref_from_settings() == "qglahvasgmsdxnaxiltc"
    host = urlparse(settings.SUPABASE_URL).hostname
    assert host == "qglahvasgmsdxnaxiltc.supabase.co"


def test_windows_sync_postgres_ping_and_transaction():
    health = ping_sync()
    assert health["ok"] is True
    assert health["project_ref"] == "qglahvasgmsdxnaxiltc"
    import psycopg
    from psycopg.rows import dict_row

    marker = f"https://integration.test/{uuid4()}"
    with psycopg.connect(settings.DATABASE_URL, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO urls (normalized_url, crawl_status) VALUES (%s, %s) RETURNING id",
                (marker, "queued"),
            )
            row = cur.fetchone()
            assert row and row["id"]
            cur.execute("DELETE FROM urls WHERE normalized_url = %s", (marker,))
        conn.commit()
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM urls WHERE normalized_url = %s", (marker,))
            assert cur.fetchone() is None


@pytest.mark.asyncio
async def test_postgres_store_windows_queries_and_url_fields():
    store = PostgresStore(settings.DATABASE_URL)
    assert await store.tables_ready() is True
    url = f"https://integration.test/{uuid4()}"
    await store.upsert_url(
        url,
        hostname="integration.test",
        scheme="https",
        crawl_status=FETCHED_SUCCESSFULLY,
        last_http_status=200,
        error_count=4,
        is_seed=True,
        inlink_count=6,
        depth=1,
    )
    row = await store.get_url(url)
    assert row["last_http_status"] == 200
    assert row["error_count"] == 4
    assert row["is_seed"] is True
    assert row["inlink_count"] == 6
    await store.upsert_url(url, crawl_status="discovered")
    preserved = await store.get_url(url)
    assert preserved["crawl_status"] == FETCHED_SUCCESSFULLY
    await store.upsert_url(url, last_http_status=301, error_count=5, inlink_count=8)
    updated = await store.get_url(url)
    assert updated["last_http_status"] == 301
    assert updated["error_count"] == 5
    assert updated["inlink_count"] == 8
    await store._execute("DELETE FROM urls WHERE normalized_url = %s", (url,))


@pytest.mark.asyncio
async def test_postgres_queue_dedup_and_recrawl():
    store = PostgresStore(settings.DATABASE_URL)
    url = f"https://integration.test/queue-{uuid4()}"
    first = await store.enqueue(
        queue_name="global",
        normalized_url=url,
        priority=1,
        depth=0,
        source_crawler="SEOPlatformBot",
    )
    second = await store.enqueue(
        queue_name="global",
        normalized_url=url,
        priority=9,
        depth=0,
        source_crawler="SEOPlatformBot",
    )
    assert str(first["id"]) == str(second["id"])
    await store.update_queue_item(str(first["id"]), status="done")
    unchanged = await store.enqueue(
        queue_name="global",
        normalized_url=url,
        priority=1,
        depth=0,
        source_crawler="SEOPlatformBot",
    )
    assert unchanged["status"] == "done"
    recrawled = await store.enqueue(
        queue_name="global",
        normalized_url=url,
        priority=1,
        depth=0,
        source_crawler="SEOPlatformBot",
        recrawl=True,
    )
    assert recrawled["status"] == "pending"
    rows = [item for item in await store.list_queue("global") if item["normalized_url"] == url]
    assert len(rows) == 1
    await store._execute("DELETE FROM crawl_queue WHERE normalized_url = %s", (url,))


@pytest.mark.asyncio
async def test_postgres_data_survives_new_store_instance():
    url = f"https://integration.test/persist-{uuid4()}"
    writer = PostgresStore(settings.DATABASE_URL)
    await writer.upsert_url(url, crawl_status=FETCHED_SUCCESSFULLY, last_http_status=200)
    reader = PostgresStore(settings.DATABASE_URL)
    row = await reader.get_url(url)
    assert row is not None
    assert row["crawl_status"] == FETCHED_SUCCESSFULLY
    await reader._execute("DELETE FROM urls WHERE normalized_url = %s", (url,))


def test_expected_crawler_tables_exist():
    import psycopg

    expected = {
        "users",
        "projects",
        "domains",
        "websites",
        "urls",
        "pages",
        "links",
        "crawl_queue",
        "crawl_history",
        "robots_cache",
        "page_snapshots",
        "asset_cache",
        "global_crawler_runs",
        "global_crawler_seeds",
        "project_crawls",
        "project_crawl_urls",
        "audit_results",
    }
    with psycopg.connect(settings.DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            )
            tables = {row[0] for row in cur.fetchall()}
            cur.execute(
                """
                SELECT conname FROM pg_constraint
                WHERE conname IN (
                    'projects_owner_id_fkey',
                    'pages_url_id_fkey',
                    'project_crawls_project_id_fkey',
                    'audit_results_project_crawl_id_fkey'
                )
                """
            )
            constraints = {row[0] for row in cur.fetchall()}
    assert expected.issubset(tables)
    assert "projects_owner_id_fkey" in constraints
