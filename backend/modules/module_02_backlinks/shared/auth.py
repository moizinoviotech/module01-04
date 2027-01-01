"""Module 02 auth helpers. Mirrors the Module 01 dev-user behavior without importing Module 01."""
from __future__ import annotations

from typing import Any

from fastapi import Depends

from shared.crawler.store import get_store, memory_store_enabled
from shared.database.connection import connection_sync
from shared.security.authentication import bearer_scheme

_DEV_EMAIL = "jacky@example.com"
_dev_user: dict[str, Any] | None = None


def _find_user_by_email(email: str) -> dict[str, Any] | None:
    with connection_sync() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE lower(email) = %s", (email,))
            row = cur.fetchone()
        conn.commit()
    if not row:
        return None
    return {key: str(value) if key == "id" else value for key, value in row.items()}


async def _default_user() -> dict[str, Any]:
    global _dev_user
    if _dev_user and _dev_user.get("id"):
        existing = await get_store().get_user(str(_dev_user["id"]))
        if existing:
            return existing
    store = get_store()
    normalized = _DEV_EMAIL
    if memory_store_enabled() and hasattr(store, "users"):
        existing = next(
            (user for user in store.users.values() if str(user.get("email") or "").lower() == normalized),
            None,
        )
    else:
        existing = _find_user_by_email(normalized)
    user = existing or await store.upsert_user({"email": normalized})
    fetched = await store.get_user(str(user["id"]))
    _dev_user = fetched or {"id": user["id"], "email": normalized}
    return _dev_user


async def require_user(
    credentials=Depends(bearer_scheme),
) -> dict[str, Any]:
    """Use the temporary local user so Module 02 routes work without login."""
    del credentials
    return await _default_user()
