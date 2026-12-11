"""Common Core C4 verification: compare Ryu port utilization vs iperf3 on a 100 Mbps TCLink (< 10% error)."""
import json
import subprocess
import sys
import time
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "Verifier and Testing Module"))

from mininet.link import TCLink
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import Topo
from stats_collector import StatsCollector


class TwoSwitch100MTopo(Topo):
    def build(self):
        s1 = self.addSwitch("s1")
        s2 = self.addSwitch("s2")
        h1 = self.addHost("h1", ip="10.0.0.1/24", mac="00:00:00:00:00:01")
        h2 = self.addHost("h2", ip="10.0.0.2/24", mac="00:00:00:00:00:02")
        self.addLink(h1, s1, cls=TCLink, bw=100, delay="2ms")
        self.addLink(s1, s2, cls=TCLink, bw=100, delay="2ms")
        self.addLink(s2, h2, cls=TCLink, bw=100, delay="2ms")


def main():
    net = Mininet(
        topo=TwoSwitch100MTopo(),
        controller=None,
        link=TCLink,
        switch=partial(OVSSwitch, protocols="OpenFlow13"),
    )
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    try:
        net.start()
        time.sleep(3)
        net.pingAll()
        h1, h2 = net.get("h1", "h2")
        srv = h2.popen("iperf3 -s")
        time.sleep(1.0)

        proc = h1.popen("iperf3 -c 10.0.0.2 -t 5 -J", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(1.0)
        sc = StatsCollector(base_url="http://127.0.0.1:8080")
        util = sc.measure_link_utilization(dpid=1, port_no=2, interval=2.0, capacity_mbps=100.0, direction="tx")
        out, err = proc.communicate(timeout=15)
        srv.terminate()

        out_text = out.decode(errors="replace").strip()
        if not out_text:
            raise RuntimeError(f"iperf3 produced no output (stderr: {err.decode(errors='replace')})")

        data = json.loads(out_text)
        iperf_bps = data["end"]["sum_sent"]["bits_per_second"]
        iperf_mbps = round(iperf_bps / 1_000_000.0, 3)
        error_pct = round(abs(util["throughput_mbps"] - iperf_mbps) / max(iperf_mbps, 1e-6) * 100.0, 2)

        report = {
            "link_capacity_mbps": 100.0,
            "iperf3_mbps": iperf_mbps,
            "ryu_stats_mbps": util["throughput_mbps"],
            "utilization_pct": util["utilization_pct"],
            "error_pct": error_pct,
            "passed_under_10pct": error_pct < 10.0,
        }
        print(json.dumps(report, indent=2))
        with open("experiment_c4_utilization.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    finally:
        net.stop()


if __name__ == "__main__":
    main()
