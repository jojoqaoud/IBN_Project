
import pytest

from compiler.intent_adapter import adapt_intent


def test_block():
    result = adapt_intent({
        "id": 1,
        "type": "block",
        "src": "h1",
        "dst": "h2"
    })

    assert result["action"] == "block"
    assert result["src"] == "h1"
    assert result["dst"] == "h2"


def test_allow():
    result = adapt_intent({
        "id": 2,
        "type": "allow",
        "src": "h1",
        "dst": "h2"
    })

    assert result["action"] == "allow"


def test_isolate():
    result = adapt_intent({
        "id": 3,
        "type": "isolate",
        "target": "h1"
    })

    assert result["action"] == "isolate_host"
    assert result["host"] == "h1"


def test_route():
    result = adapt_intent({
        "id": 4,
        "type": "route_via",
        "src": "h1",
        "dst": "h2",
        "via": "s1"
    })

    assert result["action"] == "route_through_switch"
    assert result["switch"] == "s1"


def test_bandwidth():
    result = adapt_intent({
        "id": 5,
        "type": "limit_bandwidth",
        "src": "h1",
        "dst": "h2",
        "mbps": 2
    })

    assert result["action"] == "bandwidth_limit"
    assert result["bandwidth_mbps"] == 2.0


def test_missing_source_rejected():
    with pytest.raises(ValueError):
        adapt_intent({
            "id": 6,
            "type": "block",
            "dst": "h2"
        })


def test_unknown_type_rejected():
    with pytest.raises(ValueError):
        adapt_intent({
            "id": 7,
            "type": "unknown"
        })


def test_isolate_accepts_hosts_and_maps_to_isolation_scope():
    result = adapt_intent({
        "id": 8,
        "type": "isolate",
        "target": "h1",
        "hosts": ["h2", "h3"]
    })

    assert result["action"] == "isolate_host"
    assert result["host"] == "h1"
    assert result["isolation_scope"] == ["h2", "h3"]
