
from compiler.intent_adapter import adapt_intent
from compiler.host_resolver import HostResolver


class IsolateCompiler:

    PRIORITY = 300

    def __init__(self, controller, aliases=None):
        self.controller = controller

        self.host_resolver = HostResolver(
            controller,
            aliases=aliases or {}
        )

    def execute(self, raw_intent):

        intent = adapt_intent(raw_intent)

        if intent["action"] != "isolate_host":
            raise ValueError(
                "IsolateCompiler only accepts isolate intents"
            )

        intent_id = intent["intent_id"]

        # Resolve the host that must be isolated.
        isolated_host = self.host_resolver.resolve(
            intent["host"]
        )

        if not isolated_host["ip"]:
            raise ValueError(
                "The isolated host must have an IPv4 address"
            )

        # Determine which hosts are included in the isolation scope.
        scope = intent.get("isolation_scope")

        if scope is None:
            scope = [
                name
                for name, alias in self.host_resolver.aliases.items()
                if isinstance(alias, dict)
                and alias.get("mac", "").lower()
                != isolated_host["mac"].lower()
            ]

        # Resolve all hosts in the scope.
        affected_hosts = []

        for identifier in scope:
            peer = self.host_resolver.resolve(identifier)

            if peer["mac"].lower() == isolated_host["mac"].lower():
                continue

            if not peer["ip"]:
                raise ValueError(
                    f"Host {identifier} has no IPv4 address"
                )

            if peer["ip"] == isolated_host["ip"]:
                raise ValueError(
                    "Cannot isolate hosts with the same IP address"
                )

            if all(
                existing["mac"].lower() != peer["mac"].lower()
                for existing in affected_hosts
            ):
                affected_hosts.append(peer)

        if not affected_hosts:
            raise ValueError(
                "No valid hosts found in the isolation scope"
            )

        installed_rules = []

        try:
            for peer in affected_hosts:

                isolated_switch = self.controller.switches.get(
                    isolated_host["switch"]
                )

                peer_switch = self.controller.switches.get(
                    peer["switch"]
                )

                if isolated_switch is None or peer_switch is None:
                    raise RuntimeError(
                        "One or more host switches are disconnected"
                    )

                # Block isolated host -> peer.
                rule1 = self.controller.flow_manager.install_flow(
                    datapath=isolated_switch,
                    intent_id=intent_id,
                    priority=self.PRIORITY,
                    match_fields={
                        "eth_type": 0x0800,
                        "ipv4_src": isolated_host["ip"],
                        "ipv4_dst": peer["ip"]
                    },
                    actions=[{"type": "drop"}]
                )

                installed_rules.append(rule1)

                # Block peer -> isolated host.
                rule2 = self.controller.flow_manager.install_flow(
                    datapath=peer_switch,
                    intent_id=intent_id,
                    priority=self.PRIORITY,
                    match_fields={
                        "eth_type": 0x0800,
                        "ipv4_src": peer["ip"],
                        "ipv4_dst": isolated_host["ip"]
                    },
                    actions=[{"type": "drop"}]
                )

                installed_rules.append(rule2)

        except Exception:
            self.controller.flow_manager.remove_intent_flows(
                intent_id
            )
            self.controller.flow_manager.clear_intent_tracking(
                intent_id
            )
            raise

        return {
            "intent_id": intent_id,
            "type": "isolate",
            "host": intent["host"],
            "isolation_scope": [
                peer["mac"] for peer in affected_hosts
            ],
            "execution_status": "SENT",
            "applied_rules": installed_rules,
            "error": None
        }
