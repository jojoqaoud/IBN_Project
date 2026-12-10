from rollback_manager import RollbackManager


def test_no_rollback_when_verification_passes():
    manager = RollbackManager()

    result = manager.process_verification({
        "status": "PASS",
        "intent_id": 1,
        "intent_type": "block"
    })

    assert result["rollback_required"] is False
    assert result["status"] == "NO_ROLLBACK"


def test_rollback_when_verification_fails():
    manager = RollbackManager()

    result = manager.process_verification({
        "status": "FAIL",
        "intent_id": 2,
        "intent_type": "isolate"
    })

    assert result["rollback_required"] is True
    assert result["status"] == "ROLLBACK_REQUIRED"


def test_rollback_when_verification_has_error():
    manager = RollbackManager()

    result = manager.process_verification({
        "status": "ERROR",
        "intent_id": 3,
        "intent_type": "route_via"
    })

    assert result["rollback_required"] is True
    assert result["status"] == "ROLLBACK_REQUIRED"


def test_invalid_verification_result():
    manager = RollbackManager()

    result = manager.process_verification(None)

    assert result["status"] == "ERROR"
    assert result["rollback_required"] is False


def test_unknown_verification_status():
    manager = RollbackManager()

    result = manager.process_verification({
        "status": "UNKNOWN"
    })

    assert result["status"] == "ERROR"
