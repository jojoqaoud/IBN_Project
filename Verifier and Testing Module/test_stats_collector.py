from stats_collector import StatsCollector


def _make_mock_ryu(state):
    def request_fn(method, path, payload=None):
        if method == "GET" and path == "/stats/switches":
            return state["switches"]
        if method == "GET" and path.startswith("/stats/flow/"):
            dpid = path.rsplit("/", 1)[-1]
            return {dpid: state["flows"].get(dpid, [])}
        if method == "GET" and path.startswith("/stats/port/"):
            dpid = path.rsplit("/", 1)[-1]
            return {dpid: state["ports"].get(dpid, [])}
        if method == "DELETE" and path.startswith("/stats/flowentry/clear/"):
            dpid = path.rsplit("/", 1)[-1]
            state["cleared"].append(dpid)
            state["flows"][dpid] = []
            return {}
        if method == "POST" and path == "/stats/flowentry/add":
            dpid = str(payload["dpid"])
            state["added"].append(payload)
            state["flows"].setdefault(dpid, []).append(payload)
            return {}
        raise AssertionError(f"Unexpected request: {method} {path}")

    return request_fn


def test_summarize_network_stats():
    state = {
        "switches": [1, 2],
        "flows": {
            "1": [
                {"packet_count": 10, "byte_count": 1000},
                {"packet_count": 5, "byte_count": 500},
            ],
            "2": [{"packet_count": 20, "byte_count": 2000}],
        },
        "ports": {
            "1": [
                {
                    "port_no": 1,
                    "rx_packets": 15,
                    "tx_packets": 14,
                    "rx_dropped": 1,
                    "tx_dropped": 0,
                    "rx_errors": 0,
                    "tx_errors": 0,
                }
            ],
            "2": [
                {
                    "port_no": 1,
                    "rx_packets": 20,
                    "tx_packets": 20,
                    "rx_dropped": 0,
                    "tx_dropped": 2,
                    "rx_errors": 1,
                    "tx_errors": 0,
                }
            ],
        },
        "cleared": [],
        "added": [],
    }

    collector = StatsCollector(request_fn=_make_mock_ryu(state))
    summary = collector.summarize_network_stats()

    assert summary["switch_count"] == 2
    assert summary["total_flows"] == 3
    assert summary["total_flow_packets"] == 35
    assert summary["total_flow_bytes"] == 3500
    assert summary["total_rx_packets"] == 35
    assert summary["total_tx_packets"] == 34
    assert summary["total_dropped_packets"] == 3
    assert summary["total_error_packets"] == 1


def test_infer_active_path_filters_unrelated_and_drop_flows():
    collector = StatsCollector()
    before = {
        "1": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.1", "nw_dst": "10.0.0.2"},
                "actions": ["OUTPUT:2"],
                "packet_count": 10,
            }
        ],
        "2": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.1", "nw_dst": "10.0.0.2"},
                "actions": ["OUTPUT:2"],
                "packet_count": 5,
            }
        ],
        "3": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.3", "nw_dst": "10.0.0.4"},
                "actions": ["OUTPUT:1"],
                "packet_count": 2,
            }
        ],
        "4": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.1", "nw_dst": "10.0.0.2"},
                "actions": [],
                "packet_count": 0,
            }
        ],
    }
    after = {
        "1": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.1", "nw_dst": "10.0.0.2"},
                "actions": ["OUTPUT:2"],
                "packet_count": 14,
            }
        ],
        "2": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.1", "nw_dst": "10.0.0.2"},
                "actions": ["OUTPUT:2"],
                "packet_count": 9,
            }
        ],
        "3": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.3", "nw_dst": "10.0.0.4"},
                "actions": ["OUTPUT:1"],
                "packet_count": 50,
            }
        ],
        "4": [
            {
                "table_id": 0,
                "priority": 10,
                "match": {"nw_src": "10.0.0.1", "nw_dst": "10.0.0.2"},
                "actions": [],
                "packet_count": 4,
            }
        ],
    }

    path = collector.infer_active_path(
        before,
        after,
        src_ip="10.0.0.1",
        dst_ip="10.0.0.2",
    )
    assert path == ["s1", "s2"]


def test_restore_flow_snapshot_normalizes_actions():
    state = {
        "switches": [1],
        "flows": {"1": []},
        "ports": {"1": []},
        "cleared": [],
        "added": [],
    }
    collector = StatsCollector(request_fn=_make_mock_ryu(state))

    snapshot = {
        "1": [
            {
                "table_id": 0,
                "priority": 50,
                "match": {"nw_src": "10.0.0.1"},
                "actions": ["OUTPUT:2", "OUTPUT:CONTROLLER"],
            }
        ]
    }
    result = collector.restore_flow_snapshot(snapshot)

    assert result["restored_switches"] == ["1"]
    assert result["restored_flows_count"] == 1
    assert state["cleared"] == ["1"]
    assert state["added"][0]["actions"] == [
        {"type": "OUTPUT", "port": 2},
        {"type": "OUTPUT", "port": "CONTROLLER"},
    ]


