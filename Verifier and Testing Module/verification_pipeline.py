"""
Intent-Based Networking Project
Member 4: Automatic Verification & Recovery Pipeline

Connects PingTester, IperfTester, StatsCollector, Verifier, and RollbackManager
into a single end-to-end automated verification and rollback workflow.
"""

import json
import time
import urllib.error
import urllib.request

from iperf_tester import IperfTester
from ping_tester import PingTester
from rollback_manager import RollbackManager
from verifier import Verifier


class VerificationPipeline:
    """Orchestrates automatic post-intent testing, verification, rollback, and recovery."""

    def __init__(
        self,
        verifier=None,
        ping_tester=None,
        iperf_tester=None,
        rollback_manager=None,
        stats_collector=None,
        rollback_handler=None,
        compiler_base_url=None,
        status_poller=None,
        max_wait_seconds=5.0,
        poll_interval=0.25,
        request_fn=None,
    ):
        self.verifier = verifier or Verifier()
        self.ping_tester = ping_tester or PingTester()
        self.iperf_tester = iperf_tester or IperfTester()
        self.stats_collector = stats_collector
        self.compiler_base_url = compiler_base_url
        self.status_poller = status_poller
        self.max_wait_seconds = max_wait_seconds
        self.poll_interval = poll_interval
        self._request_fn = request_fn
        self.rollback_manager = rollback_manager or RollbackManager(
            stats_collector=stats_collector,
            rollback_handler=rollback_handler,
            compiler_base_url=compiler_base_url,
            request_fn=request_fn,
        )
        self.rollback_handler = rollback_handler
        self.history = []

    def capture_pre_intent_state(self, intent_id=None, flows=None, metadata=None):
        """Capture a pre-intent snapshot via RollbackManager before applying rules."""
        return self.rollback_manager.capture_snapshot(
            intent_id=intent_id,
            flows=flows,
            metadata=metadata,
        )

    def verify_and_recover(
        self,
        intent,
        net=None,
        execution_report=None,
        pre_snapshot=None,
        rollback_handler=None,
        post_rollback_verifier=None,
        auto_rollback=True,
        bidirectional_isolation=False,
        status_poller=None,
        max_wait_seconds=None,
        poll_interval=None,
    ):
        """
        Run automatic behavioral tests for an applied intent, verify against the
        expected network state, and trigger rollback + recovery check on failure.
        """
        start_time = time.perf_counter()

        if not isinstance(intent, dict):
            verification_result = self.verifier.verify_intent(intent, {})
            rollback_outcome = self._maybe_rollback(
                verification_result,
                auto_rollback=auto_rollback,
                rollback_handler=rollback_handler,
                pre_snapshot=pre_snapshot,
                post_rollback_verifier=post_rollback_verifier,
            )
            return self._build_summary(
                intent=intent,
                test_result={},
                verification_result=verification_result,
                rollback_outcome=rollback_outcome,
                start_time=start_time,
            )

        test_result = dict(execution_report) if isinstance(execution_report, dict) else {}
        test_result.setdefault("execution_status", "SUCCESS")

        if test_result.get("execution_status") == "SENT":
            test_result = self._wait_for_final_status(
                intent_id=intent.get("id"),
                test_result=test_result,
                status_poller=status_poller,
                max_wait_seconds=max_wait_seconds,
                poll_interval=poll_interval,
            )

        exec_status = test_result.get("execution_status")
        if exec_status in (None, "SUCCESS"):
            test_result = self._collect_test_measurements(
                intent=intent,
                net=net,
                test_result=test_result,
                bidirectional_isolation=bidirectional_isolation,
            )

        if test_result.get("_probe_error"):
            verification_result = {
                "status": "ERROR",
                "intent_id": intent.get("id"),
                "intent_type": intent.get("type"),
                "test_type": test_result.get("_probe_test_type", "probe"),
                "expected_result": None,
                "actual_result": None,
                "failure_reason": test_result["_probe_error"],
            }
        elif test_result.get("_connectivity_failed"):
            verification_result = {
                "status": "FAIL",
                "intent_id": intent.get("id"),
                "intent_type": intent.get("type"),
                "test_type": "routing",
                "expected_result": f"PATH_MUST_INCLUDE_{intent.get('via')}_WITH_CONNECTIVITY",
                "actual_result": (
                    f"PING_FAILED; ACTUAL_PATH: {test_result.get('actual_path', [])}"
                ),
                "failure_reason": test_result["_connectivity_failed"],
            }
        else:
            verification_result = self.verifier.verify_intent(intent, test_result)

        rollback_outcome = self._maybe_rollback(
            verification_result,
            auto_rollback=auto_rollback,
            rollback_handler=rollback_handler,
            pre_snapshot=pre_snapshot,
            post_rollback_verifier=post_rollback_verifier,
        )

        summary = self._build_summary(
            intent=intent,
            test_result=test_result,
            verification_result=verification_result,
            rollback_outcome=rollback_outcome,
            start_time=start_time,
        )
        self.history.append(summary)
        return summary

    def _collect_test_measurements(
        self,
        intent,
        net,
        test_result,
        bidirectional_isolation=False,
    ):
        """Run automatic Mininet/Ryu probes for any missing behavioral test fields."""
        intent_type = intent.get("type")

        if intent_type in ("block", "allow"):
            if "ping_success" not in test_result and net is not None:
                src = intent.get("src")
                dst = intent.get("dst")
                if not src or not dst:
                    test_result["_probe_error"] = "Intent missing 'src' or 'dst' for ping test"
                    test_result["_probe_test_type"] = "ping"
                    return test_result
                probe = self.ping_tester.test_ping(net, src, dst)
                test_result["probe_details"] = probe
                if probe.get("status") == "ERROR":
                    test_result["_probe_error"] = probe.get("message", "Ping test error")
                    test_result["_probe_test_type"] = "ping"
                else:
                    test_result["ping_success"] = probe.get("ping_success")
            return test_result

        if intent_type == "isolate":
            if "ping_results" not in test_result and net is not None:
                target = intent.get("target")
                if not target:
                    test_result["_probe_error"] = "Intent missing 'target' for isolation test"
                    test_result["_probe_test_type"] = "isolation"
                    return test_result
                peer_hosts = (
                    intent.get("hosts")
                    if "hosts" in intent
                    else intent.get("isolation_scope")
                )
                probe = self.ping_tester.test_isolation(
                    net,
                    target,
                    peer_hosts=peer_hosts,
                    bidirectional=bidirectional_isolation,
                )
                test_result["probe_details"] = probe
                if probe.get("status") == "ERROR":
                    test_result["_probe_error"] = probe.get("message", "Isolation test error")
                    test_result["_probe_test_type"] = "isolation"
                else:
                    test_result["ping_results"] = probe.get("ping_results")
            return test_result

        if intent_type == "route_via":
            if "actual_path" not in test_result and net is not None:
                src = intent.get("src")
                dst = intent.get("dst")
                if not src or not dst:
                    test_result["_probe_error"] = "Intent missing 'src' or 'dst' for route test"
                    test_result["_probe_test_type"] = "routing"
                    return test_result
                if self.stats_collector is None:
                    test_result["_probe_error"] = (
                        "Cannot infer actual_path automatically without stats_collector or execution_report"
                    )
                    test_result["_probe_test_type"] = "routing"
                    return test_result

                try:
                    before_flows = self.stats_collector.get_all_flow_stats()
                    probe = self.ping_tester.test_ping(net, src, dst)
                    after_flows = self.stats_collector.get_all_flow_stats()
                except Exception as exc:
                    test_result["_probe_error"] = f"Failed to collect route path stats: {exc}"
                    test_result["_probe_test_type"] = "routing"
                    return test_result

                test_result["probe_details"] = probe
                if probe.get("status") == "ERROR":
                    test_result["_probe_error"] = probe.get("message", "Route ping error")
                    test_result["_probe_test_type"] = "routing"
                    return test_result

                src_ip = net.get(src).IP()
                dst_ip = net.get(dst).IP()
                actual_path = self.stats_collector.infer_active_path(
                    before_flows,
                    after_flows,
                    src_ip=src_ip,
                    dst_ip=dst_ip,
                )
                test_result["ping_success"] = probe.get("ping_success")
                test_result["actual_path"] = actual_path
                if not probe.get("ping_success"):
                    test_result["_connectivity_failed"] = (
                        f"Ping between {src} and {dst} failed while checking route via {intent.get('via')}"
                    )
            elif test_result.get("ping_success") is False:
                test_result["_connectivity_failed"] = (
                    f"Connectivity failed along route {test_result.get('actual_path')}"
                )
            return test_result

        if intent_type == "limit_bandwidth":
            if "measured_mbps" not in test_result and net is not None:
                src = intent.get("src")
                dst = intent.get("dst")
                if not src or not dst:
                    test_result["_probe_error"] = "Intent missing 'src' or 'dst' for bandwidth test"
                    test_result["_probe_test_type"] = "bandwidth"
                    return test_result
                probe = self.iperf_tester.test_bandwidth(net, src, dst)
                test_result["probe_details"] = probe
                if probe.get("status") == "ERROR":
                    test_result["_probe_error"] = probe.get("message", "iperf test error")
                    test_result["_probe_test_type"] = "bandwidth"
                else:
                    test_result["measured_mbps"] = probe.get("measured_mbps")
            return test_result

        return test_result

    def _wait_for_final_status(
        self,
        intent_id,
        test_result,
        status_poller=None,
        max_wait_seconds=None,
        poll_interval=None,
    ):
        """Poll for a final execution_status when compiler initially returns 'SENT'."""
        poller = status_poller or self.status_poller
        if poller is None and self.compiler_base_url is not None and intent_id is not None:
            poller = self._build_http_status_poller(self.compiler_base_url)

        if poller is None:
            return test_result

        wait_limit = self.max_wait_seconds if max_wait_seconds is None else max_wait_seconds
        interval = self.poll_interval if poll_interval is None else poll_interval
        deadline = time.monotonic() + max(0.0, wait_limit)

        while test_result.get("execution_status") == "SENT":
            try:
                update = poller(intent_id)
                if isinstance(update, dict):
                    test_result.update(update)
            except Exception as exc:
                test_result["_probe_error"] = f"Failed polling execution status: {exc}"
                test_result["_probe_test_type"] = "execution"
                return test_result

            if test_result.get("execution_status") != "SENT":
                break
            if time.monotonic() >= deadline:
                break
            if interval > 0:
                time.sleep(min(interval, max(0.0, deadline - time.monotonic())))

        return test_result

    def _build_http_status_poller(self, base_url):
        clean_base = base_url.rstrip("/")

        def _poll(intent_id):
            path = f"/intent/{intent_id}"
            if self._request_fn is not None:
                resp = self._request_fn("GET", path, None)
                if isinstance(resp, tuple) and len(resp) == 2:
                    _, data = resp
                    return data
                return resp

            url = f"{clean_base}{path}"
            req = urllib.request.Request(url, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    raw = resp.read().decode("utf-8").strip()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace").strip()
                try:
                    return json.loads(raw) if raw else {"execution_status": "ERROR", "error": str(exc)}
                except json.JSONDecodeError:
                    return {"execution_status": "ERROR", "error": raw or str(exc)}

        return _poll

    def _maybe_rollback(
        self,
        verification_result,
        auto_rollback,
        rollback_handler,
        pre_snapshot,
        post_rollback_verifier,
    ):
        if not auto_rollback:
            decision = self.rollback_manager.process_verification(verification_result)
            return {
                "decision": decision,
                "rollback_executed": False,
                "rollback_result": None,
                "recovery_verified": None,
                "final_status": decision["status"],
            }

        return self.rollback_manager.handle_verification_and_rollback(
            verification_result,
            rollback_handler=rollback_handler or self.rollback_handler,
            snapshot=pre_snapshot,
            post_rollback_verifier=post_rollback_verifier,
        )

    @staticmethod
    def _build_summary(
        intent,
        test_result,
        verification_result,
        rollback_outcome,
        start_time,
    ):
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 3)
        v_status = verification_result.get("status")

        if v_status == "PASS":
            final_status = "VERIFIED"
        elif rollback_outcome and rollback_outcome.get("rollback_executed"):
            final_status = "ROLLED_BACK"
        elif rollback_outcome and rollback_outcome.get("final_status") == "ROLLBACK_FAILED":
            final_status = "ROLLBACK_FAILED"
        else:
            final_status = v_status or "ERROR"

        clean_test_result = {
            k: v for k, v in test_result.items() if not k.startswith("_")
        }

        return {
            "intent_id": intent.get("id") if isinstance(intent, dict) else None,
            "intent_type": intent.get("type") if isinstance(intent, dict) else None,
            "final_status": final_status,
            "verification_result": verification_result,
            "test_result": clean_test_result,
            "rollback": rollback_outcome,
            "verification_time_ms": elapsed_ms,
        }

    def get_pipeline_metrics(self):
        """Return aggregate verification & rollback metrics across all pipeline runs."""
        total = len(self.history)
        verified = sum(1 for r in self.history if r["final_status"] == "VERIFIED")
        rolled_back = sum(1 for r in self.history if r["final_status"] == "ROLLED_BACK")
        rb_failed = sum(1 for r in self.history if r["final_status"] == "ROLLBACK_FAILED")
        v_times = [r["verification_time_ms"] for r in self.history]

        return {
            "total_runs": total,
            "verified_count": verified,
            "rolled_back_count": rolled_back,
            "rollback_failed_count": rb_failed,
            "avg_verification_time_ms": round(sum(v_times) / total, 3) if total else 0.0,
            "rollback_metrics": self.rollback_manager.get_rollback_metrics(),
        }
