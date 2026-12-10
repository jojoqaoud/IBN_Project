from mininet.net import Mininet
from mininet.topo import SingleSwitchTopo
from mininet.node import RemoteController, OVSSwitch
from functools import partial

from ping_tester import PingTester
from verifier import Verifier


def main():
    topo = SingleSwitchTopo(k=3)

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

        ping_tester = PingTester()
        verifier = Verifier()

        # Test connectivity to the host that should be isolated
        ping_results = {}

        for source in ["h2", "h3"]:
            result = ping_tester.test_ping(net, source, "h1")

            print(f"\n{source} -> h1:")
            print(result)

            if result["status"] == "ERROR":
                print("Ping test encountered an error.")
                return

            ping_results[source] = result["ping_success"]

        # Verify isolation
        verification = verifier.verify_isolation(ping_results)

        print("\n===== ISOLATION VERIFICATION =====")
        print(verification)

    finally:
        net.stop()


if __name__ == "__main__":
    main()
