"""IBN backend: keeps Mininet running and takes commands over HTTP.

This file lives at the project root and is started by start_all.sh.
Track 4 topology comes from topology.json: at least 10 switches and 10 hosts.
"""
import json, os, re, subprocess, sys, time, urllib.request, urllib.error
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERIFIER_DIR = ROOT / "Verifier and Testing Module"
if str(VERIFIER_DIR) not in sys.path:
    sys.path.insert(0, str(VERIFIER_DIR))

from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.link import TCLink
from mininet.topo import Topo
from verification_pipeline import VerificationPipeline
from stats_collector import StatsCollector

M2_URL = "http://127.0.0.1:5001"
M3_URL = "http://127.0.0.1:8080"
M1_DIR = os.environ.get("M1_DIR", str(ROOT))
VAL_PY = os.environ.get("VAL_PY", "")
PORT = int(os.environ.get("BACKEND_PORT", "8000"))
TOPO_PATH = ROOT / "topology.json"
GROUPS_PATH = ROOT / "groups.json"
DASHBOARD_DIR = ROOT / "dashboard"
LINK_DELAY = "2ms"

# Load the Member 1 files by their real names (M1_translator.py imports intent_schema).
M1_CODE = (
    "import importlib.util, json, sys\n"
    "from pathlib import Path\n"
    "root = Path(sys.argv[1])\n"
    "def load(name, filename):\n"
    "    spec = importlib.util.spec_from_file_location(name, root / filename)\n"
    "    mod = importlib.util.module_from_spec(spec)\n"
    "    sys.modules[name] = mod\n"
    "    spec.loader.exec_module(mod)\n"
    "    return mod\n"
    "load('intent_schema', 'M1_intent_schema.py')\n"
    "translator = load('translator', 'M1_translator.py')\n"
    "print(json.dumps(translator.translate_intent(sys.argv[2])))\n"
)

active = {}  # intent id -> {"command", "intent"}
net = None
pipeline = None


class TrackTopo(Topo):
    """Lab 2x3 grid extended to the switches and hosts listed in topology.json.

    Switch-to-switch links use the course parameters: 100 Mbps and 2 ms delay.
    Host n gets 10.0.0.n and MAC 00:00:00:00:00:n, matching the Ryu aliases.
    """

    def build(self):
        with open(TOPO_PATH, encoding="utf-8") as f:
            spec = json.load(f)
        switches = list(spec["switches"])
        hosts = dict(spec["hosts"])
        if len(switches) < 10:
            raise ValueError("Track 4 needs at least 10 switches, found %d" % len(switches))
        if len(hosts) < 10:
            raise ValueError("Track 4 needs at least 10 hosts, found %d" % len(hosts))
        bw = spec.get("link_capacity_mbps", 100)
        for sw in switches:
            self.addSwitch(sw)
        for name in sorted(hosts, key=lambda n: int(n[1:])):
            n = int(name[1:])
            self.addHost(
                name,
                ip="10.0.0.%d/24" % n,
                mac="00:00:00:00:00:%02x" % n,
            )
            self.addLink(name, hosts[name])
        for a, b in spec["links"]:
            self.addLink(a, b, cls=TCLink, bw=bw, delay=LINK_DELAY)


def call_member1(text):
    if not VAL_PY:
        raise RuntimeError("VAL_PY is not set. Start the stack with start_all.sh")
    out = subprocess.check_output([VAL_PY, "-c", M1_CODE, M1_DIR, text], text=True, timeout=120)
    return json.loads(out.strip().splitlines()[-1])


