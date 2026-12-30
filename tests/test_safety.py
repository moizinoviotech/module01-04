"""Tests for SSRF protections and public IP validation."""
import pytest

from shared.crawler.safety import (
    TargetBlockedError,
    hostname_is_blocked,
    is_public_ip,
    validate_public_target,
)


def test_public_and_private_ip_classification():
    assert is_public_ip("1.1.1.1")
    assert is_public_ip("8.8.8.8")
    assert not is_public_ip("127.0.0.1")
    assert not is_public_ip("10.0.0.5")
    assert not is_public_ip("192.168.1.10")
    assert not is_public_ip("169.254.169.254")
    assert not is_public_ip("::1")
    assert not is_public_ip("0.0.0.0")


def test_blocked_hostnames():
    assert hostname_is_blocked("localhost")
    assert hostname_is_blocked("metadata.google.internal")
    assert hostname_is_blocked("app.internal")
    assert not hostname_is_blocked("example.com")


def test_validate_rejects_private_literal_and_localhost():
    with pytest.raises(TargetBlockedError):
        validate_public_target("http://127.0.0.1/")
    with pytest.raises(TargetBlockedError):
        validate_public_target("http://localhost/admin")
    with pytest.raises(TargetBlockedError):
        validate_public_target("http://169.254.169.254/latest/meta-data")


def test_validate_rejects_dns_answers_that_are_private():
    def resolver(hostname: str) -> list[str]:
        return ["10.1.2.3"]

    with pytest.raises(TargetBlockedError):
        validate_public_target("https://example.com/", resolver=resolver)


def test_validate_accepts_public_dns_answers():
    ips = validate_public_target("https://example.com/path", resolver=lambda host: ["1.1.1.1"])
    assert ips == ["1.1.1.1"]
