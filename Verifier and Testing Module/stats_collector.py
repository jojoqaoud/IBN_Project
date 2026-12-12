"""
Intent-Based Networking Project
Member 4: Network Statistics & Ryu REST Client Module (Common Core + Verification Support)

Responsibilities:
1. Query Ryu OpenFlow REST API (ofctl_rest) for switch, flow, and port statistics.
2. Summarize network-wide traffic, flow counts, packet/byte counters, and drops/errors.
3. Capture and restore OpenFlow flow snapshots for rollback execution.
4. Infer active forwarding paths from flow counter deltas for route_via verification.
"""

import json
import time
import urllib.error
import urllib.request


class RyuRestError(RuntimeError):
    """Raised when communication with the Ryu REST API fails."""


class StatsCollector:
    """Collects OpenFlow switch/flow/port statistics and manages flow snapshots via Ryu REST."""

    def __init__(self, base_url="http://127.0.0.1:8080", timeout=3.0, request_fn=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._request_fn = request_fn

    def _request(self, method, path, payload=None):
        """Send an HTTP request to Ryu ofctl_rest and return parsed JSON (if any)."""
        if self._request_fn is not None:
            return self._request_fn(method, path, payload)

        url = f"{self.base_url}{path}"
        headers = {}
        data = None

        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8").strip()
                if not raw:
                    return {}
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RyuRestError(f"Ryu HTTP {exc.code} on {method} {path}: {body}") from exc
        except urllib.error.URLError as exc:
            raise RyuRestError(f"Cannot reach Ryu REST API at {url}: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise RyuRestError(f"Invalid JSON from Ryu on {method} {path}: {exc}") from exc

    # ==========================================
    # 1. SWITCH, FLOW & PORT STATISTICS
    # ==========================================

    def get_switches(self):
        """Return a list of connected OpenFlow switch DPIDs."""
        data = self._request("GET", "/stats/switches")
        if not isinstance(data, list):
            raise RyuRestError(f"Unexpected /stats/switches response: {type(data).__name__}")
        return data

    def get_flow_stats(self, dpid):
        """Return flow table entries for a single switch DPID."""
        data = self._request("GET", f"/stats/flow/{dpid}")
        if isinstance(data, dict):
            flows = data.get(str(dpid))
            if flows is None:
                flows = data.get(dpid, [])
            return flows if isinstance(flows, list) else []
        if isinstance(data, list):
            return data
        return []

    def get_all_flow_stats(self):
        """Return a mapping {str(dpid): [flow_entries...]} across all switches."""
        switches = self.get_switches()
        return {str(dpid): self.get_flow_stats(dpid) for dpid in switches}

    def get_port_stats(self, dpid):
        """Return port statistics entries for a single switch DPID."""
        data = self._request("GET", f"/stats/port/{dpid}")
        if isinstance(data, dict):
            ports = data.get(str(dpid))
            if ports is None:
                ports = data.get(dpid, [])
            return ports if isinstance(ports, list) else []
        if isinstance(data, list):
            return data
        return []

    def get_all_port_stats(self):
        """Return a mapping {str(dpid): [port_entries...]} across all switches."""
        switches = self.get_switches()
        return {str(dpid): self.get_port_stats(dpid) for dpid in switches}

    def get_aggregate_flow_stats(self, dpid):
        """Return aggregate flow statistics for a single switch DPID."""
        data = self._request("GET", f"/stats/aggregateflow/{dpid}")
        if isinstance(data, dict):
            agg = data.get(str(dpid))
            if agg is None:
                agg = data.get(dpid, [])
            return agg if isinstance(agg, list) else [agg]
        if isinstance(data, list):
            return data
        return []

    def get_meter_stats(self, dpid):
        """Return OpenFlow meter statistics for a single switch DPID."""
        data = self._request("GET", f"/stats/meter/{dpid}")
        if isinstance(data, dict):
            meters = data.get(str(dpid))
            if meters is None:
                meters = data.get(dpid, [])
            return meters if isinstance(meters, list) else []
        if isinstance(data, list):
            return data
        return []

    def get_meter_config(self, dpid):
        """Return OpenFlow meter configuration entries for a single switch DPID."""
        data = self._request("GET", f"/stats/meterconfig/{dpid}")
        if isinstance(data, dict):
            meters = data.get(str(dpid))
            if meters is None:
                meters = data.get(dpid, [])
            return meters if isinstance(meters, list) else []
        if isinstance(data, list):
            return data
        return []

    def verify_cookies_removed(self, removed_rules):
        """
        Verify via Ryu /stats/flow/<dpid> that none of the deleted cookies remain installed.

        `removed_rules` is a list of dicts containing `switch_id` (or `dpid`) and `cookie`.
        """
        if not removed_rules:
            return {"verified": True, "remaining_cookies": []}

        cookies_by_switch = {}
        for rule in removed_rules:
            if not isinstance(rule, dict):
                continue
            dpid = rule.get("switch_id", rule.get("dpid"))
            cookie = rule.get("cookie")
            if dpid is None or cookie is None:
                continue
            cookies_by_switch.setdefault(str(dpid), set()).add(int(cookie))

        remaining = []
        for dpid_str, target_cookies in cookies_by_switch.items():
            flows = self.get_flow_stats(dpid_str)
            for flow in flows:
                flow_cookie = flow.get("cookie")
                if flow_cookie is not None and int(flow_cookie) in target_cookies:
                    remaining.append({"switch_id": dpid_str, "cookie": int(flow_cookie)})

        return {
            "verified": len(remaining) == 0,
            "remaining_cookies": remaining,
        }

    def summarize_network_stats(self):
        """Aggregate switch, flow, packet, byte, drop, and error counters across the network."""
        switches = self.get_switches()
        total_flows = 0
        total_flow_packets = 0
        total_flow_bytes = 0
        total_rx_packets = 0
        total_tx_packets = 0
        total_dropped = 0
        total_errors = 0
        per_switch = {}

        for dpid in switches:
            flows = self.get_flow_stats(dpid)
            ports = self.get_port_stats(dpid)

            sw_packets = sum(int(f.get("packet_count", 0) or 0) for f in flows)
            sw_bytes = sum(int(f.get("byte_count", 0) or 0) for f in flows)
            sw_rx = sum(int(p.get("rx_packets", 0) or 0) for p in ports)
            sw_tx = sum(int(p.get("tx_packets", 0) or 0) for p in ports)
            sw_drops = sum(
                int(p.get("rx_dropped", 0) or 0) + int(p.get("tx_dropped", 0) or 0)
                for p in ports
            )
            sw_errs = sum(
                int(p.get("rx_errors", 0) or 0) + int(p.get("tx_errors", 0) or 0)
                for p in ports
            )

            total_flows += len(flows)
            total_flow_packets += sw_packets
            total_flow_bytes += sw_bytes
            total_rx_packets += sw_rx
            total_tx_packets += sw_tx
            total_dropped += sw_drops
            total_errors += sw_errs

            per_switch[str(dpid)] = {
                "flow_count": len(flows),
                "flow_packets": sw_packets,
                "flow_bytes": sw_bytes,
                "rx_packets": sw_rx,
                "tx_packets": sw_tx,
                "dropped_packets": sw_drops,
                "error_packets": sw_errs,
            }

        return {
            "switch_count": len(switches),
            "switches": switches,
            "total_flows": total_flows,
            "total_flow_packets": total_flow_packets,
            "total_flow_bytes": total_flow_bytes,
            "total_rx_packets": total_rx_packets,
            "total_tx_packets": total_tx_packets,
            "total_dropped_packets": total_dropped,
            "total_error_packets": total_errors,
            "per_switch": per_switch,
        }

    # ==========================================
    # 2. PATH INFERENCE FROM FLOW DELTAS
    # ==========================================

    def infer_active_path(
        self,
        before_flows,
        after_flows,
        src_ip=None,
        dst_ip=None,
        switch_prefix="s",
    ):
        """
        Determine switches that forwarded matching traffic between two flow snapshots.

        Compares packet_count deltas from before_flows to after_flows. When src_ip or
        dst_ip is provided, flows whose match explicitly specifies a different IP are
        excluded so unrelated traffic does not pollute the inferred path.
        """
        if not isinstance(before_flows, dict) or not isinstance(after_flows, dict):
            return []

        active_switches = []

        def sort_key(dpid_str):
            try:
                return (0, int(dpid_str))
            except (TypeError, ValueError):
                return (1, str(dpid_str))

        for dpid_key in sorted(after_flows.keys(), key=sort_key):
            before_list = before_flows.get(dpid_key, []) or []
            after_list = after_flows.get(dpid_key, []) or []

            before_by_sig = {}
            for flow in before_list:
                sig = self._flow_signature(flow)
                before_by_sig[sig] = int(flow.get("packet_count", 0) or 0)

            delta_total = 0
            for flow in after_list:
                if not self._flow_matches_endpoints(flow, src_ip=src_ip, dst_ip=dst_ip):
                    continue
                if not self._flow_forwards_packets(flow):
                    continue

                sig = self._flow_signature(flow)
                after_count = int(flow.get("packet_count", 0) or 0)
                before_count = before_by_sig.get(sig, 0)
                if after_count > before_count:
                    delta_total += after_count - before_count

            if delta_total > 0:
                name = str(dpid_key)
                if not name.startswith(switch_prefix):
                    name = f"{switch_prefix}{name}"
                active_switches.append(name)

        return active_switches

    @staticmethod
    def _flow_signature(flow):
        match = flow.get("match") or {}
        match_items = tuple(sorted((str(k), str(v)) for k, v in match.items()))
        return (
            int(flow.get("table_id", 0) or 0),
            int(flow.get("priority", 0) or 0),
            match_items,
        )

    @staticmethod
    def _flow_matches_endpoints(flow, src_ip=None, dst_ip=None):
        match = flow.get("match") or {}
        flow_src = match.get("nw_src") or match.get("ipv4_src")
        flow_dst = match.get("nw_dst") or match.get("ipv4_dst")

        if src_ip and flow_src and flow_src != src_ip:
            return False
        if dst_ip and flow_dst and flow_dst != dst_ip:
            return False
        return True

    @staticmethod
    def _flow_forwards_packets(flow):
        actions = flow.get("actions")
        if actions is None:
            return True
        if isinstance(actions, list):
            if len(actions) == 0:
                # OpenFlow empty action list represents DROP
                return False
            # Exclude table-miss / controller-punt rules that only send to CONTROLLER
            non_controller = []
            for act in actions:
                if isinstance(act, str):
                    if act.strip().upper() != "OUTPUT:CONTROLLER":
                        non_controller.append(act)
                elif isinstance(act, dict):
                    if not (
                        str(act.get("type", "")).upper() == "OUTPUT"
                        and str(act.get("port", "")).upper() == "CONTROLLER"
                    ):
                        non_controller.append(act)
                else:
                    non_controller.append(act)
            return len(non_controller) > 0
        return True

    # ==========================================
    # 3. FLOW MODIFICATION & SNAPSHOT RESTORE
    # ==========================================

    def add_flow(self, flow_entry):
        """Install a flow entry via Ryu /stats/flowentry/add."""
        return self._request("POST", "/stats/flowentry/add", payload=flow_entry)

    def delete_flow(self, flow_entry):
        """Delete matching flow entries via Ryu /stats/flowentry/delete."""
        return self._request("POST", "/stats/flowentry/delete", payload=flow_entry)

    def clear_flows(self, dpid):
        """Clear all flow entries on a switch via Ryu /stats/flowentry/clear/<dpid>."""
        return self._request("DELETE", f"/stats/flowentry/clear/{dpid}")

    def restore_flow_snapshot(self, snapshot):
        """
        Restore all switches to a previously captured flow snapshot.

        Validates and converts every flow entry across all switches before clearing
        any switch table so a conversion error leaves existing network flows untouched.
        """
        if not isinstance(snapshot, dict):
            raise ValueError("Snapshot must be a dictionary mapping dpid -> list of flows")

        prepared = []
        for dpid_key, flows in snapshot.items():
            try:
                dpid = int(dpid_key)
            except (TypeError, ValueError):
                dpid = dpid_key

            normalized_flows = [self._to_flow_mod(dpid, flow) for flow in (flows or [])]
            prepared.append((str(dpid_key), dpid, normalized_flows))

        restored_switches = []
        restored_flows_count = 0

        for dpid_str, dpid, normalized_flows in prepared:
            self.clear_flows(dpid)
            for flow_mod in normalized_flows:
                self.add_flow(flow_mod)
                restored_flows_count += 1
            restored_switches.append(dpid_str)

        return {
            "restored_switches": restored_switches,
            "restored_flows_count": restored_flows_count,
        }

    @classmethod
    def _to_flow_mod(cls, dpid, flow):
        actions = [cls._normalize_action(a) for a in (flow.get("actions") or [])]
        payload = {
            "dpid": dpid,
            "cookie": flow.get("cookie", 0),
            "table_id": flow.get("table_id", 0),
            "priority": flow.get("priority", 0),
            "idle_timeout": flow.get("idle_timeout", 0),
            "hard_timeout": flow.get("hard_timeout", 0),
            "match": flow.get("match", {}),
            "actions": actions,
        }
        return payload

    @staticmethod
    def _normalize_action(action):
        """
        Convert a Ryu /stats/flow/<dpid> action string into a /stats/flowentry/add dict.

        Supports OUTPUT, SET_QUEUE, METER, GROUP, GOTO_TABLE, and SET_FIELD.
        Note: Replaying METER or SET_QUEUE flows requires those meter/queue objects
        to exist on the switch; for complex compiler state, pass a custom
        `rollback_handler` to RollbackManager.
        """
        if isinstance(action, dict):
            return action
        if isinstance(action, str):
            raw = action.strip()
            if ":" in raw:
                kind, arg = raw.split(":", 1)
                kind = kind.strip().upper()
                arg = arg.strip()
                if kind == "OUTPUT":
                    port = int(arg) if arg.isdigit() else arg
                    return {"type": "OUTPUT", "port": port}
                if kind == "SET_QUEUE":
                    return {"type": "SET_QUEUE", "queue_id": int(arg) if arg.isdigit() else arg}
                if kind == "METER":
                    return {"type": "METER", "meter_id": int(arg) if arg.isdigit() else arg}
                if kind == "GROUP":
                    return {"type": "GROUP", "group_id": int(arg) if arg.isdigit() else arg}
                if kind == "GOTO_TABLE":
                    return {"type": "GOTO_TABLE", "table_id": int(arg) if arg.isdigit() else arg}
                if kind == "SET_FIELD":
                    inner = arg.strip()
                    if inner.startswith("{") and inner.endswith("}"):
                        inner = inner[1:-1].strip()
                    if ":" not in inner:
                        raise ValueError(
                            f"Cannot parse SET_FIELD action string {action!r}; "
                            "supply a compiler rollback_handler instead."
                        )
                    field_name, field_val = inner.split(":", 1)
                    field_name = field_name.strip().strip("'\"")
                    field_val = field_val.strip().strip("'\"")
                    if field_val.isdigit():
                        field_val = int(field_val)
                    return {
                        "type": "SET_FIELD",
                        "field": field_name,
                        "value": field_val,
                    }
            raise ValueError(
                f"Unsupported OpenFlow action string for REST replay: {action!r}; "
                "supply a compiler rollback_handler instead."
            )
        return action

    def measure_link_utilization(self, dpid, port_no, interval=2.0, capacity_mbps=100.0, direction="tx"):
        """Compute link throughput (Mbps) and utilization (%) via delta_bytes * 8 / (dt * C)."""
        def _port_bytes(ports):
            for p in ports:
                if str(p.get("port_no")) == str(port_no):
                    if direction == "rx":
                        return int(p.get("rx_bytes", 0) or 0)
                    if direction == "both":
                        return int(p.get("rx_bytes", 0) or 0) + int(p.get("tx_bytes", 0) or 0)
                    return int(p.get("tx_bytes", 0) or 0)
            raise RyuRestError(f"Port {port_no} not found on switch {dpid}")

        b1 = _port_bytes(self.get_port_stats(dpid))
        t1 = time.perf_counter()
        time.sleep(float(interval))
        b2 = _port_bytes(self.get_port_stats(dpid))
        t2 = time.perf_counter()

        dt = max(t2 - t1, 1e-6)
        delta_bytes = max(0, b2 - b1)
        throughput_mbps = (delta_bytes * 8.0) / (dt * 1_000_000.0)
        utilization_pct = (delta_bytes * 8.0 * 100.0) / (dt * float(capacity_mbps) * 1_000_000.0)
        return {
            "dpid": int(dpid),
            "port_no": int(port_no) if str(port_no).isdigit() else port_no,
            "interval_s": round(dt, 3),
            "delta_bytes": delta_bytes,
            "capacity_mbps": float(capacity_mbps),
            "throughput_mbps": round(throughput_mbps, 3),
            "utilization_pct": round(utilization_pct, 3),
        }
