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