def test_restore_flow_snapshot_normalizes_meter_set_field_group_goto():
    import pytest

    state = {
        "switches": [1],
        "flows": {"1": []},
        "ports": {"1": []},
        "cleared": [],
        "added": [],
    }
    collector = StatsCollector(request_fn=_make_mock_ryu(state))

    snapshot = {
        "1": [
            {
                "table_id": 0,
                "priority": 60,
                "match": {"nw_src": "10.0.0.1"},
                "actions": [
                    "METER:1",
                    "SET_FIELD: {eth_dst:00:00:00:00:00:02}",
                    "GROUP:3",
                    "GOTO_TABLE:1",
                ],
            }
        ]
    }
    collector.restore_flow_snapshot(snapshot)

    assert state["added"][0]["actions"] == [
        {"type": "METER", "meter_id": 1},
        {"type": "SET_FIELD", "field": "eth_dst", "value": "00:00:00:00:00:02"},
        {"type": "GROUP", "group_id": 3},
        {"type": "GOTO_TABLE", "table_id": 1},
    ]

    with pytest.raises(ValueError):
        collector._normalize_action("POP_MPLS:0x8847")


def test_restore_flow_snapshot_aborts_before_clearing_on_invalid_action():
    import pytest

    existing_flow = {"table_id": 0, "priority": 1, "match": {}, "actions": ["OUTPUT:CONTROLLER"]}
    state = {
        "switches": [1, 2],
        "flows": {"1": [existing_flow], "2": [existing_flow]},
        "ports": {"1": [], "2": []},
        "cleared": [],
        "added": [],
    }
    collector = StatsCollector(request_fn=_make_mock_ryu(state))

    bad_snapshot = {
        "1": [
            {"table_id": 0, "priority": 10, "match": {}, "actions": ["OUTPUT:1"]},
            {"table_id": 0, "priority": 20, "match": {}, "actions": ["WEIRD:1"]},
        ],
        "2": [
            {"table_id": 0, "priority": 10, "match": {}, "actions": ["OUTPUT:2"]},
        ],
    }

    with pytest.raises(ValueError, match="WEIRD:1"):
        collector.restore_flow_snapshot(bad_snapshot)

    assert state["cleared"] == []
    assert state["added"] == []
    assert state["flows"]["1"] == [existing_flow]
    assert state["flows"]["2"] == [existing_flow]


def test_infer_active_path_ignores_controller_punt_flows():
    collector = StatsCollector()
    before = {
        "1": [{"table_id": 0, "priority": 10, "match": {"in_port": 1}, "actions": ["OUTPUT:2"], "packet_count": 5}],
        "2": [{"table_id": 0, "priority": 10, "match": {"in_port": 1}, "actions": ["OUTPUT:2"], "packet_count": 5}],
        "3": [{"table_id": 0, "priority": 0, "match": {}, "actions": ["OUTPUT:CONTROLLER"], "packet_count": 10}],
    }
    after = {
        "1": [{"table_id": 0, "priority": 10, "match": {"in_port": 1}, "actions": ["OUTPUT:2"], "packet_count": 9}],
        "2": [{"table_id": 0, "priority": 10, "match": {"in_port": 1}, "actions": ["OUTPUT:2"], "packet_count": 9}],
        "3": [{"table_id": 0, "priority": 0, "match": {}, "actions": ["OUTPUT:CONTROLLER"], "packet_count": 25}],
    }

    path = collector.infer_active_path(before, after, src_ip="10.0.0.1", dst_ip="10.0.0.2")
    assert path == ["s1", "s2"]


def test_aggregate_flow_and_meter_stats_and_cookie_removal_check():
    flows_state = {
        "1": [{"cookie": 1001, "priority": 200}],
        "2": [],
    }

    def ryu_req(method, path, payload=None):
        if method == "GET" and path == "/stats/aggregateflow/1":
            return {"1": [{"packet_count": 42, "byte_count": 4200, "flow_count": 3}]}
        if method == "GET" and path == "/stats/meter/1":
            return {"1": [{"meter_id": 7, "packet_in_count": 10}]}
        if method == "GET" and path == "/stats/meterconfig/1":
            return {"1": [{"meter_id": 7, "bands": [{"rate": 10000}]}]}
        if method == "GET" and path.startswith("/stats/flow/"):
            dpid = path.rsplit("/", 1)[-1]
            return {dpid: flows_state.get(dpid, [])}
        raise AssertionError(f"Unexpected {method} {path}")

    collector = StatsCollector(request_fn=ryu_req)
    agg = collector.get_aggregate_flow_stats(1)
    assert agg[0]["flow_count"] == 3
    assert collector.get_meter_stats(1)[0]["meter_id"] == 7
    assert collector.get_meter_config(1)[0]["bands"][0]["rate"] == 10000

    # Cookie 1001 is still on switch 1 -> not verified removed
    check_fail = collector.verify_cookies_removed([{"switch_id": 1, "cookie": 1001}])
    assert check_fail["verified"] is False
    assert check_fail["remaining_cookies"] == [{"switch_id": "1", "cookie": 1001}]

    # Simulate flow removed -> verified
    flows_state["1"] = []
    check_ok = collector.verify_cookies_removed([{"switch_id": 1, "cookie": 1001}])
    assert check_ok["verified"] is True
