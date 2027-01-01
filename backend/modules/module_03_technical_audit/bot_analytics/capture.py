"""Capture live HTTP requests hitting this connected server.

Each request stores IP, user agent, and URL. Bot identity is verified by
reverse DNS after the response is sent. Names in the user agent are never
trusted on their own.
"""
from __future__ import annotations

import asyncio
import os
from typing import Any

from fastapi import FastAPI, Request
from starlette.types import ASGIApp, Receive, Scope, Send

SKIP_PATHS = {
    "/health",
    "/health/db",
    "/favicon.ico",
    "/docs",
    "/redoc",
    "/openapi.json",
}


def capture_enabled() -> bool:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    flag = os.getenv("BOT_CAPTURE", "true").strip().lower()
    return flag not in {"0", "false", "no", "off"}


def client_ip(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded
    if request.client and request.client.host:
        return request.client.host
    return ""


async def _store_request(ip: str, user_agent: str, url: str, method: str, status_code: int) -> None:
    from modules.module_03_technical_audit.bot_analytics.repository import get_bot_repository
    from modules.module_03_technical_audit.bot_analytics.service import get_bot_service
    from modules.module_03_technical_audit.shared.auth import _default_user

    if not ip:
        return
    repo = get_bot_repository()
    if not await repo.tables_ready():
        return
    user = await _default_user()
    await get_bot_service().ingest_captured(
        str(user["id"]),
        {
            "ip": ip,
            "user_agent": user_agent,
            "url": url,
            "method": method,
            "status": status_code,
        },
    )


class BotCaptureMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not capture_enabled():
            await self.app(scope, receive, send)
            return

        status_holder = {"code": 500}

        async def send_wrapper(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                status_holder["code"] = int(message.get("status") or 500)
            await send(message)

        await self.app(scope, receive, send_wrapper)

        path = str(scope.get("path") or "")
        if path in SKIP_PATHS or path.startswith("/docs") or path.startswith("/openapi"):
            return
        if path.startswith("/api/module-03/bot-analytics"):
            return
        request = Request(scope)
        ip = client_ip(request)
        user_agent = request.headers.get("user-agent") or ""
        query = request.url.query
        url = f"{path}?{query}" if query else path
        asyncio.create_task(
            _store_request(ip, user_agent, url, request.method, status_holder["code"])
        )


def install_bot_capture(app: FastAPI) -> None:
    app.add_middleware(BotCaptureMiddleware)
