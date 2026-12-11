"""10-switch Track 4 end-to-end experiment script (runs against live backend.py on port 8000).

Measures:
  - Baseline check (/health: 10 switches, 10 hosts)
  - End-to-end latency from user command -> LLM -> Validator -> Ryu -> Verifier (VERIFIED)
  - Rollback latency and deletion_verified on DELETE /intents/{id}
  - Safety rejection on server isolate (isolate h8)
  - 5 repetitions per scenario (mean +- std), saving experiment_10switch_results.json
"""
import json
import statistics as st
import time
import urllib.error
import urllib.request

BASE_URL = "http://127.0.0.1:8000"
RUNS = 5
OUT_FILE = "experiment_10switch_results.json"

SCENARIOS = [
    {"name": "block", "text": "block traffic from h4 to h8", "expect_status": "VERIFIED"},
    {"name": "allow", "text": "allow traffic from h5 to h9", "expect_status": "VERIFIED"},
    {"name": "isolate", "text": "isolate h6", "expect_status": "VERIFIED"},
    {"name": "limit_bandwidth", "text": "limit bandwidth between h2 and h10 to 10 mbps", "expect_status": "VERIFIED"},
    {"name": "route_via_s7", "text": "route traffic from h1 to h8 through s7", "expect_status": "VERIFIED"},
    {"name": "unsafe_server", "text": "isolate h8", "expect_status": "REJECTED"},
]


def http_json(method, path, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode())


def clear_active_intents():
    _, active = http_json("GET", "/intents")
    for item in active:
        intent_id = item.get("intent", {}).get("id")
        if intent_id is not None:
            http_json("DELETE", f"/intents/{intent_id}")


def main():
    _, health = http_json("GET", "/health")
    print("Topology health:", health)
    if health.get("switches", 0) < 10 or health.get("hosts", 0) < 10:
        raise RuntimeError(f"Expected >=10 switches and >=10 hosts, got {health}")

    clear_active_intents()

    per_scenario = {s["name"]: [] for s in SCENARIOS}

    for run_idx in range(1, RUNS + 1):
        print(f"\n=== RUN {run_idx}/{RUNS} ===")
        for sc in SCENARIOS:
            t0 = time.perf_counter()
            _, res = http_json("POST", "/command", {"text": sc["text"]})
            e2e_ms = (time.perf_counter() - t0) * 1000.0

            final_status = res.get("final_status")
            matched = final_status == sc["expect_status"]

            rb_ms = None
            deletion_verified = None
            intent_id = (res.get("intent") or {}).get("id")
            if final_status == "VERIFIED" and intent_id is not None:
                _, rb = http_json("DELETE", f"/intents/{intent_id}")
                rb_ms = rb.get("rollback_time_ms")
                deletion_verified = rb.get("deletion_verified")

            ver = res.get("verification") or {}
            record = {
                "run": run_idx,
                "final_status": final_status,
                "matched": matched,
                "e2e_ms": round(e2e_ms, 2),
                "rollback_ms": rb_ms,
                "deletion_verified": deletion_verified,
                "actual_result": ver.get("actual_result"),
            }
            per_scenario[sc["name"]].append(record)
            print(
                f"  {sc['name']:16s} -> {final_status:8s} | e2e={e2e_ms:8.1f} ms"
                + (f" | rb={rb_ms:.1f} ms" if rb_ms is not None else "")
                + (f" | {ver.get('actual_result')}" if ver.get("actual_result") else "")
            )

    summary = {}
    print("\n=== SUMMARY (10 switches, 10 hosts, 5 runs) ===")
    for name, rows in per_scenario.items():
        e2e_vals = [r["e2e_ms"] for r in rows]
        rb_vals = [r["rollback_ms"] for r in rows if r["rollback_ms"] is not None]
        passed = sum(1 for r in rows if r["matched"])
        entry = {
            "runs": len(rows),
            "matched": passed,
            "accuracy_pct": round(100.0 * passed / len(rows), 1),
            "e2e_mean_ms": round(st.mean(e2e_vals), 2),
            "e2e_std_ms": round(st.stdev(e2e_vals), 2) if len(e2e_vals) > 1 else 0.0,
            "rollback_mean_ms": round(st.mean(rb_vals), 2) if rb_vals else None,
            "rollback_std_ms": round(st.stdev(rb_vals), 2) if len(rb_vals) > 1 else None,
        }
        summary[name] = entry
        rb_str = (
            f"{entry['rollback_mean_ms']} +- {entry['rollback_std_ms']} ms"
            if entry["rollback_mean_ms"] is not None
            else "N/A"
        )
        print(
            f"{name:16s} | acc={entry['accuracy_pct']:5.1f}% | "
            f"e2e={entry['e2e_mean_ms']} +- {entry['e2e_std_ms']} ms | rb={rb_str}"
        )

    output = {
        "topology": health,
        "runs_per_scenario": RUNS,
        "summary": summary,
        "raw_runs": per_scenario,
    }
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"\nSaved {OUT_FILE}")


if __name__ == "__main__":
    main()
