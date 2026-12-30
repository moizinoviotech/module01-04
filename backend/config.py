"""Application configuration loaded from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


def _strip_env(value: str) -> str:
    """Drop wrapping quotes left by some Windows environment assignments."""
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        return text[1:-1]
    return text


def _get_env(name: str, default: str = "") -> str:
    return _strip_env(os.getenv(name, default))


def _get_list(name: str, default: str) -> list[str]:
    """Parse a comma-separated environment variable into a list."""
    raw = _get_env(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _get_bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    """Runtime settings for the backend service."""

    APP_NAME: str = "Ahrefs Clone API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = field(default_factory=lambda: _get_bool("DEBUG", "false"))
    DATABASE_URL: str = field(default_factory=lambda: _get_env("DATABASE_URL", ""))
    SUPABASE_URL: str = field(default_factory=lambda: _get_env("SUPABASE_URL", ""))
    SUPABASE_ANON_KEY: str = field(default_factory=lambda: _get_env("SUPABASE_ANON_KEY", ""))
    SUPABASE_SERVICE_ROLE_KEY: str = field(
        default_factory=lambda: _get_env("SUPABASE_SERVICE_ROLE_KEY", "")
    )
    JWT_SECRET: str = field(
        default_factory=lambda: os.getenv("JWT_SECRET", "change-me-in-production")
    )
    CRAWLER_ADMIN_SECRET: str = field(
        default_factory=lambda: os.getenv("CRAWLER_ADMIN_SECRET", "")
    )
    ENABLE_DEV_FIXTURES: bool = field(
        default_factory=lambda: _get_bool("ENABLE_DEV_FIXTURES", "false")
    )
    CORS_ORIGINS: list[str] = field(
        default_factory=lambda: _get_list("CORS_ORIGINS", "http://localhost:5173")
    )

    CRAWLER_INFO_BASE_URL: str = field(
        default_factory=lambda: os.getenv("CRAWLER_INFO_BASE_URL", "http://localhost:8000")
    )
    GLOBAL_SEED_URLS: list[str] = field(
        default_factory=lambda: _get_list("GLOBAL_SEED_URLS", "")
    )
    SITE_AUDIT_URLS_PER_MINUTE: int = field(
        default_factory=lambda: int(os.getenv("SITE_AUDIT_URLS_PER_MINUTE", "30"))
    )
    SITE_AUDIT_MAX_URLS: int = field(
        default_factory=lambda: int(os.getenv("SITE_AUDIT_MAX_URLS", "500"))
    )
    SITE_AUDIT_CONCURRENCY: int = field(
        default_factory=lambda: int(os.getenv("SITE_AUDIT_CONCURRENCY", "2"))
    )
    GLOBAL_CONCURRENCY: int = field(
        default_factory=lambda: int(os.getenv("GLOBAL_CONCURRENCY", "2"))
    )
    GLOBAL_MAX_DEPTH: int = field(
        default_factory=lambda: int(os.getenv("GLOBAL_MAX_DEPTH", "5"))
    )
    FETCH_CONNECT_TIMEOUT: float = field(
        default_factory=lambda: float(os.getenv("FETCH_CONNECT_TIMEOUT", "10"))
    )
    FETCH_READ_TIMEOUT: float = field(
        default_factory=lambda: float(os.getenv("FETCH_READ_TIMEOUT", "20"))
    )
    FETCH_MAX_BYTES: int = field(
        default_factory=lambda: int(os.getenv("FETCH_MAX_BYTES", "5000000"))
    )
    FETCH_MAX_REDIRECTS: int = field(
        default_factory=lambda: int(os.getenv("FETCH_MAX_REDIRECTS", "5"))
    )
    PAGE_REUSE_TTL_SECONDS: int = field(
        default_factory=lambda: int(os.getenv("PAGE_REUSE_TTL_SECONDS", "86400"))
    )
    USE_MEMORY_STORE: bool = field(
        default_factory=lambda: _get_bool("USE_MEMORY_STORE", "false")
    )
    RENDER_TIMEOUT_MS: int = field(
        default_factory=lambda: int(os.getenv("RENDER_TIMEOUT_MS", "15000"))
    )
    RENDER_WAIT_UNTIL: str = field(
        default_factory=lambda: os.getenv("RENDER_WAIT_UNTIL", "domcontentloaded")
    )
    RENDER_MAX_CONCURRENCY: int = field(
        default_factory=lambda: int(os.getenv("RENDER_MAX_CONCURRENCY", "2"))
    )
    GLOBAL_QUEUE_LIMIT: int = field(
        default_factory=lambda: int(os.getenv("GLOBAL_QUEUE_LIMIT", "10000"))
    )
    FAILED_URL_MAX_RETRIES: int = field(
        default_factory=lambda: int(os.getenv("FAILED_URL_MAX_RETRIES", "3"))
    )

    @property
    def global_user_agent(self) -> str:
        info = self.CRAWLER_INFO_BASE_URL.rstrip("/") + "/crawler"
        return f"SEOPlatformBot/1.0 (+{info})"

    @property
    def site_audit_user_agent(self) -> str:
        info = self.CRAWLER_INFO_BASE_URL.rstrip("/") + "/crawler/site-audit"
        return f"SEOPlatformSiteAudit/1.0 (+{info})"


PLACEHOLDER_JWT_SECRETS = {
    "",
    "change-me-in-production",
    "replace-with-a-long-random-secret",
    "secret",
    "changeme",
}


def validate_runtime_settings(cfg: Settings | None = None) -> None:
    """Fail production startup when required secrets are missing or placeholders."""
    current = cfg or settings
    if current.DEBUG:
        return
    if current.JWT_SECRET in PLACEHOLDER_JWT_SECRETS:
        raise RuntimeError(
            "JWT_SECRET is a known placeholder. Set a long random secret before production startup."
        )


settings = Settings()
