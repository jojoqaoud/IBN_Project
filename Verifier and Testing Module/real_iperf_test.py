from mininet.net import Mininet
from mininet.topo import SingleSwitchTopo
from mininet.node import RemoteController, OVSSwitch
from functools import partial
from iperf_tester import IperfTester


def main():
    topo = SingleSwitchTopo(k=2)
    switch = partial(OVSSwitch, protocols='OpenFlow13')

    net = Mininet(
        topo=topo,
        controller=None,
        switch=switch,
        autoSetMacs=True
    )

    net.addController(
        "c0",
        controller=RemoteController,
        ip="127.0.0.1",
        port=6653
    )

    try:
        net.start()

        print("\n===== NETWORK PING CHECK =====")
        net.pingAll()

        tester = IperfTester(duration=5)

        result = tester.test_bandwidth(
            net,
            "h1",
            "h2"
        )

        print("\n===== REAL BANDWIDTH TEST =====")
        print(result)

    finally:
        net.stop()


if __name__ == "__main__":
    main()
