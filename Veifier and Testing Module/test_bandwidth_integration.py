from verifier import Verifier


def test_bandwidth_within_limit():
    verifier = Verifier()

    intent = {
        "id": 31,
        "type": "limit_bandwidth",
        "src": "h1",
        "dst": "h2",
        "mbps": 10
    }

    test_result = {
        "execution_status": "SUCCESS",
        "measured_mbps": 9
    }

    result = verifier.verify_intent(intent, test_result)

    assert result["status"] == "PASS"
    assert result["intent_id"] == 31


def test_bandwidth_exceeds_limit():
    verifier = Verifier()

    intent = {
        "id": 32,
        "type": "limit_bandwidth",
        "src": "h1",
        "dst": "h2",
        "mbps": 10
    }

    test_result = {
        "execution_status": "SUCCESS",
        "measured_mbps": 15
    }

    result = verifier.verify_intent(intent, test_result)

    assert result["status"] == "FAIL"


def test_bandwidth_compiler_failure():
    verifier = Verifier()

    intent = {
        "id": 33,
        "type": "limit_bandwidth",
        "src": "h1",
        "dst": "h2",
        "mbps": 10
    }

    test_result = {
        "execution_status": "FAILED"
    }

    result = verifier.verify_intent(intent, test_result)

    assert result["status"] == "FAIL"
    assert result["test_type"] == "execution"
