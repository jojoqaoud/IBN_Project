
from compiler.intent_adapter import adapt_intent
from compiler.host_resolver import HostResolver
from compiler.path_resolver import PathResolver


class AllowCompiler:

    PRIORITY = 250

    def __init__(self, controller, aliases=None):
        self.controller = controller

        self.host_resolver = HostResolver(
            controller,
            aliases=aliases or {}
        )

        self.path_resolver = PathResolver(
            controller.network_graph,
            self.host_resolver
        )

    def execute(self, raw_intent):

        intent = adapt_intent(raw_intent)

        if intent["action"] != "allow":
            raise ValueError(
                "AllowCompiler only accepts allow intents"
            )

        intent_id = intent["intent_id"]

        # Resolve the forward and reverse paths.
        forward_route = self.path_resolver.resolve_path(
            intent["src"],
            intent["dst"]
        )

        reverse_route = self.path_resolver.resolve_path(
            intent["dst"],
            intent["src"]
        )

        source = forward_route["source_host"]
        destination = forward_route["destination_host"]

        if not source["ip"] or not destination["ip"]:
            raise ValueError(
                "Both hosts must have IPv4 addresses"
            )

        installed_rules = []

        try:
            # Install forward-direction rules.
            for hop in forward_route["hops"]:

                switch_id = hop["switch_id"]
                output_port = hop["output_port"]

                datapath = self.controller.switches.get(switch_id)

                if datapath is None:
                    raise RuntimeError(
                        f"Switch {switch_id} is disconnected"
                    )

                rule = self.controller.flow_manager.install_flow(
                    datapath=datapath,
                    intent_id=intent_id,
                    priority=self.PRIORITY,
                    match_fields={
                        "eth_type": 0x0800,
                        "ipv4_src": source["ip"],
                        "ipv4_dst": destination["ip"]
                    },
                    actions=[
                        {
                            "type": "output",
                            "port": output_port
                        }
                    ]
                )

                installed_rules.append(rule)

            # Install reverse-direction rules.
            for hop in reverse_route["hops"]:

                switch_id = hop["switch_id"]
                output_port = hop["output_port"]

                datapath = self.controller.switches.get(switch_id)

                if datapath is None:
                    raise RuntimeError(
                        f"Switch {switch_id} is disconnected"
                    )

                rule = self.controller.flow_manager.install_flow(
                    datapath=datapath,
                    intent_id=intent_id,
                    priority=self.PRIORITY,
                    match_fields={
                        "eth_type": 0x0800,
                        "ipv4_src": destination["ip"],
                        "ipv4_dst": source["ip"]
                    },
                    actions=[
                        {
                            "type": "output",
                            "port": output_port
                        }
                    ]
                )

                installed_rules.append(rule)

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
            "type": "allow",
            "src": intent["src"],
            "dst": intent["dst"],
            "execution_status": "SENT",
            "applied_rules": installed_rules,
            "expected_path": forward_route["path"],
            "reverse_path": reverse_route["path"],
            "error": None
        }


