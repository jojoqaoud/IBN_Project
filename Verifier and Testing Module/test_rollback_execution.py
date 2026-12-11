from rollback_manager import RollbackManager
from stats_collector import StatsCollector


def test_execute_rollback_with_custom_handler():
    called = []

    def handler(intent_id, snapshot):
        called.append((intent_id, snapshot))
        return {
            "success": True,
            "restored_switches": ["s1", "s2"],
            "restored_flows_count": 3,
            "reason": "Reverted via compiler",
        }

    manager = RollbackManager(rollback_handler=handler)
    snap = manager.capture_snapshot(intent_id=10, flows={"1": []})

    outcome = manager.handle_verification_and_rollback(
        {"status": "FAIL", "intent_id": 10, "intent_type": "block"},
        post_rollback_verifier=lambda: {"status": "PASS"},
    )

    assert len(called) == 1
    assert called[0][0] == 10
    assert called[0][1] == snap
    assert outcome["rollback_executed"] is True
    assert outcome["final_status"] == "ROLLED_BACK"
    assert outcome["recovery_verified"] is True
    assert outcome["rollback_result"]["rollback_time_ms"] >= 0.0


def test_execute_rollback_via_stats_collector_snapshot():
    cleared = []
    added = []

    def ryu_req(method, path, payload=None):
        if method == "GET" and path == "/stats/switches":
            return [1]
        if method == "GET" and path == "/stats/flow/1":
            return {"1": [{"priority": 1, "match": {}, "actions": ["OUTPUT:1"]}]}
        if method == "DELETE" and path == "/stats/flowentry/clear/1":
            cleared.append("1")
            return {}
        if method == "POST" and path == "/stats/flowentry/add":
            added.append(payload)
            return {}
        raise AssertionError(f"Unexpected {method} {path}")

    stats = StatsCollector(request_fn=ryu_req)
    manager = RollbackManager(stats_collector=stats)
    manager.capture_snapshot(intent_id=20)

    res = manager.execute_rollback(intent_id=20)

    assert res["status"] == "ROLLED_BACK"
    assert res["rollback_executed"] is True
    assert res["restored_switches"] == ["1"]
    assert res["restored_flows_count"] == 1
    assert cleared == ["1"]
    assert len(added) == 1


def test_execute_rollback_without_handler_or_snapshot_errors():
    manager = RollbackManager()
    res = manager.execute_rollback(intent_id=99)

    assert res["status"] == "ERROR"
    assert res["rollback_executed"] is False


def test_rollback_metrics_aggregation():
    manager = RollbackManager(rollback_handler=lambda i, s: True)
    manager.execute_rollback(intent_id=1)
    manager.execute_rollback(intent_id=2, rollback_handler=lambda i, s: False)

    metrics = manager.get_rollback_metrics()
    assert metrics["total_rollbacks"] == 2
    assert metrics["succeeded"] == 1
    assert metrics["failed"] == 1
    assert metrics["success_rate_pct"] == 50.0


def test_http_delete_rollback_success_and_cookie_verification():
    flows_on_switches = {"1": [{"cookie": 555}], "2": []}

    def compiler_req(method, path, payload=None):
        assert method == "DELETE"
        assert path == "/intent/9"
        # Simulate Member 3 deleting cookie 555 on switch 1
        flows_on_switches["1"] = []
        return (
            200,
            {
                "intent_id": "9",
                "execution_status": "ROLLBACK_SENT",
                "removed_rules": [{"switch_id": 1, "cookie": 555}],
                "removed_rule_count": 1,
            },
        )

    def ryu_req(method, path, payload=None):
        dpid = path.rsplit("/", 1)[-1]
        return {dpid: flows_on_switches.get(dpid, [])}

    stats = StatsCollector(request_fn=ryu_req)
    manager = RollbackManager(
        stats_collector=stats,
        compiler_base_url="http://127.0.0.1:8080",
        request_fn=compiler_req,
    )

    outcome = manager.handle_verification_and_rollback(
        {"status": "FAIL", "intent_id": 9, "intent_type": "isolate"}
    )

    assert outcome["rollback_executed"] is True
    assert outcome["final_status"] == "ROLLED_BACK"
    rb = outcome["rollback_result"]
    assert rb["restored_switches"] == ["s1"]
    assert rb["restored_flows_count"] == 1
    assert rb["deletion_verified"] is True


def test_http_delete_rollback_404_not_found_fails():
    def compiler_req(method, path, payload=None):
        return (
            404,
            {
                "intent_id": "99",
                "execution_status": "NOT_FOUND",
                "error": "No tracked flows or meters found for this intent",
            },
        )

    manager = RollbackManager(
        compiler_base_url="http://127.0.0.1:8080",
        request_fn=compiler_req,
    )
    res = manager.execute_rollback(intent_id=99)

    assert res["status"] == "ROLLBACK_FAILED"
    assert res["rollback_executed"] is False
    assert "No tracked flows" in res["reason"]
