class PingTester:
    def __init__(self, count=4, timeout=2):
        self.count = count
        self.timeout = timeout

    def test_ping(self, net, source, destination):
        try:
            # Get source and destination hosts
            src_host = net.get(source)
            dst_host = net.get(destination)

            # Get destination IP
            destination_ip = dst_host.IP()

            if not destination_ip:
                return {
                    "status": "ERROR",
                    "test_type": "ping",
                    "source": source,
                    "destination": destination,
                    "message": "Could not get destination IP"
                }

            # Execute ping command
            command = (
                f"ping -c {self.count} "
                f"-W {self.timeout} {destination_ip}; "
                f"echo EXIT_CODE:$?"
            )

            output = src_host.cmd(command)

            # Extract exit code
            exit_code = None

            for line in output.splitlines():
                if line.startswith("EXIT_CODE:"):
                    try:
                        exit_code = int(line.split(":")[1].strip())
                    except ValueError:
                        pass
                    break

            # Check if exit code exists
            if exit_code is None:
                return {
                    "status": "ERROR",
                    "test_type": "ping",
                    "source": source,
                    "destination": destination,
                    "message": "Could not determine ping result",
                    "output": output
                }

            # Determine ping result
            ping_success = (exit_code == 0)

            return {
                "status": "SUCCESS" if ping_success else "FAIL",
                "test_type": "ping",
                "source": source,
                "destination": destination,
                "ping_success": ping_success,
                "output": output
            }

        except Exception as error:
            return {
                "status": "ERROR",
                "test_type": "ping",
                "source": source,
                "destination": destination,
                "message": str(error)
            }