def http_json(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    try:
        return status, json.loads(raw.decode() or "{}")
    except ValueError:
        return status, {"error": raw.decode(errors="replace")}


def load_groups():
    if not GROUPS_PATH.exists():
        return {}
    with open(GROUPS_PATH, encoding="utf-8") as f:
        return json.load(f)


def expand_group_intents(intent):
    """Expand group names (clients, servers, iot) into host-level intents for M3/M4."""
    groups = load_groups()
    base_id = int(intent["id"])
    itype = intent.get("type")

    if itype == "isolate":
        target = intent.get("target")
        if target in groups:
            return [
                {**intent, "id": base_id * 100 + idx, "target": h}
                for idx, h in enumerate(groups[target], start=1)
            ]
        return [intent]

    src = intent.get("src")
    dst = intent.get("dst")
    if src not in groups and dst not in groups:
        return [intent]

    srcs = groups.get(src, [src])
    dsts = groups.get(dst, [dst])
    expanded = []
    idx = 1
    for s in srcs:
        for d in dsts:
            if s == d:
                continue
            expanded.append({**intent, "id": base_id * 100 + idx, "src": s, "dst": d})
            idx += 1
    return expanded


def detect_ambiguity(text):
    """Return a bilingual clarifying question if the command is missing required details."""
    low = text.lower()
    entities = re.findall(r"\b(?:h(?:10|[1-9])|clients?|servers?|iot)\b", low)
    switches = re.findall(r"\bs(?:10|[1-9])\b", low)
    has_rate = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:mbps|mb|kbps|gbps)?\b", re.sub(r"\b[hs](?:10|[1-9])\b", "", low)))

    if any(w in low for w in ("block", "deny", "drop", "allow", "permit")) and len(entities) < 2:
        return (
            "Which source and destination hosts/groups do you mean (e.g., h1 to h2 or clients to servers)? / "
            "حدد الـ source والـ destination من فضلك (مثال: من h1 إلى h2 أو clients إلى servers)."
        )
    if any(w in low for w in ("isolate", "quarantine")) and len(entities) < 1:
        return (
            "Which host or group would you like to isolate (h1-h10, clients, servers, iot)? / "
            "أي جهاز أو مجموعة تريد عزله (h1-h10 أو clients/servers/iot)؟"
        )
    if any(w in low for w in ("route", "via", "through")):
        if len(entities) < 2 or len(switches) < 1:
            return (
                "Please specify source, destination, and the switch (s1-s10) to route through. / "
                "من فضلك حدد البداية والنهاية والسويتش المطلوب المرور به (s1-s10)."
            )
    if any(w in low for w in ("bandwidth", "limit", "cap", "rate")):
        if len(entities) < 2 or not has_rate:
            return (
                "Please specify both hosts/groups and the bandwidth limit in Mbps (e.g., h1 and h2 to 10 mbps). / "
                "من فضلك حدد الجهازين/المجموعتين والحد الأقصى للسرعة بالميجابت في الثانية (مثال: 10 mbps)."
            )
    return None


def explain_network_state(lang="both", query=""):
    """Summarize live topology, active intents, and Ryu statistics in English and/or Arabic."""
    sw_count = len(net.switches) if net is not None else 0
    h_count = len(net.hosts) if net is not None else 0
    stats = {}
    if pipeline is not None:
        try:
            stats = pipeline.stats_collector.summarize_network_stats()
        except Exception:
            stats = {}

    total_flows = stats.get("total_flows", 0)
    total_packets = stats.get("total_flow_packets", 0)
    dropped = stats.get("total_dropped_packets", 0)

    mentioned_hosts = re.findall(r"\bh(?:10|[1-9])\b", (query or "").lower())
    relevant = []
    for k, v in active.items():
        it = v.get("intent", {})
        fields = " ".join(str(it.get(f, "")) for f in ("src", "dst", "target", "via")).lower()
        if not mentioned_hosts or any(h in fields for h in mentioned_hosts):
            relevant.append(f"#{k} ({it.get('type', '')}): {v['command']}")

    if mentioned_hosts and not relevant:
        en_policies = f"no active restrictions affecting {', '.join(mentioned_hosts)} (normal shortest-path forwarding applies)"
        ar_policies = f"لا توجد قيود نشطة على {', '.join(mentioned_hosts)} (التوجيه يعمل عبر أقصر مسار)"
    else:
        en_policies = ", ".join(relevant) if relevant else "none"
        ar_policies = "، ".join(relevant) if relevant else "لا يوجد"

    en = (
        f"Network has {sw_count} switches and {h_count} hosts (100 Mbps, 2ms links). "
        f"Live Ryu stats: {total_flows} active OpenFlow rules, {total_packets} matched packets, "
        f"{dropped} dropped packets. Active policies ({len(active)} total): {en_policies}."
    )
    ar = (
        f"الشبكة تحتوي على {sw_count} سويتشات و{h_count} أجهزة (بسرعة 100 Mbps وتأخير 2ms). "
        f"إحصائيات Ryu الحالية: {total_flows} قاعدة OpenFlow، {total_packets} حزمة، و{dropped} حزمة مفقودة. "
        f"السياسات النشطة ({len(active)} إجمالاً): {ar_policies}."
    )
    if lang == "ar":
        return {"language": "ar", "explanation": ar, "stats": stats, "active_intents": len(active)}
    if lang == "en":
        return {"language": "en", "explanation": en, "stats": stats, "active_intents": len(active)}
    return {"explanation_en": en, "explanation_ar": ar, "stats": stats, "active_intents": len(active)}


