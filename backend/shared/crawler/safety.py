"""SSRF protections: DNS resolution and public-IP validation."""
from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlparse

Resolver = Callable[[str], list[str]]

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata",
    "metadata.google.internal",
    "metadata.google.com",
    "instance-data",
    "kubernetes",
    "kubernetes.default",
    "kubernetes.default.svc",
}

BLOCKED_METADATA_IPS = {
    "169.254.169.254",
    "169.254.170.2",
    "100.100.100.200",
    "fd00:ec2::254",
}

BLOCKED_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".intranet",
    ".corp",
    ".home",
    ".lan",
    ".localdomain",
)


class TargetBlockedError(ValueError):
    """Raised when a URL must not be fetched."""


def is_public_ip(value: str) -> bool:
    """Return True only for globally routable unicast addresses."""
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if str(address) in BLOCKED_METADATA_IPS or str(ipaddress.ip_address(value)) in BLOCKED_METADATA_IPS:
        return False
    if address.is_multicast or address.is_unspecified or address.is_reserved:
        return False
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
    ):
        return False
    return bool(address.is_global)


def hostname_is_blocked(hostname: str) -> bool:
    host = hostname.lower().rstrip(".")
    if host in BLOCKED_HOSTNAMES:
        return True
    if host.endswith(BLOCKED_SUFFIXES):
        return True
    if host == "0.0.0.0":
        return True
    return False


def resolve_hostname(hostname: str) -> list[str]:
    """Resolve a hostname to unique IP address strings."""
    try:
        results = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise TargetBlockedError(f"DNS resolution failed for {hostname}") from exc
    ips: list[str] = []
    for item in results:
        ip = item[4][0]
        if ip not in ips:
            ips.append(ip)
    return ips


def validate_hostname_or_ip(hostname: str, resolver: Resolver | None = None) -> list[str]:
    """Validate a hostname or IP literal and return the public addresses to pin."""
    if hostname_is_blocked(hostname):
        raise TargetBlockedError(f"Blocked hostname: {hostname}")
    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        literal = None
    if literal is not None:
        ip_text = str(literal)
        if not is_public_ip(ip_text):
            raise TargetBlockedError(f"Blocked IP address: {ip_text}")
        return [ip_text]

    lookup = resolver or resolve_hostname
    try:
        ips = lookup(hostname)
    except TargetBlockedError:
        raise
    except Exception as exc:
        raise TargetBlockedError(f"DNS resolution failed for {hostname}") from exc
    if not ips:
        raise TargetBlockedError(f"No DNS records for {hostname}")
    blocked = [ip for ip in ips if not is_public_ip(ip)]
    if blocked:
        raise TargetBlockedError(
            f"Host {hostname} resolved to a non-public address: {blocked[0]}"
        )
    return ips


def validate_public_target(url: str, resolver: Resolver | None = None) -> list[str]:
    """Resolve a URL host and reject private, local, or metadata targets.

    Every resolved address must be public. Mixed public/private answers are
    rejected so a later DNS change cannot steer the crawler onto an internal IP.
    """
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise TargetBlockedError("Only HTTP and HTTPS URLs can be fetched")
    hostname = parsed.hostname
    if not hostname:
        raise TargetBlockedError("URL is missing a hostname")
    return validate_hostname_or_ip(hostname, resolver=resolver)


def assert_redirect_target_safe(url: str, resolver: Resolver | None = None) -> list[str]:
    """Revalidate every redirect destination before it is requested."""
    return validate_public_target(url, resolver=resolver)
