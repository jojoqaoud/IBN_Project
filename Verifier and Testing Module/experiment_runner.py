"""
Intent-Based Networking Project
Member 4: Experiments & Performance Evaluation Runner

Runs structured experiments for:
1. Verification success & failure detection across all 5 intent types
   (block, allow, isolate, route_via, limit_bandwidth) + compiler failure/error.
2. Automatic rollback triggering, OpenFlow snapshot restoration, and recovery verification.
3. Rollback execution performance benchmarking (min / avg / max / p95 latency).
4. Exporting structured experiment results to JSON and CSV.
"""

import copy
import csv
import json
import math
import time

from iperf_tester import IperfTester
from ping_tester import PingTester
from stats_collector import StatsCollector
from verification_pipeline import VerificationPipeline


class _SimulatedPopen:
    def __init__(self):
        self.terminated = False

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.terminated = True


class _SimulatedHost:
    def __init__(self, name, ip, env):
        self.name = name
        self._ip = ip
        self._env = env

    def IP(self):
        return self._ip

    def popen(self, cmd, stdout=-1, stderr=-1):
        return _SimulatedPopen()

    def cmd(self, command):
        if command.startswith("ping "):
            ping_part = command.split(";", 1)[0].strip()
            dst_ip = ping_part.split()[-1]
            dst_host = self._env.ip_to_host.get(dst_ip)
            reachable = self._env.is_reachable(self.name, dst_host)
            if reachable:
                self._env.record_path_traversal(self.name, dst_host)
                return (
                    f"4 packets transmitted, 4 received, 0% packet loss\n"
                    f"EXIT_CODE:0"
                )
            return (
                f"4 packets transmitted, 0 received, 100% packet loss\n"
                f"EXIT_CODE:1"
            )

        if command.startswith("iperf "):
            parts = command.split()
            dst_ip = parts[2]
            dst_host = self._env.ip_to_host.get(dst_ip)
            mbps = self._env.get_bandwidth_mbps(self.name, dst_host)
            if mbps is None:
                return "connect failed: Connection refused"
            return (
                f"[  3] local {self._ip} port 50000 connected with {dst_ip} port 5001\n"
                f"[  3]  0.0- 1.0 sec  {mbps:.2f} Mbits/sec"
            )

        return ""


