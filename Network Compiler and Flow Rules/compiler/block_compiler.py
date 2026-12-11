
from compiler.intent_adapter import adapt_intent
from compiler.host_resolver import HostResolver
from compiler.path_resolver import PathResolver


class BlockCompiler:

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

        if intent["action"] != "block":
            raise ValueError("BlockCompiler only accepts block intents")

        intent_id = intent["intent_id"]

        # Resolve both hosts and calculate their switch path.
        route = self.path_resolver.resolve_path(
            intent["src"],
            intent["dst"]
        )

        source = route["source_host"]
        destination = route["destination_host"]

        if not source["ip"] or not destination["ip"]:
            raise ValueError("Both hosts must have IPv4 addresses")

        source_switch = self.controller.switches.get(source["switch"])
        destination_switch = self.controller.switches.get(
            destination["switch"]
        )

        if source_switch is None or destination_switch is None:
            raise RuntimeError("One or both host switches are disconnected")

        installed_rules = []

        try:
            # Block source -> destination at the source edge switch.
            rule1 = self.controller.flow_manager.install_flow(
                datapath=source_switch,
                intent_id=intent_id,
                priority=200,
                match_fields={
                    "eth_type": 0x0800,
                    "ipv4_src": source["ip"],
                    "ipv4_dst": destination["ip"]
                },
                actions=[{"type": "drop"}]
            )

            installed_rules.append(rule1)

            # Block destination -> source at the destination edge switch.
            rule2 = self.controller.flow_manager.install_flow(
                datapath=destination_switch,
                intent_id=intent_id,
                priority=200,
                match_fields={
                    "eth_type": 0x0800,
                    "ipv4_src": destination["ip"],
                    "ipv4_dst": source["ip"]
                },
                actions=[{"type": "drop"}]
            )

            installed_rules.append(rule2)

        except Exception:
            # Best-effort cleanup if sending either rule raises an error.
            self.controller.flow_manager.remove_intent_flows(intent_id)
            raise

        return {
            "intent_id": intent_id,
            "type": "block",
            "src": intent["src"],
            "dst": intent["dst"],
            "execution_status": "SENT",
            "applied_rules": installed_rules,
            "expected_path": route["path"],
            "error": None
        }
