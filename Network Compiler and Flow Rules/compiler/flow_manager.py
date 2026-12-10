
import json
import os
import secrets
from collections import defaultdict


class FlowManager:

    COOKIE_PREFIX = 0xA100000000000000

    def __init__(self, controller):
        self.controller = controller

        self.rules_by_intent = defaultdict(list)
        self.cookies_by_intent = defaultdict(list)
        self.meters_by_intent = defaultdict(list)
        self.meter_ids_by_switch = defaultdict(set)

        self.pending_barriers = {}

        project_root = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))
        )
        self.state_dir = os.path.join(project_root, "state")
        self.state_file = os.path.join(
            self.state_dir, "flow_tracking.json"
        )

        os.makedirs(self.state_dir, exist_ok=True)
        self._load_tracking()

    def _key(self, intent_id):
        return str(intent_id)

    def _load_tracking(self):
        if not os.path.exists(self.state_file):
            return

        try:
            with open(self.state_file, "r") as file:
                data = json.load(file)

            for intent_id, entry in data.items():
                key = self._key(intent_id)

                rules = entry.get("rules", [])
                meters = entry.get("meters", [])

                self.rules_by_intent[key] = rules
                self.meters_by_intent[key] = meters

                self.cookies_by_intent[key] = [
                    rule["cookie"] for rule in rules
                ]

                for meter in meters:
                    self.meter_ids_by_switch[
                        int(meter["switch_id"])
                    ].add(int(meter["meter_id"]))

            self.controller.logger.info(
                "Loaded persistent flow tracking for %s intents",
                len(data)
            )

        except Exception:
            self.controller.logger.exception(
                "Could not load persistent flow tracking"
            )
            raise

    def _save_tracking(self):
        data = {}

        intent_ids = (
            set(self.rules_by_intent.keys())
            | set(self.meters_by_intent.keys())
        )

        for intent_id in intent_ids:
            rules = self.rules_by_intent.get(intent_id, [])
            meters = self.meters_by_intent.get(intent_id, [])

            if rules or meters:
                data[str(intent_id)] = {
                    "rules": rules,
                    "meters": meters
                }

        temp_file = self.state_file + ".tmp"

        with open(temp_file, "w") as file:
            json.dump(data, file, indent=4)

        os.replace(temp_file, self.state_file)

    def _generate_cookie(self):
        return self.COOKIE_PREFIX | secrets.randbits(48)

    def _generate_meter_id(self, switch_id):
        used_ids = self.meter_ids_by_switch[switch_id]

        while True:
            meter_id = secrets.randbelow(200000) + 1

            if meter_id not in used_ids:
                used_ids.add(meter_id)
                return meter_id

    def install_meter(self, datapath, intent_id, rate_kbps):
        if (
            isinstance(rate_kbps, bool)
            or not isinstance(rate_kbps, int)
            or rate_kbps <= 0
        ):
            raise ValueError("Meter rate must be a positive integer")

        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto

        meter_id = self._generate_meter_id(datapath.id)
        burst_kbps = max(1, int(rate_kbps * 0.1))

        band = parser.OFPMeterBandDrop(
            rate=rate_kbps,
            burst_size=burst_kbps
        )

        flags = ofproto.OFPMF_KBPS | ofproto.OFPMF_BURST

        meter_mod = parser.OFPMeterMod(
            datapath=datapath,
            command=ofproto.OFPMC_ADD,
            flags=flags,
            meter_id=meter_id,
            bands=[band]
        )

        try:
            datapath.send_msg(meter_mod)
        except Exception:
            self.meter_ids_by_switch[datapath.id].discard(meter_id)
            raise

        record = {
            "switch_id": datapath.id,
            "meter_id": meter_id,
            "rate_kbps": rate_kbps,
            "burst_kbps": burst_kbps,
            "status": "SENT"
        }

        key = self._key(intent_id)
        self.meters_by_intent[key].append(record)
        self._save_tracking()

        return record

    def install_flow(
        self,
        datapath,
        intent_id,
        priority,
        match_fields,
        actions,
        meter_id=None
    ):
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto

        cookie = self._generate_cookie()
        match = parser.OFPMatch(**match_fields)

        parsed_actions = []

        for action in actions:
            if action["type"] == "output":
                parsed_actions.append(
                    parser.OFPActionOutput(action["port"])
                )
            elif action["type"] == "drop":
                continue
            else:
                raise ValueError(
                    f"Unsupported action: {action['type']}"
                )

        instructions = []

        if meter_id is not None:
            instructions.append(
                parser.OFPInstructionMeter(meter_id)
            )

        if parsed_actions:
            instructions.append(
                parser.OFPInstructionActions(
                    ofproto.OFPIT_APPLY_ACTIONS,
                    parsed_actions
                )
            )

        flow_mod = parser.OFPFlowMod(
            datapath=datapath,
            cookie=cookie,
            command=ofproto.OFPFC_ADD,
            priority=priority,
            match=match,
            instructions=instructions,
            idle_timeout=0,
            hard_timeout=0
        )

        datapath.send_msg(flow_mod)

        rule_record = {
            "switch_id": datapath.id,
            "cookie": cookie,
            "priority": priority,
            "match": match_fields,
            "actions": actions,
            "meter_id": meter_id,
            "status": "SENT"
        }

        key = self._key(intent_id)
        self.rules_by_intent[key].append(rule_record)
        self.cookies_by_intent[key].append(cookie)
        self._save_tracking()

        return rule_record

    def remove_intent_flows(self, intent_id):
        key = self._key(intent_id)

        records = list(self.rules_by_intent.get(key, []))
        meter_records = list(self.meters_by_intent.get(key, []))

        if not records and not meter_records:
            return []

        removed = []

        # Delete flows before their meters.
        for record in records:
            datapath = self.controller.switches.get(
                int(record["switch_id"])
            )

            if datapath is None:
                raise RuntimeError(
                    f"Switch {record['switch_id']} is disconnected"
                )

            parser = datapath.ofproto_parser
            ofproto = datapath.ofproto

            flow_mod = parser.OFPFlowMod(
                datapath=datapath,
                cookie=int(record["cookie"]),
                cookie_mask=0xFFFFFFFFFFFFFFFF,
                command=ofproto.OFPFC_DELETE,
                out_port=ofproto.OFPP_ANY,
                out_group=ofproto.OFPG_ANY,
                match=parser.OFPMatch()
            )

            datapath.send_msg(flow_mod)

            removed.append({
                "switch_id": int(record["switch_id"]),
                "cookie": int(record["cookie"])
            })

        # Delete meters after sending flow deletions.
        for record in meter_records:
            datapath = self.controller.switches.get(
                int(record["switch_id"])
            )

            if datapath is None:
                raise RuntimeError(
                    f"Switch {record['switch_id']} is disconnected"
                )

            parser = datapath.ofproto_parser
            ofproto = datapath.ofproto

            meter_mod = parser.OFPMeterMod(
                datapath=datapath,
                command=ofproto.OFPMC_DELETE,
                flags=0,
                meter_id=int(record["meter_id"]),
                bands=[]
            )

            datapath.send_msg(meter_mod)

            self.meter_ids_by_switch[
                int(record["switch_id"])
            ].discard(int(record["meter_id"]))

        return removed

    def get_intent_rules(self, intent_id):
        return list(
            self.rules_by_intent.get(self._key(intent_id), [])
        )

    def get_intent_meters(self, intent_id):
        return list(
            self.meters_by_intent.get(self._key(intent_id), [])
        )

    def clear_intent_tracking(self, intent_id):
        key = self._key(intent_id)

        self.rules_by_intent.pop(key, None)
        self.cookies_by_intent.pop(key, None)
        self.meters_by_intent.pop(key, None)

        self._save_tracking()
