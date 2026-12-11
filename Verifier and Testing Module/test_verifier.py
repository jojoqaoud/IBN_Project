import pytest
from verifier import Verifier


@pytest.fixture
def verifier():
    return Verifier()


# 1. BLOCK success
def test_block_success(verifier):
    result = verifier.verify_ping("block", False)
    assert result["status"] == "PASS"


# 2. BLOCK failure
def test_block_failure(verifier):
    result = verifier.verify_ping("block", True)
    assert result["status"] == "FAIL"


# 3. ALLOW success
def test_allow_success(verifier):
    result = verifier.verify_ping("allow", True)
    assert result["status"] == "PASS"


# 4. ALLOW failure
def test_allow_failure(verifier):
    result = verifier.verify_ping("allow", False)
    assert result["status"] == "FAIL"


# 5. ISOLATE success
def test_isolation_success(verifier):
    results = {
        "h1": False,
        "h2": False,
        "h3": False
    }
    result = verifier.verify_isolation(results)
    assert result["status"] == "PASS"


# 6. ISOLATE failure
def test_isolation_failure(verifier):
    results = {
        "h1": False,
        "h2": True,
        "h3": False
    }
    result = verifier.verify_isolation(results)
    assert result["status"] == "FAIL"


# 7. ROUTE VIA success
def test_route_success(verifier):
    result = verifier.verify_route("s2", ["s1", "s2", "s3"])
    assert result["status"] == "PASS"


# 8. ROUTE VIA failure
def test_route_failure(verifier):
    result = verifier.verify_route("s4", ["s1", "s2", "s3"])
    assert result["status"] == "FAIL"


# 9. BANDWIDTH success
def test_bandwidth_success(verifier):
    result = verifier.verify_bandwidth(10, 9)
    assert result["status"] == "PASS"


# 10. BANDWIDTH failure
def test_bandwidth_failure(verifier):
    result = verifier.verify_bandwidth(10, 15)
    assert result["status"] == "FAIL"


# 11. Missing ping result
def test_missing_ping_result(verifier):
    intent = {
        "id": 1,
        "type": "block",
        "src": "h1",
        "dst": "h2"
    }
    result = verifier.verify_intent(intent, {})
    assert result["status"] == "ERROR"


# 12. Unsupported intent
def test_unsupported_intent(verifier):
    intent = {
        "id": 2,
        "type": "unknown"
    }
    result = verifier.verify_intent(intent, {})
    assert result["status"] == "ERROR"


# 13. Invalid intent
def test_invalid_intent(verifier):
    result = verifier.verify_intent(None, {})
    assert result["status"] == "ERROR"


# 14. Compiler execution success
def test_execution_success(verifier):
    intent = {
        "id": 14,
        "type": "block",
        "src": "h1",
        "dst": "h2"
    }
    test_result = {
        "execution_status": "SUCCESS",
        "ping_success": False
    }
    result = verifier.verify_intent(intent, test_result)
    assert result["status"] == "PASS"


# 15. Compiler execution failure
def test_execution_failure(verifier):
    intent = {
        "id": 15,
        "type": "block",
        "src": "h1",
        "dst": "h2"
    }
    test_result = {
        "execution_status": "FAILED"
    }
    result = verifier.verify_intent(intent, test_result)
    assert result["status"] == "FAIL"
    assert result["test_type"] == "execution"


# 16. Compiler execution error
def test_execution_error(verifier):
    intent = {
        "id": 16,
        "type": "block",
        "src": "h1",
        "dst": "h2"
    }
    test_result = {
        "execution_status": "ERROR"
    }
    result = verifier.verify_intent(intent, test_result)
    assert result["status"] == "ERROR"


# 17. Empty isolation results
def test_isolation_empty_results(verifier):
    result = verifier.verify_isolation({})
    assert result["status"] == "ERROR"


# 18. Invalid isolation results
def test_isolation_invalid_results(verifier):
    results = {
        "h1": False,
        "h2": "True"
    }
    result = verifier.verify_isolation(results)
    assert result["status"] == "ERROR"


# 19. Empty route path
def test_route_empty_path(verifier):
    result = verifier.verify_route("s2", [])
    assert result["status"] == "ERROR"


# 20. Invalid route path
def test_route_invalid_path(verifier):
    result = verifier.verify_route("s2", "s1 -> s2 -> s3")
    assert result["status"] == "ERROR"


# 21. Zero bandwidth (dead link) must fail
def test_bandwidth_zero_fails(verifier):
    result = verifier.verify_bandwidth(10, 0)
    assert result["status"] == "FAIL"
    assert "0 mbps" in result["failure_reason"].lower()


# 22. Minimum bandwidth threshold enforcement
def test_bandwidth_below_min_threshold_fails(verifier):
    intent = {
        "id": 22,
        "type": "limit_bandwidth",
        "src": "h1",
        "dst": "h2",
        "mbps": 10,
        "min_mbps": 2,
    }
    result = verifier.verify_intent(intent, {"measured_mbps": 0.5})
    assert result["status"] == "FAIL"


# 23. Isolation with shared "hosts" field (pass, missing host, ignores target)
def test_isolation_with_shared_hosts_scope(verifier):
    intent = {
        "id": 23,
        "type": "isolate",
        "target": "h1",
        "hosts": ["h1", "h2", "h3"],
    }
    ok = verifier.verify_intent(intent, {"ping_results": {"h2": False, "h3": False, "h4": True}})
    assert ok["status"] == "PASS"

    missing = verifier.verify_intent(intent, {"ping_results": {"h2": False}})
    assert missing["status"] == "ERROR"
    assert "h3" in missing["failure_reason"]


# 24. Pending SENT execution_status is treated as ERROR if not finalized
def test_pending_sent_execution_status_returns_error(verifier):
    intent = {"id": 24, "type": "block", "src": "h1", "dst": "h2"}
    result = verifier.verify_intent(intent, {"execution_status": "SENT"})
    assert result["status"] == "ERROR"
    assert "SENT" in result["failure_reason"]
