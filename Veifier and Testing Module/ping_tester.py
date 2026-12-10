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

    def test_isolation(self, net, target, peer_hosts=None, bidirectional=False):
        """
        Test connectivity from all peer hosts (and optionally reverse) to target.

        Returns a structured dict containing `ping_results` mapping peer -> bool
        ready for `Verifier.verify_isolation`.
        """
        try:
            if peer_hosts is None:
                raw_hosts = getattr(net, "hosts", [])
                peer_hosts = [
                    getattr(h, "name", str(h))
                    for h in raw_hosts
                    if getattr(h, "name", str(h)) != target
                ]

            if not peer_hosts:
                return {
                    "status": "ERROR",
                    "test_type": "isolation",
                    "target": target,
                    "message": "No peer hosts found to test isolation",
                }

            ping_results = {}
            details = {}

            for peer in peer_hosts:
                if peer == target:
                    continue
                forward = self.test_ping(net, peer, target)
                if forward.get("status") == "ERROR":
                    return {
                        "status": "ERROR",
                        "test_type": "isolation",
                        "target": target,
                        "message": forward.get("message", f"Ping error from {peer} to {target}"),
                        "details": details,
                    }

                reachable = bool(forward.get("ping_success"))
                details[peer] = {"forward": forward}

                if bidirectional:
                    reverse = self.test_ping(net, target, peer)
                    if reverse.get("status") == "ERROR":
                        return {
                            "status": "ERROR",
                            "test_type": "isolation",
                            "target": target,
                            "message": reverse.get("message", f"Ping error from {target} to {peer}"),
                            "details": details,
                        }
                    reachable = reachable or bool(reverse.get("ping_success"))
                    details[peer]["reverse"] = reverse

                ping_results[peer] = reachable

            return {
                "status": "SUCCESS",
                "test_type": "isolation",
                "target": target,
                "ping_results": ping_results,
                "details": details,
            }
        except Exception as error:
            return {
                "status": "ERROR",
                "test_type": "isolation",
                "target": target,
                "message": str(error),
            }
