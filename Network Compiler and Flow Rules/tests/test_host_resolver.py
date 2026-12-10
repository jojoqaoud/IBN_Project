
import pytest

from compiler.host_resolver import HostResolver


class FakeController:
    hosts = {
        "00:00:00:00:00:01": {
            "mac": "00:00:00:00:00:01",
            "ipv4": ["10.0.0.1"],
            "switch": 1,
            "port": 1
        },
        "00:00:00:00:00:02": {
            "mac": "00:00:00:00:00:02",
            "ipv4": ["10.0.0.2"],
            "switch": 2,
            "port": 1
        }
    }


@pytest.fixture
def resolver():
    return HostResolver(
        FakeController(),
        aliases={
            "h1": "10.0.0.1",
            "h2": "10.0.0.2"
        }
    )


def test_resolve_h1_by_ip(resolver):
    result = resolver.resolve("10.0.0.1")
    assert result["switch"] == 1


def test_resolve_h2_by_mac(resolver):
    result = resolver.resolve("00:00:00:00:00:02")
    assert result["ip"] == "10.0.0.2"


def test_resolve_h1_by_hostname(resolver):
    result = resolver.resolve("h1")
    assert result["ip"] == "10.0.0.1"


def test_resolve_h2_by_hostname(resolver):
    result = resolver.resolve("h2")
    assert result["switch"] == 2


def test_unknown_host(resolver):
    with pytest.raises(ValueError):
        resolver.resolve("h99")


def test_empty_identifier(resolver):
    with pytest.raises(ValueError):
        resolver.resolve("")
