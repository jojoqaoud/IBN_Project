from verifier import Verifier


def test_route_via_success():
    verifier = Verifier()

    intent = {
        "id": 21,
        "type": "route_via",
        "src": "h1",
        "dst": "h2",
        "via": "s2"
    }

    test_result = {
        "execution_status": "SUCCESS",
        "actual_path": ["s1", "s2", "s3"]
    }

    result = verifier.verify_intent(intent, test_result)

    assert result["status"] == "PASS"
    assert result["intent_id"] == 21


def test_route_via_wrong_path():
    verifier = Verifier()

    intent = {
        "id": 22,
        "type": "route_via",
        "src": "h1",
        "dst": "h2",
        "via": "s2"
    }

    test_result = {
        "execution_status": "SUCCESS",
        "actual_path": ["s1", "s3", "s4"]
    }

    result = verifier.verify_intent(intent, test_result)

    assert result["status"] == "FAIL"


def test_route_via_compiler_failure():
    verifier = Verifier()

    intent = {
        "id": 23,
        "type": "route_via",
        "src": "h1",
        "dst": "h2",
        "via": "s2"
    }

    test_result = {
        "execution_status": "FAILED"
    }

    result = verifier.verify_intent(intent, test_result)

    assert result["status"] == "FAIL"
    assert result["test_type"] == "execution"
