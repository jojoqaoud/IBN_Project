from experiment_runner import SimulatedSdnEnvironment
from iperf_tester import IperfTester
from ping_tester import PingTester
from stats_collector import StatsCollector
from verification_pipeline import VerificationPipeline


def test_pipeline_auto_block_pass():
    env = SimulatedSdnEnvironment()
    env.blocked_pairs.add(("h1", "h2"))

    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
    )

    outcome = pipeline.verify_and_recover(
        intent={"id": 1, "type": "block", "src": "h1", "dst": "h2"},
        net=env,
    )

    assert outcome["final_status"] == "VERIFIED"
    assert outcome["verification_result"]["status"] == "PASS"
    assert outcome["rollback"]["rollback_executed"] is False


def test_pipeline_auto_isolate_pass_and_fail_triggers_rollback():
    env = SimulatedSdnEnvironment()
    stats = StatsCollector(request_fn=env.ryu_request)
    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
        stats_collector=stats,
    )

    env.snapshot_state()
    pre = pipeline.capture_pre_intent_state(intent_id=2)

    # Partial isolation failure: h3 can still reach h1
    env.blocked_pairs.update({("h2", "h1"), ("h4", "h1")})

    outcome = pipeline.verify_and_recover(
        intent={"id": 2, "type": "isolate", "target": "h1"},
        net=env,
        pre_snapshot=pre,
        rollback_handler=lambda i, s: {"success": env.restore_state()},
        post_rollback_verifier=lambda: env.is_reachable("h2", "h1"),
    )

    assert outcome["verification_result"]["status"] == "FAIL"
    assert outcome["final_status"] == "ROLLED_BACK"
    assert outcome["rollback"]["rollback_executed"] is True
    assert outcome["rollback"]["recovery_verified"] is True
    assert env.is_reachable("h2", "h1") is True


def test_pipeline_auto_route_via_infers_path_from_stats():
    env = SimulatedSdnEnvironment()
    env.active_path = ["1", "2", "3"]
    stats = StatsCollector(request_fn=env.ryu_request)
    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
        stats_collector=stats,
    )

    outcome = pipeline.verify_and_recover(
        intent={"id": 3, "type": "route_via", "src": "h1", "dst": "h2", "via": "s2"},
        net=env,
    )

    assert outcome["final_status"] == "VERIFIED"
    assert outcome["test_result"]["actual_path"] == ["s1", "s2", "s3"]


def test_pipeline_route_via_fails_when_ping_blocked():
    env = SimulatedSdnEnvironment()
    env.blocked_pairs.add(("h1", "h2"))
    stats = StatsCollector(request_fn=env.ryu_request)
    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
        stats_collector=stats,
    )

    outcome = pipeline.verify_and_recover(
        intent={"id": 4, "type": "route_via", "src": "h1", "dst": "h2", "via": "s2"},
        net=env,
        auto_rollback=False,
    )

    assert outcome["verification_result"]["status"] == "FAIL"
    assert "failed" in outcome["verification_result"]["failure_reason"].lower()


def test_pipeline_auto_limit_bandwidth_pass_and_fail():
    env = SimulatedSdnEnvironment()
    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
    )

    env.bandwidth_mbps[("h1", "h2")] = 9.8
    ok = pipeline.verify_and_recover(
        intent={"id": 5, "type": "limit_bandwidth", "src": "h1", "dst": "h2", "mbps": 10},
        net=env,
    )
    assert ok["final_status"] == "VERIFIED"

    env.bandwidth_mbps[("h1", "h2")] = 20.0
    fail = pipeline.verify_and_recover(
        intent={"id": 6, "type": "limit_bandwidth", "src": "h1", "dst": "h2", "mbps": 10},
        net=env,
        rollback_handler=lambda i, s: True,
    )
    assert fail["verification_result"]["status"] == "FAIL"
    assert fail["final_status"] == "ROLLED_BACK"

    metrics = pipeline.get_pipeline_metrics()
    assert metrics["total_runs"] == 2
    assert metrics["verified_count"] == 1
    assert metrics["rolled_back_count"] == 1


