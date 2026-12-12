"""
Live Mininet + Ryu End-to-End Verification & Rollback Experiment Script.

Uses a 4-switch Diamond topology (`s1` <-> `s2` <-> `s4` and `s1` <-> `s3` <-> `s4`)
so that traffic between `h1` (on `s1`) and `h2`/`h3` (on `s4`) has two alternative
paths (`via s2` vs `via s3`), making `route_via` verification meaningful.

Run on Linux with Ryu STP + REST stats running in a separate terminal:
    ryu-manager ryu.app.simple_switch_stp_13 ryu.app.ofctl_rest

Then run:
    sudo env PYTHONPATH="$PWD" /usr/bin/python3 real_end_to_end_experiment.py
"""

from functools import partial
import time

from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import Topo

from experiment_runner import ExperimentRunner
from ping_tester import PingTester
from stats_collector import StatsCollector


class DiamondTopo(Topo):
    """4-switch diamond topology with two disjoint paths (via s2 or via s3)."""

    def build(self):
        s1 = self.addSwitch("s1")
        s2 = self.addSwitch("s2")
        s3 = self.addSwitch("s3")
        s4 = self.addSwitch("s4")

        h1 = self.addHost("h1")
        h2 = self.addHost("h2")
        h3 = self.addHost("h3")

        self.addLink(h1, s1)
        self.addLink(h2, s4)
        self.addLink(h3, s4)

        # Upper path via s2
        self.addLink(s1, s2)
        self.addLink(s2, s4)

        # Lower path via s3
        self.addLink(s1, s3)
        self.addLink(s3, s4)


def wait_for_stp_convergence(net, timeout=45):
    """Wait until STP converges on the diamond topology and pingAll succeeds."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        loss = net.pingAll()
        if loss == 0.0:
            return True
        time.sleep(3)
    return False


def main():
    topo = DiamondTopo()
    switch = partial(OVSSwitch, protocols="OpenFlow13")

    net = Mininet(
        topo=topo,
        controller=None,
        switch=switch,
        autoSetMacs=True,
    )
    net.addController(
        "c0",
        controller=RemoteController,
        ip="127.0.0.1",
        port=6653,
    )

    stats = StatsCollector(base_url="http://127.0.0.1:8080")
    runner = ExperimentRunner()

    try:
        net.start()
        print("\n===== WAITING FOR STP CONVERGENCE ON DIAMOND TOPOLOGY =====")
        if not wait_for_stp_convergence(net):
            print("Warning: STP did not reach 0% loss before timeout; continuing diagnostics.")

        scenarios = [
            {
                "name": "live_allow_h1_h2",
                "kind": "positive",
                "intent": {"id": 101, "type": "allow", "src": "h1", "dst": "h2"},
                "expected_verification_status": "PASS",
            },
            {
                "name": "live_route_via_s2_on_diamond",
                "kind": "path_check",
                "intent": {
                    "id": 102,
                    "type": "route_via",
                    "src": "h1",
                    "dst": "h2",
                    "via": "s2",
                },
                "expected_verification_status": "PASS",
            },
            {
                "name": "live_route_via_s3_on_diamond",
                "kind": "path_check",
                "intent": {
                    "id": 103,
                    "type": "route_via",
                    "src": "h1",
                    "dst": "h2",
                    "via": "s3",
                },
                "expected_verification_status": "FAIL",
            },
            {
                "name": "live_isolate_h1_without_rules_triggers_rollback",
                "kind": "failure_detection",
                "intent": {"id": 104, "type": "isolate", "target": "h1"},
                "expected_verification_status": "FAIL",
                "post_rollback_verifier": lambda: PingTester(count=2, timeout=1).test_ping(
                    net, "h2", "h1"
                ).get("ping_success", False),
            },
            {
                "name": "live_bandwidth_check_h1_h2",
                "kind": "positive",
                "intent": {
                    "id": 105,
                    "type": "limit_bandwidth",
                    "src": "h1",
                    "dst": "h2",
                    "mbps": 100000,
                },
                "expected_verification_status": "PASS",
            },
        ]

        report = runner.run_live_scenarios(
            net=net,
            scenarios=scenarios,
            stats_collector=stats,
        )

        print("\n===== LIVE NETWORK STATISTICS =====")
        print(stats.summarize_network_stats())
        print("\n" + runner.format_summary(report))
        runner.export_json(report, "live_experiment_results.json")
        runner.export_csv(report, "live_experiment_results.csv")
    finally:
        net.stop()


if __name__ == "__main__":
    main()