def run_command(text):
    low = text.lower()
    if any(k in low for k in ("explain", "why", "network state", "network status", "حالة الشبكة", "اشرح", "وضع الشبكة", "ليه")):
        lang = "ar" if any("\u0600" <= ch <= "\u06ff" for ch in text) else "en"
        exp = explain_network_state(lang=lang, query=text)
        return {
            "command": text,
            "intent": None,
            "validation": None,
            "execution": None,
            "verification": None,
            "explanation": exp["explanation"],
            "details": exp,
            "final_status": "EXPLAINED",
        }

    clarification = detect_ambiguity(text)
    if clarification:
        return {
            "command": text,
            "intent": None,
            "validation": None,
            "execution": None,
            "verification": None,
            "clarification_question": clarification,
            "final_status": "NEEDS_CLARIFICATION",
        }

    result = {"command": text, "intent": None, "validation": None,
              "execution": None, "verification": None, "final_status": None}

    try:
        intent = call_member1(text)
    except Exception as exc:
        return {
            "command": text,
            "intent": None,
            "validation": None,
            "execution": None,
            "verification": None,
            "clarification_question": (
                f"Could not parse the command clearly ({exc}). "
                "Please specify action, hosts, and parameters. / "
                "الأمر غير واضح، من فضلك حدد العملية والأجهزة المطلوبة."
            ),
            "final_status": "NEEDS_CLARIFICATION",
        }
    result["intent"] = intent

    code, validation = http_json("POST", M2_URL + "/intents", intent)
    result["validation"] = validation
    if code != 201:
        result["final_status"] = "REJECTED"
        return result
    intent["id"] = validation["id"]

    keep = False
    sub_intents = expand_group_intents(intent)
    installed_sub_ids = []
    try:
        if len(sub_intents) == 1 and sub_intents[0]["id"] == intent["id"]:
            snapshot = pipeline.capture_pre_intent_state(intent_id=intent["id"])
            code, execution = http_json("POST", M3_URL + "/intent", intent)
            result["execution"] = execution
            if code != 200:
                result["final_status"] = "COMPILE_FAILED"
                return result
            summary = pipeline.verify_and_recover(
                intent, net=net, execution_report=execution, pre_snapshot=snapshot)
            result["verification"] = summary["verification_result"]
            result["final_status"] = summary["final_status"]
            if summary["final_status"] == "VERIFIED":
                keep = True
                active[str(intent["id"])] = {"command": text, "intent": intent}
            elif summary["final_status"] != "ROLLED_BACK":
                # rules may still be on the switches: keep it listed so it can be deleted
                keep = True
                active[str(intent["id"])] = {"command": text, "intent": intent}
            return result

        # Group intent expanded into multiple host-level intents
        executions = []
        verifications = []
        for sub in sub_intents:
            snapshot = pipeline.capture_pre_intent_state(intent_id=sub["id"])
            code, execution = http_json("POST", M3_URL + "/intent", sub)
            executions.append(execution)
            if code != 200:
                for sid in installed_sub_ids:
                    pipeline.rollback_manager.execute_rollback(intent_id=sid)
                result["execution"] = executions
                result["final_status"] = "COMPILE_FAILED"
                return result
            summary = pipeline.verify_and_recover(
                sub, net=net, execution_report=execution, pre_snapshot=snapshot)
            verifications.append(summary["verification_result"])
            if summary["final_status"] != "VERIFIED":
                for sid in installed_sub_ids:
                    pipeline.rollback_manager.execute_rollback(intent_id=sid)
                result["execution"] = executions
                result["verification"] = verifications
                result["final_status"] = summary["final_status"]
                return result
            installed_sub_ids.append(sub["id"])

        keep = True
        active[str(intent["id"])] = {"command": text, "intent": intent, "sub_ids": installed_sub_ids}
        result["execution"] = executions
        result["verification"] = verifications
        result["final_status"] = "VERIFIED"
        return result
    finally:
        if not keep:
            http_json("DELETE", M2_URL + "/intents/%s" % intent["id"])