class SimulatedSdnEnvironment:
    """
    Deterministic Mininet + Ryu REST simulator for testing and benchmarking
    Member 4's verification and rollback pipeline offline.
    """

    def __init__(self):
        self.host_ips = {
            "h1": "10.0.0.1",
            "h2": "10.0.0.2",
            "h3": "10.0.0.3",
            "h4": "10.0.0.4",
        }
        self.ip_to_host = {ip: name for name, ip in self.host_ips.items()}
        self.hosts = [_SimulatedHost(name, ip, self) for name, ip in self.host_ips.items()]
        self._host_map = {h.name: h for h in self.hosts}

        self.blocked_pairs = set()
        self.active_path = ["1", "2", "3"]
        self.bandwidth_mbps = {}
        self.flows = {
            "1": [
                {
                    "table_id": 0,
                    "priority": 1,
                    "match": {},
                    "actions": ["OUTPUT:CONTROLLER"],
                    "packet_count": 10,
                    "byte_count": 640,
                }
            ],
            "2": [
                {
                    "table_id": 0,
                    "priority": 1,
                    "match": {},
                    "actions": ["OUTPUT:CONTROLLER"],
                    "packet_count": 10,
                    "byte_count": 640,
                }
            ],
            "3": [
                {
                    "table_id": 0,
                    "priority": 1,
                    "match": {},
                    "actions": ["OUTPUT:CONTROLLER"],
                    "packet_count": 10,
                    "byte_count": 640,
                }
            ],
            "4": [
                {
                    "table_id": 0,
                    "priority": 1,
                    "match": {},
                    "actions": ["OUTPUT:CONTROLLER"],
                    "packet_count": 5,
                    "byte_count": 320,
                }
            ],
        }
        self.saved_state = None

    def get(self, name):
        if name not in self._host_map:
            raise KeyError(f"Unknown host: {name}")
        return self._host_map[name]

    def snapshot_state(self):
        self.saved_state = {
            "blocked_pairs": set(self.blocked_pairs),
            "active_path": list(self.active_path),
            "bandwidth_mbps": dict(self.bandwidth_mbps),
            "flows": copy.deepcopy(self.flows),
        }

    def restore_state(self):
        if self.saved_state is None:
            return False
        self.blocked_pairs = set(self.saved_state["blocked_pairs"])
        self.active_path = list(self.saved_state["active_path"])
        self.bandwidth_mbps = dict(self.saved_state["bandwidth_mbps"])
        self.flows = copy.deepcopy(self.saved_state["flows"])
        return True

    def is_reachable(self, src, dst):
        return (src, dst) not in self.blocked_pairs and (dst, src) not in self.blocked_pairs

    def get_bandwidth_mbps(self, src, dst):
        if not self.is_reachable(src, dst):
            return None
        return self.bandwidth_mbps.get((src, dst), 100.0)

    def record_path_traversal(self, src, dst):
        src_ip = self.host_ips.get(src)
        dst_ip = self.host_ips.get(dst)
        for dpid in self.active_path:
            sw_flows = self.flows.setdefault(str(dpid), [])
            matched = False
            for flow in sw_flows:
                match = flow.get("match") or {}
                if match.get("nw_src") == src_ip and match.get("nw_dst") == dst_ip:
                    flow["packet_count"] = flow.get("packet_count", 0) + 4
                    flow["byte_count"] = flow.get("byte_count", 0) + 392
                    matched = True
                    break
            if not matched:
                sw_flows.append(
                    {
                        "table_id": 0,
                        "priority": 10,
                        "match": {"dl_type": 2048, "nw_src": src_ip, "nw_dst": dst_ip},
                        "actions": ["OUTPUT:2"],
                        "packet_count": 4,
                        "byte_count": 392,
                    }
                )

    def ryu_request(self, method, path, payload=None):
        if method == "GET" and path == "/stats/switches":
            return [int(k) for k in sorted(self.flows.keys(), key=int)]

        if method == "GET" and path.startswith("/stats/flow/"):
            dpid = path.rsplit("/", 1)[-1]
            return {dpid: copy.deepcopy(self.flows.get(dpid, []))}

        if method == "GET" and path.startswith("/stats/port/"):
            dpid = path.rsplit("/", 1)[-1]
            total_pkts = sum(f.get("packet_count", 0) for f in self.flows.get(dpid, []))
            return {
                dpid: [
                    {
                        "port_no": 1,
                        "rx_packets": total_pkts,
                        "tx_packets": total_pkts,
                        "rx_bytes": total_pkts * 98,
                        "tx_bytes": total_pkts * 98,
                        "rx_dropped": 0,
                        "tx_dropped": 0,
                        "rx_errors": 0,
                        "tx_errors": 0,
                    }
                ]
            }

        if method == "DELETE" and path.startswith("/stats/flowentry/clear/"):
            dpid = path.rsplit("/", 1)[-1]
            self.flows[dpid] = []
            return {}

        if method == "POST" and path == "/stats/flowentry/add":
            dpid = str(payload.get("dpid"))
            self.flows.setdefault(dpid, []).append(
                {
                    "table_id": payload.get("table_id", 0),
                    "priority": payload.get("priority", 0),
                    "match": payload.get("match", {}),
                    "actions": payload.get("actions", []),
                    "packet_count": 0,
                    "byte_count": 0,
                }
            )
            return {}

        if method == "POST" and path == "/stats/flowentry/delete":
            dpid = str(payload.get("dpid"))
            self.flows[dpid] = []
            return {}

        raise ValueError(f"Unsupported simulated Ryu endpoint: {method} {path}")


