"""Tests for IP pinning, DNS rebinding, and IPv4/IPv6 SSRF cases."""
import pytest

from shared.crawler.pinned_transport import PinningNetworkBackend
from shared.crawler.safety import TargetBlockedError, is_public_ip, validate_public_target


class FakeStream:
    def __init__(self, peer: str) -> None:
        self.peer = peer
        self.closed = False

    def get_extra_info(self, name: str):
        if name in {"server_addr", "peername"}:
            return (self.peer, 443)
        return None

    async def aclose(self) -> None:
        self.closed = True


class FakeBackend:
    def __init__(self) -> None:
        self.hosts: list[str] = []

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        self.hosts.append(host)
        return FakeStream(host)

    async def sleep(self, seconds: float) -> None:
        return None


def test_ipv6_public_and_private_classification():
    assert is_public_ip("2001:4860:4860::8888")
    assert not is_public_ip("::1")
    assert not is_public_ip("fc00::1")
    assert not is_public_ip("fe80::1")
    assert not is_public_ip("fd00:ec2::254")
    assert not is_public_ip("::ffff:127.0.0.1")


def test_mixed_dns_answers_are_rejected():
    def resolver(hostname: str) -> list[str]:
        return ["1.1.1.1", "10.0.0.9"]

    with pytest.raises(TargetBlockedError):
        validate_public_target("https://example.com/", resolver=resolver)


@pytest.mark.asyncio
async def test_connection_is_pinned_to_validated_public_ip():
    inner = FakeBackend()
    backend = PinningNetworkBackend(resolver=lambda host: ["1.1.1.1"], inner=inner)
    stream = await backend.connect_tcp("example.com", 443)
    assert inner.hosts == ["1.1.1.1"]
    assert backend.last_pinned_ip == "1.1.1.1"
    await stream.aclose()


@pytest.mark.asyncio
async def test_dns_rebinding_to_private_ip_is_blocked_at_connect():
    answers = [["1.1.1.1"], ["127.0.0.1"]]

    def resolver(hostname: str) -> list[str]:
        return answers.pop(0)

    inner = FakeBackend()
    backend = PinningNetworkBackend(resolver=resolver, inner=inner)
    stream = await backend.connect_tcp("example.com", 443)
    await stream.aclose()
    with pytest.raises(TargetBlockedError):
        await backend.connect_tcp("example.com", 443)
    assert inner.hosts == ["1.1.1.1"]


@pytest.mark.asyncio
async def test_literal_private_ip_connect_is_blocked():
    backend = PinningNetworkBackend(inner=FakeBackend())
    with pytest.raises(TargetBlockedError):
        await backend.connect_tcp("127.0.0.1", 80)
    with pytest.raises(TargetBlockedError):
        await backend.connect_tcp("169.254.169.254", 80)
