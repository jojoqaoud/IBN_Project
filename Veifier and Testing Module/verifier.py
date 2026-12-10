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

    def __init__(self, bandwidth_tolerance=0.10):
        self.bandwidth_tolerance = bandwidth_tolerance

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

    def verify_isolation(self, ping_results):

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

        failed_connections = [
            host
            for host, success in ping_results.items()
            if success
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

    def verify_bandwidth(self, expected_mbps, measured_mbps):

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

        passed = measured_mbps <= maximum_allowed

        return self._result(
            passed=passed,
            test_type="bandwidth",
            expected=f"Bandwidth <= {maximum_allowed:.2f} Mbps",
            actual=f"Measured bandwidth = {measured_mbps} Mbps",
            failure_reason=(
                None if passed
                else "Measured bandwidth exceeds allowed limit"
            )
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

            result = self.verify_isolation(
                test_result.get("ping_results")
            )

        elif intent_type == "route_via":

            result = self.verify_route(
                intent.get("via"),
                test_result.get("actual_path")
            )

        elif intent_type == "limit_bandwidth":

            result = self.verify_bandwidth(
                intent.get("mbps"),
                test_result.get("measured_mbps")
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
