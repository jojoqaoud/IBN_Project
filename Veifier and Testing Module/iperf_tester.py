import re


class IperfTester:
    def __init__(self, duration=5):
        self.duration = duration

    def test_bandwidth(self, net, source, destination):
        server = None

        try:
            src_host = net.get(source)
            dst_host = net.get(destination)

            # Start iperf server on destination
            server = dst_host.popen(
                ["iperf", "-s"],
                stdout=-1,
                stderr=-1
            )

            # Run iperf client on source
            output = src_host.cmd(
                f"iperf -c {dst_host.IP()} -t {self.duration}"
            )

            measured_mbps = self._parse_bandwidth(output)

            if measured_mbps is None:
                return {
                    "status": "ERROR",
                    "test_type": "bandwidth",
                    "source": source,
                    "destination": destination,
                    "message": "Could not parse iperf output",
                    "output": output
                }

            return {
                "status": "SUCCESS",
                "test_type": "bandwidth",
                "source": source,
                "destination": destination,
                "measured_mbps": measured_mbps,
                "output": output
            }

        except Exception as error:
            return {
                "status": "ERROR",
                "test_type": "bandwidth",
                "source": source,
                "destination": destination,
                "message": str(error)
            }

        finally:
            if server is not None:
                server.terminate()
                server.wait()

    @staticmethod
    def _parse_bandwidth(output):
        matches = re.findall(
            r"([\d.]+)\s+([KMG])bits/sec",
            output
        )

        if not matches:
            return None

        value, unit = matches[-1]
        value = float(value)

        if unit == "K":
            return value / 1000
        elif unit == "M":
            return value
        elif unit == "G":
            return value * 1000

        return None
