"""
Intent-Based Networking Project
Member 4: Verifier Module

Responsibilities:
1. Verify block and allow intents.
2. Verify isolate intents.
3. Verify route_via intents.
4. Verify limit_bandwidth intents.
5. Check compiler execution status.
6. Return structured verification results.
"""

import math


class Verifier:

    def __init__(self, bandwidth_tolerance=0.10, min_bandwidth_ratio=0.0):
        self.bandwidth_tolerance = bandwidth_tolerance
        self.min_bandwidth_ratio = min_bandwidth_ratio

    # ==========================================
    # 1. BLOCK / ALLOW VERIFICATION
    # ==========================================

    def verify_ping(self, intent_type, ping_success):

        if not isinstance(ping_success, bool):
            return self._error(
                "ping",
                "ping_success must be True or False"
            )

        if intent_type == "block":
            passed = not ping_success
            expected = "CONNECTION_BLOCKED"

        elif intent_type == "allow":
            passed = ping_success
            expected = "CONNECTION_ALLOWED"

        else:
            return self._error(
                "ping",
                f"Unsupported intent type: {intent_type}"
            )

        actual = (
            "CONNECTION_ALLOWED"
            if ping_success
            else "CONNECTION_BLOCKED"
        )

        return self._result(
            passed,
            "ping",
            expected,
            actual
        )

    # ==========================================
    # 2. ISOLATION VERIFICATION
    # ==========================================

    def verify_isolation(self, ping_results, expected_hosts=None, target=None):

        if not isinstance(ping_results, dict):
            return self._error(
                "isolation",
                "ping_results must be a dictionary"
            )

        if not ping_results:
            return self._error(
                "isolation",
                "No isolation test results provided"
            )

        if not all(
            isinstance(value, bool)
            for value in ping_results.values()
        ):
            return self._error(
                "isolation",
                "All ping results must be boolean values"
            )

        hosts_to_check = list(ping_results.keys())
        if expected_hosts is not None:
            if not isinstance(expected_hosts, (list, tuple, set)) or not expected_hosts:
                return self._error(
                    "isolation",
                    "hosts scope must be a non-empty list of host names"
                )
            if not all(isinstance(h, str) and h.strip() for h in expected_hosts):
                return self._error(
                    "isolation",
                    "Every host in isolation scope must be a non-empty string"
                )
            scoped_peers = []
            for h in expected_hosts:
                name = h.strip()
                if target and name == target:
                    continue
                if name not in scoped_peers:
                    scoped_peers.append(name)

            if not scoped_peers:
                return self._error(
                    "isolation",
                    "No peer hosts remain in isolation scope"
                )

            missing_hosts = [h for h in scoped_peers if h not in ping_results]
            if missing_hosts:
                return self._error(
                    "isolation",
                    f"Missing isolation test results for scoped hosts: {missing_hosts}"
                )
            hosts_to_check = scoped_peers

        failed_connections = [
            host
            for host in hosts_to_check
            if ping_results[host]
        ]

        passed = len(failed_connections) == 0

        return self._result(
            passed=passed,
            test_type="isolation",
            expected="ALL_TARGET_CONNECTIONS_BLOCKED",
            actual=(
                "ALL_TARGET_CONNECTIONS_BLOCKED"
                if passed
                else "SOME_CONNECTIONS_STILL_ALLOWED"
            ),
            failure_reason=(
                None if passed
                else f"Isolation failed for: {failed_connections}"
            )
        )

    # ==========================================
    # 3. ROUTING VERIFICATION
    # ==========================================

    def verify_route(self, required_switch, actual_path):

        if not isinstance(required_switch, str) or not required_switch:
            return self._error(
                "routing",
                "Required switch must be a non-empty string"
            )

        if not isinstance(actual_path, list):
            return self._error(
                "routing",
                "actual_path must be a list"
            )

        if not actual_path:
            return self._error(
                "routing",
                "Actual network path is empty"
            )

        passed = required_switch in actual_path

        return self._result(
            passed=passed,
            test_type="routing",
            expected=f"PATH_MUST_INCLUDE_{required_switch}",
            actual=f"ACTUAL_PATH: {actual_path}",
            failure_reason=(
                None if passed
                else f"Required switch {required_switch} not found in path"
            )
        )

    # ==========================================
    # 4. BANDWIDTH VERIFICATION
    # ==========================================

    def verify_bandwidth(self, expected_mbps, measured_mbps, min_mbps=None):

        if not self._is_valid_number(expected_mbps):
            return self._error(
                "bandwidth",
                "Expected bandwidth must be a positive number"
            )

        if not self._is_valid_number(
            measured_mbps,
            allow_zero=True
        ):
            return self._error(
                "bandwidth",
                "Measured bandwidth must be non-negative"
            )

        maximum_allowed = (
            expected_mbps * (1 + self.bandwidth_tolerance)
        )

        effective_min = min_mbps
        if effective_min is None and self.min_bandwidth_ratio > 0:
            effective_min = expected_mbps * self.min_bandwidth_ratio

        if effective_min is not None:
            if not self._is_valid_number(effective_min, allow_zero=True):
                return self._error(
                    "bandwidth",
                    "Minimum bandwidth threshold must be non-negative"
                )
            passed = (measured_mbps > 0) and (effective_min <= measured_mbps <= maximum_allowed)
            expected_desc = f"{effective_min:.2f} <= Bandwidth <= {maximum_allowed:.2f} Mbps"
        else:
            passed = (measured_mbps > 0) and (measured_mbps <= maximum_allowed)
            expected_desc = f"0 < Bandwidth <= {maximum_allowed:.2f} Mbps"

        if measured_mbps == 0:
            failure_reason = "Measured bandwidth is 0 Mbps (no active connectivity / dead link)"
        elif effective_min is not None and measured_mbps < effective_min:
            failure_reason = f"Measured bandwidth below minimum threshold ({effective_min:.2f} Mbps)"
        elif measured_mbps > maximum_allowed:
            failure_reason = "Measured bandwidth exceeds allowed limit"
        else:
            failure_reason = None

        return self._result(
            passed=passed,
            test_type="bandwidth",
            expected=expected_desc,
            actual=f"Measured bandwidth = {measured_mbps} Mbps",
            failure_reason=failure_reason
        )

    # ==========================================
    # 5. MAIN VERIFICATION FUNCTION
    # ==========================================

    def verify_intent(self, intent, test_result):

        if not isinstance(intent, dict):
            return self._error(
                "intent",
                "Intent must be a dictionary"
            )

        if not isinstance(test_result, dict):
            return self._error(
                "intent",
                "Test result must be a dictionary"
            )

        intent_type = intent.get("type")
        intent_id = intent.get("id")

        # Check compiler execution status if provided
        execution_status = test_result.get("execution_status")

        if execution_status == "FAILED":

            result = self._result(
                passed=False,
                test_type="execution",
                expected="SUCCESS",
                actual="FAILED",
                failure_reason=(
                    "Compiler failed to install the flow rules"
                )
            )

        elif execution_status == "ERROR":

            result = self._error(
                "execution",
                "Compiler encountered an execution error",
                intent_id,
                intent_type
            )

        elif execution_status == "SENT":

            result = self._error(
                "execution",
                "Intent execution is still pending (SENT); waiting for final status",
                intent_id,
                intent_type
            )

        elif execution_status not in (None, "SUCCESS"):

            result = self._error(
                "execution",
                f"Invalid execution status: {execution_status}",
                intent_id,
                intent_type
            )

        elif intent_type in ("block", "allow"):

            result = self.verify_ping(
                intent_type,
                test_result.get("ping_success")
            )

        elif intent_type == "isolate":

            expected_hosts = (
                intent.get("hosts")
                if "hosts" in intent
                else intent.get("isolation_scope")
            )
            result = self.verify_isolation(
                test_result.get("ping_results"),
                expected_hosts=expected_hosts,
                target=intent.get("target"),
            )

        elif intent_type == "route_via":

            result = self.verify_route(
                intent.get("via"),
                test_result.get("actual_path")
            )

        elif intent_type == "limit_bandwidth":

            result = self.verify_bandwidth(
                intent.get("mbps"),
                test_result.get("measured_mbps"),
                min_mbps=intent.get("min_mbps"),
            )

        else:

            return self._error(
                "intent",
                f"Unsupported intent type: {intent_type}",
                intent_id,
                intent_type
            )

        result["intent_id"] = intent_id
        result["intent_type"] = intent_type

        return result

    # ==========================================
    # 6. STANDARD RESULT FORMAT
    # ==========================================

    @staticmethod
    def _result(
        passed,
        test_type,
        expected,
        actual,
        failure_reason=None
    ):

        return {
            "status": "PASS" if passed else "FAIL",
            "test_type": test_type,
            "expected_result": expected,
            "actual_result": actual,
            "failure_reason": failure_reason
        }

    # ==========================================
    # 7. ERROR HANDLING
    # ==========================================

    @staticmethod
    def _error(
        test_type,
        message,
        intent_id=None,
        intent_type=None
    ):

        return {
            "status": "ERROR",
            "intent_id": intent_id,
            "intent_type": intent_type,
            "test_type": test_type,
            "expected_result": None,
            "actual_result": None,
            "failure_reason": message
        }

    # ==========================================
    # 8. VALIDATION HELPER
    # ==========================================

    @staticmethod
    def _is_valid_number(value, allow_zero=False):

        if isinstance(value, bool):
            return False

        if not isinstance(value, (int, float)):
            return False

        if not math.isfinite(value):
            return False

        if allow_zero:
            return value >= 0

        return value > 0
