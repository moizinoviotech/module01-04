"""Module 01 session helpers built on existing JWT utilities."""
from __future__ import annotations

from typing import Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from jose import JWTError

from shared.crawler.store import get_store, memory_store_enabled
from shared.database.connection import connection_sync
from shared.security.authentication import bearer_scheme, create_access_token, decode_access_token

# Temporary local user while Module 01 authorization is disabled.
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


async def create_session(email: str) -> dict[str, Any]:
    """Create or reuse a user and return a bearer token."""
    normalized = email.strip().lower()
    if not normalized or "@" not in normalized:
        raise ValueError("A valid email is required")
    store = get_store()
    existing = None
    if memory_store_enabled() and hasattr(store, "users"):
        existing = next(
            (user for user in store.users.values() if str(user.get("email") or "").lower() == normalized),
            None,
        )
    elif not memory_store_enabled():
        existing = _find_user_by_email(normalized)
    user = existing or await store.upsert_user({"email": normalized})
    token = create_access_token(str(user["id"]))
    return {"user": {"id": str(user["id"]), "email": user.get("email")}, "access_token": token, "token_type": "bearer"}


async def _user_from_token(credentials: HTTPAuthorizationCredentials | None) -> dict[str, Any] | None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except JWTError:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    return await get_store().get_user(str(user_id))


async def _default_user() -> dict[str, Any]:
    """Return a reusable local user so Module 01 routes work without login."""
    global _dev_user
    if _dev_user and _dev_user.get("id"):
        existing = await get_store().get_user(str(_dev_user["id"]))
        if existing:
            return existing
    session = await create_session(_DEV_EMAIL)
    user = await get_store().get_user(str(session["user"]["id"]))
    _dev_user = user or {"id": session["user"]["id"], "email": _DEV_EMAIL}
    return _dev_user


async def require_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """Use the temporary local user so Module 01 can be tested without login."""
    del credentials
    return await _default_user()
