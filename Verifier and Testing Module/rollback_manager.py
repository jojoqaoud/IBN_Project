"""
Intent-Based Networking Project
Member 4: Rollback Manager Module

Responsibilities:
1. Decide whether rollback is required from a verification result.
2. Capture pre-intent OpenFlow state snapshots.
3. Execute actual rollback via a compiler/controller handler or Ryu REST snapshot restore.
4. Track rollback execution latency and recovery confirmation.
"""

import json
import time
import urllib.error
import urllib.request


class RollbackManager:
    """Evaluates verification outcomes and executes state rollback when intents fail."""

    def __init__(
        self,
        stats_collector=None,
        rollback_handler=None,
        compiler_base_url=None,
        verify_deletion=True,
        request_fn=None,
    ):
        self.stats_collector = stats_collector
        self.compiler_base_url = compiler_base_url
        self.verify_deletion = verify_deletion
        self._request_fn = request_fn
        if rollback_handler is not None:
            self.rollback_handler = rollback_handler
        elif compiler_base_url is not None:
            self.rollback_handler = self.create_http_delete_handler(
                base_url=compiler_base_url,
                request_fn=request_fn,
                stats_collector=stats_collector,
                verify_deletion=verify_deletion,
            )
        else:
            self.rollback_handler = None
        self.snapshots = {}
        self.last_snapshot = None
        self.rollback_history = []

    @staticmethod
    def create_http_delete_handler(
        base_url="http://127.0.0.1:8080",
        timeout=5.0,
        request_fn=None,
        stats_collector=None,
        verify_deletion=True,
    ):
        """
        Build a rollback_handler that calls Member 3's `DELETE /intent/{id}` endpoint
        and optionally verifies cookie removal via Ryu `StatsCollector`.
        """
        clean_base = base_url.rstrip("/")

        def _http_delete(intent_id, snapshot=None):
            if intent_id is None:
                return {
                    "success": False,
                    "restored_switches": [],
                    "restored_flows_count": 0,
                    "deletion_verified": False,
                    "reason": "Cannot call DELETE /intent/{id} without intent_id.",
                }

            path = f"/intent/{intent_id}"
            status_code = 200
            if request_fn is not None:
                resp = request_fn("DELETE", path, None)
                if isinstance(resp, tuple) and len(resp) == 2:
                    status_code, data = resp
                else:
                    data = resp
            else:
                url = f"{clean_base}{path}"
                req = urllib.request.Request(url, method="DELETE")
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        status_code = resp.status
                        raw = resp.read().decode("utf-8").strip()
                        data = json.loads(raw) if raw else {}
                except urllib.error.HTTPError as exc:
                    status_code = exc.code
                    raw = exc.read().decode("utf-8", errors="replace").strip()
                    try:
                        data = json.loads(raw) if raw else {"error": str(exc)}
                    except json.JSONDecodeError:
                        data = {"error": raw or str(exc)}
                except urllib.error.URLError as exc:
                    return {
                        "success": False,
                        "restored_switches": [],
                        "restored_flows_count": 0,
                        "deletion_verified": False,
                        "reason": f"Cannot reach compiler DELETE endpoint at {url}: {exc.reason}",
                    }

            if not isinstance(data, dict):
                return {
                    "success": False,
                    "restored_switches": [],
                    "restored_flows_count": 0,
                    "deletion_verified": False,
                    "reason": f"Unexpected DELETE response type: {type(data).__name__}",
                }

            exec_status = data.get("execution_status") or data.get("status")
            ok_http = 200 <= int(status_code) < 300
            ok_status = (
                data.get("success") is True
                or exec_status in ("ROLLBACK_SENT", "DELETED", "ROLLED_BACK", "SUCCESS", "OK")
            )
            succeeded = ok_http and ok_status

            removed_rules = data.get("removed_rules") or []
            restored_switches = data.get("restored_switches")
            if restored_switches is None:
                seen = []
                for rule in removed_rules:
                    if isinstance(rule, dict) and rule.get("switch_id") is not None:
                        sw = f"s{rule['switch_id']}"
                        if sw not in seen:
                            seen.append(sw)
                restored_switches = seen

            removed_count = data.get(
                "removed_rule_count",
                data.get("removed_flows_count", len(removed_rules)),
            )

            deletion_verified = None
            reason = data.get("reason") or data.get("message") or data.get("error")
            if succeeded and verify_deletion and stats_collector is not None and removed_rules:
                check = stats_collector.verify_cookies_removed(removed_rules)
                deletion_verified = check["verified"]
                if not deletion_verified:
                    succeeded = False
                    reason = (
                        f"DELETE {path} returned {exec_status}, but cookies still remain "
                        f"on switches: {check['remaining_cookies']}"
                    )

            if not reason:
                reason = (
                    f"DELETE {path} succeeded ({exec_status})."
                    if succeeded
                    else f"DELETE {path} failed (HTTP {status_code}, status={exec_status})."
                )

            return {
                "success": succeeded,
                "restored_switches": restored_switches,
                "restored_flows_count": removed_count,
                "deletion_verified": deletion_verified,
                "raw_response": data,
                "reason": reason,
            }

        return _http_delete

    def process_verification(self, verification_result):
        """Determine whether rollback is required based on a verification result dict."""
        if not isinstance(verification_result, dict):
            return self._error("Verification result must be a dictionary")

        status = verification_result.get("status")
        intent_id = verification_result.get("intent_id")
        intent_type = verification_result.get("intent_type")

        if status == "PASS":
            return {
                "rollback_required": False,
                "status": "NO_ROLLBACK",
                "intent_id": intent_id,
                "intent_type": intent_type,
                "reason": "Verification passed. No rollback is needed.",
            }

        if status == "FAIL":
            return {
                "rollback_required": True,
                "status": "ROLLBACK_REQUIRED",
                "intent_id": intent_id,
                "intent_type": intent_type,
                "reason": "Verification failed. Previous network state should be restored.",
            }

        if status == "ERROR":
            return {
                "rollback_required": True,
                "status": "ROLLBACK_REQUIRED",
                "intent_id": intent_id,
                "intent_type": intent_type,
                "reason": (
                    "Verification encountered an error. "
                    "Network state should be checked and restored if needed."
                ),
            }

        return self._error(f"Unknown verification status: {status}")

    def capture_snapshot(self, intent_id=None, flows=None, metadata=None):
        """
        Capture the network flow state before an intent is applied.

        If flows is omitted and a stats_collector is configured, queries live Ryu
        flow tables automatically.
        """
        captured_flows = flows
        if captured_flows is None and self.stats_collector is not None:
            captured_flows = self.stats_collector.get_all_flow_stats()

        snapshot = {
            "intent_id": intent_id,
            "captured_at": time.time(),
            "flows": captured_flows,
            "metadata": dict(metadata) if metadata else {},
        }

        if intent_id is not None:
            self.snapshots[intent_id] = snapshot
        self.last_snapshot = snapshot
        return snapshot

    def execute_rollback(self, intent_id=None, rollback_handler=None, snapshot=None):
        """
        Execute rollback to restore the pre-intent network state and measure latency.

        Uses the provided rollback_handler (or self.rollback_handler) if available,
        otherwise restores the captured OpenFlow snapshot via self.stats_collector.
        """
        handler = rollback_handler or self.rollback_handler
        snap = snapshot
        if snap is None and intent_id is not None:
            snap = self.snapshots.get(intent_id)
        if snap is None:
            snap = self.last_snapshot

        start_time = time.perf_counter()

        try:
            if handler is not None:
                handler_result = handler(intent_id, snap)
                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 3)

                if isinstance(handler_result, dict):
                    succeeded = bool(
                        handler_result.get(
                            "success",
                            handler_result.get("status") in ("ROLLED_BACK", "SUCCESS", "OK"),
                        )
                    )
                    restored_switches = handler_result.get("restored_switches", [])
                    restored_flows = handler_result.get("restored_flows_count", 0)
                    deletion_verified = handler_result.get("deletion_verified")
                    reason = handler_result.get(
                        "reason",
                        "Rollback executed via handler."
                        if succeeded
                        else "Rollback handler reported failure.",
                    )
                else:
                    succeeded = handler_result is not False
                    restored_switches = []
                    restored_flows = 0
                    deletion_verified = None
                    reason = (
                        "Rollback executed via handler."
                        if succeeded
                        else "Rollback handler returned False."
                    )

                record = {
                    "status": "ROLLED_BACK" if succeeded else "ROLLBACK_FAILED",
                    "intent_id": intent_id,
                    "rollback_executed": succeeded,
                    "rollback_time_ms": elapsed_ms,
                    "restored_switches": restored_switches,
                    "restored_flows_count": restored_flows,
                    "deletion_verified": deletion_verified,
                    "reason": reason,
                }
                self.rollback_history.append(record)
                return record

            if (
                self.stats_collector is not None
                and isinstance(snap, dict)
                and isinstance(snap.get("flows"), dict)
            ):
                restore_info = self.stats_collector.restore_flow_snapshot(snap["flows"])
                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 3)
                record = {
                    "status": "ROLLED_BACK",
                    "intent_id": intent_id,
                    "rollback_executed": True,
                    "rollback_time_ms": elapsed_ms,
                    "restored_switches": restore_info.get("restored_switches", []),
                    "restored_flows_count": restore_info.get("restored_flows_count", 0),
                    "reason": "Restored pre-intent OpenFlow snapshot via Ryu REST.",
                }
                self.rollback_history.append(record)
                return record

            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 3)
            record = {
                "status": "ERROR",
                "intent_id": intent_id,
                "rollback_executed": False,
                "rollback_time_ms": elapsed_ms,
                "restored_switches": [],
                "restored_flows_count": 0,
                "reason": "No rollback handler or flow snapshot available to execute rollback.",
            }
            self.rollback_history.append(record)
            return record

        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 3)
            record = {
                "status": "ROLLBACK_FAILED",
                "intent_id": intent_id,
                "rollback_executed": False,
                "rollback_time_ms": elapsed_ms,
                "restored_switches": [],
                "restored_flows_count": 0,
                "reason": f"Rollback execution raised an error: {exc}",
            }
            self.rollback_history.append(record)
            return record

    def handle_verification_and_rollback(
        self,
        verification_result,
        rollback_handler=None,
        snapshot=None,
        post_rollback_verifier=None,
    ):
        """
        Evaluate verification_result, execute rollback if required, and optionally
        verify post-rollback network recovery.
        """
        decision = self.process_verification(verification_result)
        if not decision["rollback_required"]:
            return {
                "decision": decision,
                "rollback_executed": False,
                "rollback_result": None,
                "recovery_verified": None,
                "final_status": decision["status"],
            }

        intent_id = decision.get("intent_id")
        rollback_result = self.execute_rollback(
            intent_id=intent_id,
            rollback_handler=rollback_handler,
            snapshot=snapshot,
        )

        recovery_verified = None
        if rollback_result["rollback_executed"] and post_rollback_verifier is not None:
            try:
                recovery_check = post_rollback_verifier()
                if isinstance(recovery_check, dict):
                    recovery_verified = recovery_check.get("status") in ("PASS", "SUCCESS")
                else:
                    recovery_verified = bool(recovery_check)
            except Exception:
                recovery_verified = False

        return {
            "decision": decision,
            "rollback_executed": rollback_result["rollback_executed"],
            "rollback_result": rollback_result,
            "recovery_verified": recovery_verified,
            "final_status": rollback_result["status"],
        }

    def get_rollback_metrics(self):
        """Return aggregate rollback performance statistics across recorded rollbacks."""
        total = len(self.rollback_history)
        succeeded = sum(1 for r in self.rollback_history if r["rollback_executed"])
        failed = total - succeeded
        times = [r["rollback_time_ms"] for r in self.rollback_history]

        return {
            "total_rollbacks": total,
            "succeeded": succeeded,
            "failed": failed,
            "success_rate_pct": round((succeeded / total) * 100, 2) if total else 0.0,
            "avg_rollback_time_ms": round(sum(times) / total, 3) if total else 0.0,
            "min_rollback_time_ms": min(times) if times else 0.0,
            "max_rollback_time_ms": max(times) if times else 0.0,
        }

    @staticmethod
    def _error(message):
        return {
            "rollback_required": False,
            "status": "ERROR",
            "intent_id": None,
            "intent_type": None,
            "reason": message,
        }
