import pytest
from ping_tester import PingTester


@pytest.fixture
def tester():
    return PingTester()


def test_ping_tester_initialization(tester):
    assert tester.count == 4
    assert tester.timeout == 2


def test_ping_success(tester):
    class FakeHost:
        def IP(self):
            return "10.0.0.2"

        def cmd(self, command):
            return "4 packets transmitted\nEXIT_CODE:0"

    class FakeNetwork:
        def get(self, name):
            return FakeHost()

    result = tester.test_ping(FakeNetwork(), "h1", "h2")

    assert result["status"] == "SUCCESS"
    assert result["ping_success"] is True


def test_ping_failure(tester):
    class FakeHost:
        def IP(self):
            return "10.0.0.2"

        def cmd(self, command):
            return "4 packets transmitted\nEXIT_CODE:1"

    class FakeNetwork:
        def get(self, name):
            return FakeHost()

    result = tester.test_ping(FakeNetwork(), "h1", "h2")

    assert result["status"] == "FAIL"
    assert result["ping_success"] is False


def test_ping_error(tester):
    class FakeNetwork:
        def get(self, name):
            raise Exception("Host not found")

    result = tester.test_ping(FakeNetwork(), "h1", "h2")

    assert result["status"] == "ERROR"
    assert "Host not found" in result["message"]
