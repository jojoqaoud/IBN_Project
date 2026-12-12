import pytest
from iperf_tester import IperfTester


@pytest.fixture
def tester():
    return IperfTester()


def test_iperf_initialization(tester):
    assert tester.duration == 5


def test_parse_kilobits(tester):
    output = "[  3]  0.0-5.0 sec  500 Kbits/sec"
    result = tester._parse_bandwidth(output)
    assert result == 0.5


def test_parse_megabits(tester):
    output = "[  3]  0.0-5.0 sec  10 Mbits/sec"
    result = tester._parse_bandwidth(output)
    assert result == 10.0


def test_parse_gigabits(tester):
    output = "[  3]  0.0-5.0 sec  1 Gbits/sec"
    result = tester._parse_bandwidth(output)
    assert result == 1000.0


def test_invalid_output(tester):
    output = "Invalid iperf output"
    result = tester._parse_bandwidth(output)
    assert result is None
