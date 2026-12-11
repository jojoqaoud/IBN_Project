"""IBN backend: keeps Mininet running and takes commands over HTTP.
Put this file inside member4_verifier and run it with start_all.sh."""
import json, os, subprocess, time, urllib.request, urllib.error
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer

from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import LinearTopo
from verification_pipeline import VerificationPipeline
from stats_collector import StatsCollector

M2_URL = "http://127.0.0.1:5001"
M3_URL = "http://127.0.0.1:8080"
M1_DIR = os.environ["M1_DIR"]
VAL_PY = os.environ["VAL_PY"]
PORT = int(os.environ.get("BACKEND_PORT", "8000"))

M1_CODE = ("import sys, json; sys.path.insert(0, sys.argv[1]); "
           "from translator import translate_intent; "
           "print(json.dumps(translate_intent(sys.argv[2])))")

active = {}  # intent id -> {"command", "intent"}
net = None
pipeline = None


def call_member1(text):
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


def run_command(text):
    result = {"command": text, "intent": None, "validation": None,
              "execution": None, "verification": None, "final_status": None}

    intent = call_member1(text)
    result["intent"] = intent

    code, validation = http_json("POST", M2_URL + "/intents", intent)
    result["validation"] = validation
    if code != 201:
        result["final_status"] = "REJECTED"
        return result
    intent["id"] = validation["id"]

    keep = False
    try:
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
    finally:
        if not keep:
            http_json("DELETE", M2_URL + "/intents/%s" % intent["id"])


def delete_intent(intent_id):
    rb = pipeline.rollback_manager.execute_rollback(intent_id=active[intent_id]["intent"]["id"])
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

    def do_OPTIONS(self):
        self.reply(200, {})

    def do_GET(self):
        if self.path == "/health":
            self.reply(200, {"ok": True})
        elif self.path == "/intents":
            self.reply(200, list(active.values()))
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


def main():
    global net, pipeline
    net = Mininet(topo=LinearTopo(k=2), controller=None, autoSetMacs=True,
                  switch=partial(OVSSwitch, protocols="OpenFlow13"))
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    try:
        net.start()
        time.sleep(3)
        net.pingAll()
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
        net.stop()


if __name__ == "__main__":
    main()
