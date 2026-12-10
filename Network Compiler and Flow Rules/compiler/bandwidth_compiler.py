from compiler.intent_adapter import adapt_intent
from compiler.host_resolver import HostResolver
from compiler.path_resolver import PathResolver


class BandwidthCompiler:

    PRIORITY = 260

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

        if intent["action"] != "bandwidth_limit":
            raise ValueError(
                "BandwidthCompiler only accepts bandwidth intents"
            )

        intent_id = intent["intent_id"]
        bandwidth_mbps = intent["bandwidth_mbps"]

        # OpenFlow meter rates are expressed in kilobits per second.
        rate_kbps = max(1, int(round(bandwidth_mbps * 1000)))

        # Resolve both directions.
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
        installed_meters = []

        try:
            # Apply the limit in the forward direction.
            for hop in forward_route["hops"]:

                datapath = self.controller.switches.get(
                    hop["switch_id"]
                )

                if datapath is None:
                    raise RuntimeError(
                        f"Switch {hop['switch_id']} is disconnected"
                    )

                meter = self.controller.flow_manager.install_meter(
                    datapath=datapath,
                    intent_id=intent_id,
                    rate_kbps=rate_kbps
                )

                installed_meters.append(meter)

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
                            "port": hop["output_port"]
                        }
                    ],
                    meter_id=meter["meter_id"]
                )

                installed_rules.append(rule)

            # Apply the same limit in the reverse direction.
            for hop in reverse_route["hops"]:

                datapath = self.controller.switches.get(
                    hop["switch_id"]
                )

                if datapath is None:
                    raise RuntimeError(
                        f"Switch {hop['switch_id']} is disconnected"
                    )

                meter = self.controller.flow_manager.install_meter(
                    datapath=datapath,
                    intent_id=intent_id,
                    rate_kbps=rate_kbps
                )

                installed_meters.append(meter)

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
                            "port": hop["output_port"]
                        }
                    ],
                    meter_id=meter["meter_id"]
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
            "type": "limit_bandwidth",
            "src": intent["src"],
            "dst": intent["dst"],
            "bandwidth_mbps": bandwidth_mbps,
            "rate_kbps": rate_kbps,
            "execution_status": "SENT",
            "applied_rules": installed_rules,
            "installed_meters": installed_meters,
            "expected_path": forward_route["path"],
            "reverse_path": reverse_route["path"],
            "error": None
        }
