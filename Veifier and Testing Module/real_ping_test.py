from mininet.net import Mininet
from mininet.topo import SingleSwitchTopo
from mininet.node import RemoteController, OVSSwitch
from functools import partial
from ping_tester import PingTester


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
        'c0',
        controller=RemoteController,
        ip='127.0.0.1',
        port=6653
    )

    try:
        net.start()

        tester = PingTester()

        result = tester.test_ping(
            net,
            "h1",
            "h2"
        )

        print("\n===== REAL PING TEST =====")
        print(result)

    finally:
        net.stop()


if __name__ == "__main__":
    main()
