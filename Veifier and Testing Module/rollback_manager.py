class RollbackManager:

    def process_verification(self, verification_result):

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
                "reason": "Verification passed. No rollback is needed."
            }

        if status == "FAIL":
            return {
                "rollback_required": True,
                "status": "ROLLBACK_REQUIRED",
                "intent_id": intent_id,
                "intent_type": intent_type,
                "reason": "Verification failed. Previous network state should be restored."
            }

        if status == "ERROR":
            return {
                "rollback_required": True,
                "status": "ROLLBACK_REQUIRED",
                "intent_id": intent_id,
                "intent_type": intent_type,
                "reason": "Verification encountered an error. Network state should be checked and restored if needed."
            }

        return self._error(f"Unknown verification status: {status}")

    @staticmethod
    def _error(message):
        return {
            "rollback_required": False,
            "status": "ERROR",
            "intent_id": None,
            "intent_type": None,
            "reason": message
        }
