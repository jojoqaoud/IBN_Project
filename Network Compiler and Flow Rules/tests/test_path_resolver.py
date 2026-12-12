
import pytest

from topology.network_graph import NetworkGraph
from compiler.host_resolver import HostResolver
from compiler.path_resolver import PathResolver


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
    graph = NetworkGraph()
    graph.add_link(1, 2, 2, 2)

    hosts = HostResolver(FakeController())

    return PathResolver(graph, hosts)


def test_path_between_h1_h2(resolver):
    result = resolver.resolve_path("10.0.0.1", "10.0.0.2")

    assert result["path"] == [1, 2]
    assert result["hops"] == [
        {"switch_id": 1, "output_port": 2},
        {"switch_id": 2, "output_port": 1}
    ]


def test_required_switch_in_path(resolver):
    result = resolver.resolve_path(
        "10.0.0.1",
        "10.0.0.2",
        required_switch="s2"
    )

    assert 2 in result["path"]


def test_required_switch_not_in_path(resolver):
    with pytest.raises(ValueError):
        resolver.resolve_path(
            "10.0.0.1",
            "10.0.0.2",
            required_switch="s3"
        )


def test_unknown_host(resolver):
    with pytest.raises(ValueError):
        resolver.resolve_path("h99", "10.0.0.2")


def test_required_switch_off_shortest_path():
    graph = NetworkGraph()
    # Direct link 1-2 (shortest), plus alternate 1-3-4-2 through s4
    graph.add_link(1, 2, 2, 2)
    graph.add_link(1, 3, 3, 2)
    graph.add_link(3, 3, 4, 2)
    graph.add_link(4, 3, 2, 3)

    hosts = HostResolver(FakeController())
    resolver = PathResolver(graph, hosts)
    result = resolver.resolve_path("10.0.0.1", "10.0.0.2", required_switch="s4")

    assert result["path"] == [1, 3, 4, 2]