def test_pipeline_polls_sent_pending_state_until_success():
    env = SimulatedSdnEnvironment()
    env.blocked_pairs.add(("h1", "h2"))

    statuses = iter([
        {"execution_status": "SENT"},
        {"execution_status": "SUCCESS"},
    ])

    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
        status_poller=lambda intent_id: next(statuses),
        max_wait_seconds=1.0,
        poll_interval=0.0,
    )

    outcome = pipeline.verify_and_recover(
        intent={"id": 7, "type": "block", "src": "h1", "dst": "h2"},
        net=env,
        execution_report={"execution_status": "SENT"},
    )

    assert outcome["final_status"] == "VERIFIED"
    assert outcome["verification_result"]["status"] == "PASS"


def test_pipeline_sent_timeout_triggers_delete_rollback():
    env = SimulatedSdnEnvironment()
    deleted_paths = []

    def compiler_req(method, path, payload=None):
        deleted_paths.append((method, path))
        return (
            200,
            {
                "intent_id": "8",
                "execution_status": "ROLLBACK_SENT",
                "removed_rules": [{"switch_id": 1, "cookie": 123}],
                "removed_rule_count": 1,
            },
        )

    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
        compiler_base_url="http://127.0.0.1:8080",
        status_poller=lambda intent_id: {"execution_status": "SENT"},
        max_wait_seconds=0.02,
        poll_interval=0.005,
        request_fn=compiler_req,
    )

    outcome = pipeline.verify_and_recover(
        intent={"id": 8, "type": "allow", "src": "h1", "dst": "h2"},
        net=env,
        execution_report={"execution_status": "SENT"},
    )

    assert outcome["verification_result"]["status"] == "ERROR"
    assert outcome["final_status"] == "ROLLED_BACK"
    assert deleted_paths == [("DELETE", "/intent/8")]


def test_pipeline_end_to_end_all_five_intents_with_member3_contract():
    env = SimulatedSdnEnvironment()
    stats = StatsCollector(request_fn=env.ryu_request)
    pipeline = VerificationPipeline(
        ping_tester=PingTester(count=2, timeout=1),
        iperf_tester=IperfTester(duration=1, startup_delay=0),
        stats_collector=stats,
    )

    # 1. block
    env.blocked_pairs.add(("h1", "h2"))
    r1 = pipeline.verify_and_recover(
        {"id": 1, "type": "block", "src": "h1", "dst": "h2"},
        net=env,
        execution_report={"execution_status": "SUCCESS"},
    )
    assert r1["final_status"] == "VERIFIED"

    # 2. allow
    env.blocked_pairs.clear()
    r2 = pipeline.verify_and_recover(
        {"id": 2, "type": "allow", "src": "h1", "dst": "h2"},
        net=env,
        execution_report={"execution_status": "SUCCESS"},
    )
    assert r2["final_status"] == "VERIFIED"

    # 3. isolate with shared "hosts" field
    env.blocked_pairs.update({("h2", "h1"), ("h3", "h1")})
    r3 = pipeline.verify_and_recover(
        {"id": 3, "type": "isolate", "target": "h1", "hosts": ["h2", "h3"]},
        net=env,
        execution_report={"execution_status": "SUCCESS"},
    )
    assert r3["final_status"] == "VERIFIED"

    # 4. route_via
    env.blocked_pairs.clear()
    env.active_path = ["1", "2", "4"]
    r4 = pipeline.verify_and_recover(
        {"id": 4, "type": "route_via", "src": "h1", "dst": "h2", "via": "s2"},
        net=env,
        execution_report={"execution_status": "SUCCESS"},
    )
    assert r4["final_status"] == "VERIFIED"

    # 5. limit_bandwidth
    env.bandwidth_mbps[("h1", "h2")] = 9.5
    r5 = pipeline.verify_and_recover(
        {"id": 5, "type": "limit_bandwidth", "src": "h1", "dst": "h2", "mbps": 10},
        net=env,
        execution_report={"execution_status": "SUCCESS"},
    )
    assert r5["final_status"] == "VERIFIED"
