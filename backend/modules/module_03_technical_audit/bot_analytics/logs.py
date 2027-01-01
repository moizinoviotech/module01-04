"""Parse connected server and CDN access logs into request rows.

Supports JSON arrays and Combined/Common Log Format lines. A bot name in the
user agent is stored as a claim only; identity is verified later by DNS.
"""
from __future__ import annotations

import json
import re
from typing import Any

COMBINED_LOG = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] "(?P<method>\S+) (?P<url>\S+)[^"]*" '
    r'(?P<status>\d+|-) \S+(?: "(?P<referer>[^"]*)" "(?P<ua>[^"]*)")?'
)


def parse_access_log(text: str) -> list[dict[str, Any]]:
    """Return request rows from JSON or Apache/Nginx access-log text."""
    raw = (text or "").strip()
    if not raw:
        return []
    if raw.startswith("["):
        payload = json.loads(raw)
        if not isinstance(payload, list):
            raise ValueError("JSON log import must be an array of request rows")
        rows = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            ip = str(item.get("ip") or item.get("remote_addr") or "").strip()
            if not ip:
                continue
            rows.append(
                {
                    "ip": ip,
                    "user_agent": str(item.get("user_agent") or item.get("http_user_agent") or ""),
                    "url": str(item.get("url") or item.get("path") or item.get("request") or ""),
                    "method": item.get("method"),
                    "status": item.get("status") if item.get("status") is not None else item.get("status_code"),
                    "requested_at": item.get("requested_at") or item.get("time"),
                }
            )
        return rows

    rows = []
    for line in raw.splitlines():
        match = COMBINED_LOG.match(line.strip())
        if not match:
            continue
        status = match.group("status")
        rows.append(
            {
                "ip": match.group("ip"),
                "user_agent": match.group("ua") or "",
                "url": match.group("url") or "",
                "method": match.group("method"),
                "status": int(status) if status.isdigit() else None,
                "requested_at": None,
            }
        )
    return rows