class ExperimentRunner:
    """Runs verification + rollback experiments and computes evaluation metrics."""

    def __init__(self):
        self.results = []

    def run_simulated_experiments(self, rollback_trials=20):
        """
        Execute a comprehensive simulated suite covering positive enforcement,
        failure detection, rollback execution, recovery confirmation, and latency.
        """
        scenarios = self._build_simulated_scenarios()
        case_records = []

        for scenario in scenarios:
            env = SimulatedSdnEnvironment()
            stats = StatsCollector(request_fn=env.ryu_request)
            pipeline = VerificationPipeline(
                ping_tester=PingTester(count=2, timeout=1),
                iperf_tester=IperfTester(duration=1, startup_delay=0),
                stats_collector=stats,
            )

            intent = scenario["intent"]
            env.snapshot_state()
            pre_snapshot = pipeline.capture_pre_intent_state(intent_id=intent.get("id"))

            # Simulate compiler applying (or misapplying) intent
            scenario["apply_fn"](env)

            def rollback_cb(intent_id, snapshot):
                restored = env.restore_state()
                stats_restore = stats.restore_flow_snapshot(snapshot["flows"])
                return {
                    "success": restored,
                    "restored_switches": stats_restore["restored_switches"],
                    "restored_flows_count": stats_restore["restored_flows_count"],
                    "reason": "Restored simulated network state and OpenFlow tables.",
                }

            def post_recovery_check():
                return scenario["recovery_check_fn"](env)

            outcome = pipeline.verify_and_recover(
                intent=intent,
                net=env,
                execution_report=scenario.get("execution_report"),
                pre_snapshot=pre_snapshot,
                rollback_handler=rollback_cb,
                post_rollback_verifier=post_recovery_check,
            )

            actual_status = outcome["verification_result"]["status"]
            expected_status = scenario["expected_verification_status"]
            rb_info = outcome["rollback"] or {}
            rb_result = rb_info.get("rollback_result") or {}

            case_records.append(
                {
                    "name": scenario["name"],
                    "intent_id": intent.get("id"),
                    "intent_type": intent.get("type"),
                    "scenario_kind": scenario["kind"],
                    "expected_status": expected_status,
                    "actual_status": actual_status,
                    "matched_expectation": actual_status == expected_status,
                    "final_status": outcome["final_status"],
                    "rollback_executed": bool(rb_info.get("rollback_executed")),
                    "recovery_verified": rb_info.get("recovery_verified"),
                    "verification_time_ms": outcome["verification_time_ms"],
                    "rollback_time_ms": rb_result.get("rollback_time_ms"),
                }
            )

        rollback_benchmark = self.benchmark_rollback_performance(trials=rollback_trials)
        summary = self._summarize(case_records, rollback_benchmark)
        return {
            "summary": summary,
            "cases": case_records,
            "rollback_benchmark": rollback_benchmark,
        }

    def run_live_scenarios(self, net, scenarios, stats_collector=None, rollback_handler=None):
        """
        Execute verification + rollback scenarios against a live Mininet `net` object.

        Each item in `scenarios` is a dict with:
          - name: str
          - intent: dict
          - expected_verification_status: "PASS" | "FAIL" | "ERROR"
          - apply_fn: optional callable(net)
          - execution_report: optional dict
          - post_rollback_verifier: optional callable() -> bool | dict
        """
        pipeline = VerificationPipeline(
            stats_collector=stats_collector,
            rollback_handler=rollback_handler,
        )
        case_records = []

        for scenario in scenarios:
            intent = scenario["intent"]
            pre_snapshot = None
            if stats_collector is not None:
                pre_snapshot = pipeline.capture_pre_intent_state(intent_id=intent.get("id"))

            if scenario.get("apply_fn"):
                scenario["apply_fn"](net)

            outcome = pipeline.verify_and_recover(
                intent=intent,
                net=net,
                execution_report=scenario.get("execution_report"),
                pre_snapshot=pre_snapshot,
                rollback_handler=rollback_handler,
                post_rollback_verifier=scenario.get("post_rollback_verifier"),
            )

            actual_status = outcome["verification_result"]["status"]
            expected_status = scenario["expected_verification_status"]
            rb_info = outcome["rollback"] or {}
            rb_result = rb_info.get("rollback_result") or {}

            case_records.append(
                {
                    "name": scenario["name"],
                    "intent_id": intent.get("id"),
                    "intent_type": intent.get("type"),
                    "scenario_kind": scenario.get("kind", "live"),
                    "expected_status": expected_status,
                    "actual_status": actual_status,
                    "matched_expectation": actual_status == expected_status,
                    "final_status": outcome["final_status"],
                    "rollback_executed": bool(rb_info.get("rollback_executed")),
                    "recovery_verified": rb_info.get("recovery_verified"),
                    "verification_time_ms": outcome["verification_time_ms"],
                    "rollback_time_ms": rb_result.get("rollback_time_ms"),
                }
            )

        summary = self._summarize(case_records, rollback_benchmark=None)
        return {"summary": summary, "cases": case_records}

    def benchmark_rollback_performance(self, trials=20, flows_per_switch=10):
        """Measure OpenFlow snapshot restore latency across repeated rollback trials."""
        env = SimulatedSdnEnvironment()
        for dpid in env.flows:
            for idx in range(flows_per_switch):
                env.flows[dpid].append(
                    {
                        "table_id": 0,
                        "priority": 100 + idx,
                        "match": {"dl_type": 2048, "nw_src": f"10.0.0.{(idx % 4) + 1}"},
                        "actions": ["OUTPUT:2"],
                        "packet_count": idx * 5,
                        "byte_count": idx * 490,
                    }
                )

        stats = StatsCollector(request_fn=env.ryu_request)
        from rollback_manager import RollbackManager

        manager = RollbackManager(stats_collector=stats)
        snapshot = manager.capture_snapshot(intent_id=999)

        latencies = []
        restored_counts = []
        for trial in range(trials):
            res = manager.execute_rollback(intent_id=999, snapshot=snapshot)
            latencies.append(res["rollback_time_ms"])
            restored_counts.append(res["restored_flows_count"])

        sorted_lat = sorted(latencies)
        p95_idx = max(0, min(len(sorted_lat) - 1, math.ceil(0.95 * len(sorted_lat)) - 1))

        return {
            "trials": trials,
            "flows_per_switch": flows_per_switch,
            "total_flows_restored_per_trial": restored_counts[0] if restored_counts else 0,
            "success_rate_pct": manager.get_rollback_metrics()["success_rate_pct"],
            "min_rollback_time_ms": round(min(latencies), 3) if latencies else 0.0,
            "avg_rollback_time_ms": round(sum(latencies) / len(latencies), 3) if latencies else 0.0,
            "p95_rollback_time_ms": round(sorted_lat[p95_idx], 3) if sorted_lat else 0.0,
            "max_rollback_time_ms": round(max(latencies), 3) if latencies else 0.0,
        }

    @staticmethod
    def _summarize(case_records, rollback_benchmark):
        total = len(case_records)
        matched = sum(1 for c in case_records if c["matched_expectation"])
        pass_cases = sum(1 for c in case_records if c["actual_status"] == "PASS")
        fail_cases = sum(1 for c in case_records if c["actual_status"] == "FAIL")
        error_cases = sum(1 for c in case_records if c["actual_status"] == "ERROR")

        failure_scenarios = [c for c in case_records if c["expected_status"] in ("FAIL", "ERROR")]
        rb_triggered = sum(1 for c in failure_scenarios if c["rollback_executed"])
        recovery_checks = [
            c["recovery_verified"]
            for c in failure_scenarios
            if c["recovery_verified"] is not None
        ]
        recovery_passed = sum(1 for r in recovery_checks if r)

        v_times = [c["verification_time_ms"] for c in case_records]
        rb_times = [
            c["rollback_time_ms"]
            for c in case_records
            if c["rollback_time_ms"] is not None
        ]

        summary = {
            "total_scenarios": total,
            "matched_expectations": matched,
            "detection_accuracy_pct": round((matched / total) * 100, 2) if total else 0.0,
            "pass_count": pass_cases,
            "fail_count": fail_cases,
            "error_count": error_cases,
            "failure_scenarios_count": len(failure_scenarios),
            "rollbacks_executed": rb_triggered,
            "rollback_trigger_rate_pct": (
                round((rb_triggered / len(failure_scenarios)) * 100, 2)
                if failure_scenarios
                else 0.0
            ),
            "recovery_verified_count": recovery_passed,
            "recovery_rate_pct": (
                round((recovery_passed / len(recovery_checks)) * 100, 2)
                if recovery_checks
                else 0.0
            ),
            "avg_verification_time_ms": round(sum(v_times) / total, 3) if total else 0.0,
            "avg_case_rollback_time_ms": (
                round(sum(rb_times) / len(rb_times), 3) if rb_times else 0.0
            ),
        }
        if rollback_benchmark:
            summary["rollback_benchmark"] = rollback_benchmark
        return summary

    @staticmethod
    def _build_simulated_scenarios():
        return [
            {
                "name": "block_enforced_pass",
                "kind": "positive",
                "intent": {"id": 1, "type": "block", "src": "h1", "dst": "h2"},
                "apply_fn": lambda env: env.blocked_pairs.add(("h1", "h2")),
                "recovery_check_fn": lambda env: env.is_reachable("h1", "h2"),
                "expected_verification_status": "PASS",
            },
            {
                "name": "block_missed_rule_fail_rollback",
                "kind": "failure_detection",
                "intent": {"id": 2, "type": "block", "src": "h1", "dst": "h2"},
                "apply_fn": lambda env: None,
                "recovery_check_fn": lambda env: env.is_reachable("h1", "h2"),
                "expected_verification_status": "FAIL",
            },
            {
                "name": "allow_enforced_pass",
                "kind": "positive",
                "intent": {"id": 3, "type": "allow", "src": "h1", "dst": "h2"},
                "apply_fn": lambda env: env.blocked_pairs.discard(("h1", "h2")),
                "recovery_check_fn": lambda env: True,
                "expected_verification_status": "PASS",
            },
            {
                "name": "allow_still_blocked_fail_rollback",
                "kind": "failure_detection",
                "intent": {"id": 4, "type": "allow", "src": "h1", "dst": "h2"},
                "apply_fn": lambda env: env.blocked_pairs.add(("h1", "h2")),
                "recovery_check_fn": lambda env: env.is_reachable("h1", "h2"),
                "expected_verification_status": "FAIL",
            },
            {
                "name": "isolate_enforced_pass",
                "kind": "positive",
                "intent": {"id": 5, "type": "isolate", "target": "h1"},
                "apply_fn": lambda env: env.blocked_pairs.update(
                    {("h2", "h1"), ("h3", "h1"), ("h4", "h1")}
                ),
                "recovery_check_fn": lambda env: env.is_reachable("h2", "h1"),
                "expected_verification_status": "PASS",
            },
            {
                "name": "isolate_partial_leak_fail_rollback",
                "kind": "failure_detection",
                "intent": {"id": 6, "type": "isolate", "target": "h1"},
                "apply_fn": lambda env: env.blocked_pairs.update({("h2", "h1"), ("h4", "h1")}),
                "recovery_check_fn": lambda env: env.is_reachable("h2", "h1"),
                "expected_verification_status": "FAIL",
            },
            {
                "name": "route_via_enforced_pass",
                "kind": "positive",
                "intent": {"id": 7, "type": "route_via", "src": "h1", "dst": "h2", "via": "s2"},
                "apply_fn": lambda env: setattr(env, "active_path", ["1", "2", "3"]),
                "recovery_check_fn": lambda env: env.active_path == ["1", "2", "3"],
                "expected_verification_status": "PASS",
            },
            {
                "name": "route_via_bypassed_fail_rollback",
                "kind": "failure_detection",
                "intent": {"id": 8, "type": "route_via", "src": "h1", "dst": "h2", "via": "s2"},
                "apply_fn": lambda env: setattr(env, "active_path", ["1", "3", "4"]),
                "recovery_check_fn": lambda env: env.active_path == ["1", "2", "3"],
                "expected_verification_status": "FAIL",
            },
            {
                "name": "limit_bandwidth_enforced_pass",
                "kind": "positive",
                "intent": {
                    "id": 9,
                    "type": "limit_bandwidth",
                    "src": "h1",
                    "dst": "h2",
                    "mbps": 10,
                },
                "apply_fn": lambda env: env.bandwidth_mbps.__setitem__(("h1", "h2"), 9.5),
                "recovery_check_fn": lambda env: env.get_bandwidth_mbps("h1", "h2") == 100.0,
                "expected_verification_status": "PASS",
            },
            {
                "name": "limit_bandwidth_exceeded_fail_rollback",
                "kind": "failure_detection",
                "intent": {
                    "id": 10,
                    "type": "limit_bandwidth",
                    "src": "h1",
                    "dst": "h2",
                    "mbps": 10,
                },
                "apply_fn": lambda env: env.bandwidth_mbps.__setitem__(("h1", "h2"), 25.0),
                "recovery_check_fn": lambda env: env.get_bandwidth_mbps("h1", "h2") == 100.0,
                "expected_verification_status": "FAIL",
            },
            {
                "name": "compiler_execution_failed_rollback",
                "kind": "failure_detection",
                "intent": {"id": 11, "type": "block", "src": "h1", "dst": "h3"},
                "execution_report": {"execution_status": "FAILED"},
                "apply_fn": lambda env: None,
                "recovery_check_fn": lambda env: env.is_reachable("h1", "h3"),
                "expected_verification_status": "FAIL",
            },
            {
                "name": "compiler_execution_error_rollback",
                "kind": "error_detection",
                "intent": {"id": 12, "type": "limit_bandwidth", "src": "h1", "dst": "h3", "mbps": 5},
                "execution_report": {"execution_status": "ERROR"},
                "apply_fn": lambda env: None,
                "recovery_check_fn": lambda env: env.is_reachable("h1", "h3"),
                "expected_verification_status": "ERROR",
            },
        ]

    @staticmethod
    def export_json(report, output_path):
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)

    @staticmethod
    def export_csv(report, output_path):
        cases = report.get("cases", [])
        if not cases:
            return
        fieldnames = list(cases[0].keys())
        with open(output_path, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(cases)

    @staticmethod
    def format_summary(report):
        s = report["summary"]
        lines = [
            "===== MEMBER 4 EXPERIMENT SUMMARY =====",
            f"Total Scenarios       : {s['total_scenarios']}",
            f"Detection Accuracy    : {s['matched_expectations']}/{s['total_scenarios']} ({s['detection_accuracy_pct']}%)",
            f"PASS / FAIL / ERROR   : {s['pass_count']} / {s['fail_count']} / {s['error_count']}",
            f"Rollbacks Executed    : {s['rollbacks_executed']}/{s['failure_scenarios_count']} ({s['rollback_trigger_rate_pct']}%)",
            f"Recovery Verified     : {s['recovery_verified_count']} ({s['recovery_rate_pct']}%)",
            f"Avg Verification Time : {s['avg_verification_time_ms']} ms",
        ]
        rb = s.get("rollback_benchmark")
        if rb:
            lines.extend(
                [
                    "----- Rollback Performance Benchmark -----",
                    f"Trials                : {rb['trials']} ({rb['total_flows_restored_per_trial']} flows/trial)",
                    f"Success Rate          : {rb['success_rate_pct']}%",
                    f"Latency (min/avg/p95/max): "
                    f"{rb['min_rollback_time_ms']} / {rb['avg_rollback_time_ms']} / "
                    f"{rb['p95_rollback_time_ms']} / {rb['max_rollback_time_ms']} ms",
                ]
            )
        return "\n".join(lines)


if __name__ == "__main__":
    runner = ExperimentRunner()
    report = runner.run_simulated_experiments(rollback_trials=20)
    print(runner.format_summary(report))
    runner.export_json(report, "experiment_results.json")
    runner.export_csv(report, "experiment_results.csv")
    print("\nExported experiment_results.json and experiment_results.csv")