def delete_intent(intent_id):
    entry = active[intent_id]
    sub_ids = entry.get("sub_ids")
    if sub_ids:
        results = [pipeline.rollback_manager.execute_rollback(intent_id=sid) for sid in sub_ids]
        all_ok = all(r.get("status") == "ROLLED_BACK" for r in results)
        if all_ok:
            http_json("DELETE", M2_URL + "/intents/" + intent_id)
            del active[intent_id]
        return {
            "status": "ROLLED_BACK" if all_ok else "ROLLBACK_FAILED",
            "intent_id": entry["intent"]["id"],
            "rollback_executed": True,
            "deletion_verified": all(r.get("deletion_verified") for r in results),
            "sub_rollbacks": len(results),
            "total_removed_flows": sum(r.get("restored_flows_count", 0) for r in results),
        }

    rb = pipeline.rollback_manager.execute_rollback(intent_id=entry["intent"]["id"])
    if rb["status"] == "ROLLED_BACK":
        http_json("DELETE", M2_URL + "/intents/" + intent_id)
        del active[intent_id]
    return rb


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def reply_file(self, path, content_type):
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.reply(200, {})

    def do_GET(self):
        if self.path in ("/", "/index.html") and (DASHBOARD_DIR / "index.html").exists():
            self.reply_file(DASHBOARD_DIR / "index.html", "text/html; charset=utf-8")
        elif self.path == "/static/app.js" and (DASHBOARD_DIR / "static" / "app.js").exists():
            self.reply_file(DASHBOARD_DIR / "static" / "app.js", "application/javascript; charset=utf-8")
        elif self.path == "/static/style.css" and (DASHBOARD_DIR / "static" / "style.css").exists():
            self.reply_file(DASHBOARD_DIR / "static" / "style.css", "text/css; charset=utf-8")
        elif self.path == "/health":
            self.reply(200, {"ok": True, "switches": len(net.switches), "hosts": len(net.hosts)})
        elif self.path == "/intents":
            self.reply(200, list(active.values()))
        elif self.path == "/topology":
            with open(TOPO_PATH, encoding="utf-8") as f:
                topo_spec = json.load(f)
            topo_spec["groups"] = load_groups()
            topo_spec["live_switches"] = len(net.switches) if net else 0
            topo_spec["live_hosts"] = len(net.hosts) if net else 0
            self.reply(200, topo_spec)
        elif self.path == "/links":
            code, ryu_links = http_json("GET", M3_URL + "/v1.0/topology/links")
            with open(TOPO_PATH, encoding="utf-8") as f:
                topo_spec = json.load(f)
            self.reply(200, {
                "configured_links": topo_spec.get("links", []),
                "link_capacity_mbps": topo_spec.get("link_capacity_mbps", 100),
                "ryu_discovered_links": ryu_links if code == 200 else [],
            })
        elif self.path.startswith("/flows"):
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(self.path).query)
            dpid_param = qs.get("dpid", [None])[0]
            if dpid_param is not None:
                dpid_int = int(dpid_param)
                raw = {str(dpid_int): pipeline.stats_collector.get_flow_stats(dpid_int)}
            else:
                raw = pipeline.stats_collector.get_all_flow_stats()
            flows = []
            for dpid_key, entries in raw.items():
                for f in entries or []:
                    flows.append({
                        "switch_id": f"s{dpid_key}" if str(dpid_key).isdigit() else str(dpid_key),
                        "dpid": int(dpid_key) if str(dpid_key).isdigit() else dpid_key,
                        "priority": f.get("priority", 0),
                        "match": f.get("match", {}),
                        "actions": f.get("actions", []),
                        "packet_count": f.get("packet_count", 0),
                        "byte_count": f.get("byte_count", 0),
                        "cookie": f.get("cookie", 0),
                    })
            self.reply(200, {"total_flows": len(flows), "flows": flows})
        elif self.path.startswith("/utilization"):
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(self.path).query)
            dpid = int(qs.get("dpid", ["1"])[0])
            port = int(qs.get("port", ["2"])[0])
            interval = float(qs.get("interval", ["2.0"])[0])
            self.reply(200, pipeline.stats_collector.measure_link_utilization(
                dpid=dpid, port_no=port, interval=interval, capacity_mbps=100.0
            ))
        elif self.path.startswith("/explain"):
            lang = "ar" if "lang=ar" in self.path else ("en" if "lang=en" in self.path else "both")
            self.reply(200, explain_network_state(lang=lang))
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/command":
            return self.reply(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            text = json.loads(self.rfile.read(length))["text"].strip()
            if not text:
                raise ValueError
        except Exception:
            return self.reply(400, {"error": 'send JSON like {"text": "block h1 to h2"}'})
        try:
            self.reply(200, run_command(text))
        except Exception as e:
            self.reply(500, {"error": "%s: %s" % (type(e).__name__, e)})

    def do_DELETE(self):
        intent_id = self.path.rsplit("/", 1)[-1]
        if not self.path.startswith("/intents/") or intent_id not in active:
            return self.reply(404, {"error": "no such active intent"})
        try:
            self.reply(200, delete_intent(intent_id))
        except Exception as e:
            self.reply(500, {"error": "%s: %s" % (type(e).__name__, e)})


def wait_for_ping(network):
    """Give Ryu time to learn the looped grid, then retry pingAll."""
    print("Waiting for link discovery before pingAll", flush=True)
    time.sleep(8)
    loss = 100.0
    for _ in range(4):
        loss = network.pingAll()
        if loss == 0:
            break
        time.sleep(3)
    return loss


def main():
    global net, pipeline
    topo = TrackTopo()
    print(
        "Track 4 topology: %d switches, %d hosts, switch links %s Mbps %s"
        % (len(topo.switches()), len(topo.hosts()), 100, LINK_DELAY),
        flush=True,
    )
    net = Mininet(topo=topo, controller=None, autoSetMacs=False,
                  switch=partial(OVSSwitch, protocols="OpenFlow13"))
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    try:
        net.start()
        loss = wait_for_ping(net)
        print("pingAll loss: %s%%" % loss, flush=True)
        pipeline = VerificationPipeline(
            stats_collector=StatsCollector(base_url=M3_URL), compiler_base_url=M3_URL)
        # one request at a time, so Mininet is never used by two commands at once
        server = HTTPServer(("0.0.0.0", PORT), Handler)
        print("Backend ready on port %d (Ctrl+C to stop)" % PORT, flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for intent_id in list(active):
            try:
                delete_intent(intent_id)
            except Exception as e:
                print("cleanup failed for", intent_id, e)
        if net is not None:
            net.stop()


if __name__ == "__main__":
    main()
