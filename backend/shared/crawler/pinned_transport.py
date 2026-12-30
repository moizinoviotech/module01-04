"""IP-pinned HTTP transport that closes the DNS-rebinding window.

HTTPX's default transport resolves DNS again at connect time. A hostname that
looked public during validation could then resolve to a private address.

This module injects a custom httpcore network backend into HTTPX. The backend:

1. Resolves the hostname immediately before connecting.
2. Rejects the destination if any A/AAAA answer is non-public.
3. Opens the TCP connection to one verified public IP.
4. Leaves the original URL hostname unchanged so HTTP Host and TLS SNI stay correct.

HTTPX does not currently expose ``network_backend`` as a public constructor
argument, so the pool backend is replaced after creating ``AsyncHTTPTransport``.
That is intentional: pinning must happen at TCP connect, not only before the
HTTPX request is issued.
"""
from __future__ import annotations

import ssl
from typing import Any

import httpcore
import httpx
from httpcore._backends.auto import AutoBackend

from shared.crawler.safety import (
    Resolver,
    TargetBlockedError,
    is_public_ip,
    validate_hostname_or_ip,
)


class PinningNetworkBackend(httpcore.AsyncNetworkBackend):
    """Connect only to a freshly validated public IP address."""

    def __init__(
        self,
        resolver: Resolver | None = None,
        inner: httpcore.AsyncNetworkBackend | None = None,
    ) -> None:
        self.resolver = resolver
        self.inner = inner or AutoBackend()
        self.last_connect_host: str | None = None
        self.last_pinned_ip: str | None = None

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        self.last_connect_host = host
        ips = validate_hostname_or_ip(host, resolver=self.resolver)
        last_error: Exception | None = None
        for ip in ips:
            try:
                stream = await self.inner.connect_tcp(
                    ip,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except Exception as exc:  # try the next validated address
                last_error = exc
                continue
            peer_ip = _peer_ip(stream) or ip
            if not is_public_ip(peer_ip):
                await stream.aclose()
                raise TargetBlockedError(
                    f"Connected peer {peer_ip} is not a public address"
                )
            self.last_pinned_ip = ip
            return stream
        if last_error:
            raise last_error
        raise TargetBlockedError(f"No validated public address for {host}")

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        raise TargetBlockedError("Unix sockets are not allowed for crawler fetches")

    async def sleep(self, seconds: float) -> None:
        await self.inner.sleep(seconds)


def _peer_ip(stream: httpcore.AsyncNetworkStream) -> str | None:
    getter = getattr(stream, "get_extra_info", None)
    if getter is None:
        return None
    peer = getter("server_addr") or getter("peername")
    if isinstance(peer, tuple) and peer:
        return str(peer[0])
    return None


def build_pinned_transport(
    resolver: Resolver | None = None,
    *,
    verify: bool | ssl.SSLContext = True,
) -> tuple[httpx.AsyncHTTPTransport, PinningNetworkBackend]:
    """Return an HTTPX transport whose TCP connections are IP-pinned."""
    transport = httpx.AsyncHTTPTransport(
        verify=verify,
        retries=0,
        trust_env=False,
        http1=True,
        http2=False,
    )
    backend = PinningNetworkBackend(resolver=resolver)
    transport._pool._network_backend = backend  # noqa: SLF001 - required for connect-time pinning
    return transport, backend
