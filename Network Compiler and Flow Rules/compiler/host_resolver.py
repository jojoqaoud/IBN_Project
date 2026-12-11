
class HostResolver:

    def __init__(self, controller, aliases=None):
        self.controller = controller
        self.aliases = aliases or {}

    def get_all_hosts(self):
        return self.controller.hosts

    def resolve(self, identifier):

        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError("Host identifier must be non-empty")

        identifier = identifier.strip().lower()

        # Check whether this is a named alias such as h1 or h2.
        alias = self.aliases.get(identifier)

        expected_mac = None
        expected_ip = None

        if isinstance(alias, dict):
            expected_mac = alias.get("mac")
            expected_ip = alias.get("ip")

        elif isinstance(alias, str):
            identifier = alias.lower()

        # Search the controller's discovered hosts.
        for mac, host in self.controller.hosts.items():

            host_mac = str(host.get("mac", mac)).lower()

            host_ip = host.get("ipv4", [])

            if isinstance(host_ip, str):
                host_ip = [host_ip]
            else:
                host_ip = list(host_ip or [])

            # Match the configured alias MAC, direct MAC, or IP.
            matches = (
                (expected_mac and host_mac == expected_mac.lower())
                or (expected_ip and expected_ip.lower() in
                    [str(ip).lower() for ip in host_ip])
                or identifier == host_mac
                or identifier in [str(ip).lower() for ip in host_ip]
            )

            if matches:
                resolved_ip = expected_ip or (
                    host_ip[0] if host_ip else None
                )

                return {
                    "name": identifier,
                    "ip": resolved_ip,
                    "mac": host_mac,
                    "switch": host.get("switch"),
                    "port": host.get("port")
                }

        raise ValueError(
            f"Host '{identifier}' was not found in the discovered topology"
        )
