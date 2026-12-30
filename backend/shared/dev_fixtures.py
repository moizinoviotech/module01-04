"""Development-only Site Audit fixtures.

Authentication and project provisioning are postponed. These helpers create a
test user/project so Site Audit can be exercised locally without a production
auth bypass.
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

from shared.crawler.store import get_store
from shared.security.authentication import create_access_token

DEV_USER_EMAIL = "dev-audit-owner@example.local"
DEV_PROJECT_NAME = "Development Site Audit Project"


async def seed_site_audit_fixture(
    *,
    root_url: str = "https://example.com/",
) -> dict[str, Any]:
    """Create or refresh a development user and project, then issue a JWT."""
    store = get_store()
    user_id = str(uuid4())
    project_id = str(uuid4())
    user = await store.upsert_user({"id": user_id, "email": f"{user_id[:8]}-{DEV_USER_EMAIL}"})
    project = await store.upsert_project(
        {
            "id": project_id,
            "owner_id": user["id"],
            "name": DEV_PROJECT_NAME,
            "root_url": root_url,
        }
    )
    token = create_access_token(str(user["id"]))
    return {
        "user_id": str(user["id"]),
        "project_id": str(project["id"]),
        "root_url": project.get("root_url") or root_url,
        "access_token": token,
        "note": (
            "Development fixture only. Real users cannot start Site Audit until "
            "Supabase Auth and project provisioning are implemented."
        ),
    }
