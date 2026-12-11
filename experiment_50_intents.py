"""Evaluate M1_translator on 50 Track 4 intents (checking full JSON fields, not just type)."""
import json
import statistics as st
import time

from M1_intent_schema import NetworkIntent
from M1_translator import translate_intent

TESTS = [
    # BLOCK (10)
    ("Block traffic from h1 to h2", {"type": "block", "src": "h1", "dst": "h2"}),
    ("Deny communication from h4 to h8", {"type": "block", "src": "h4", "dst": "h8"}),
    ("Drop packets from h3 to h7", {"type": "block", "src": "h3", "dst": "h7"}),
    ("Prevent h5 from reaching h9", {"type": "block", "src": "h5", "dst": "h9"}),
    ("Stop traffic from h2 to h10", {"type": "block", "src": "h2", "dst": "h10"}),
    ("Block communication from clients to servers", {"type": "block", "src": "clients", "dst": "servers"}),
    ("Deny packets from iot to servers", {"type": "block", "src": "iot", "dst": "servers"}),
    ("Reject traffic from h6 to h1", {"type": "block", "src": "h6", "dst": "h1"}),
    ("Do not allow h9 to access h7", {"type": "block", "src": "h9", "dst": "h7"}),
    ("Block traffic from h10 to clients", {"type": "block", "src": "h10", "dst": "clients"}),

    # ALLOW (10)
    ("Allow traffic from h1 to h2", {"type": "allow", "src": "h1", "dst": "h2"}),
    ("Permit packets from h5 to h9", {"type": "allow", "src": "h5", "dst": "h9"}),
    ("Enable communication from h3 to h7", {"type": "allow", "src": "h3", "dst": "h7"}),
    ("Let h4 access h8", {"type": "allow", "src": "h4", "dst": "h8"}),
    ("Allow traffic from clients to servers", {"type": "allow", "src": "clients", "dst": "servers"}),
    ("Permit communication from h6 to h10", {"type": "allow", "src": "h6", "dst": "h10"}),
    ("Accept packets from h2 to h7", {"type": "allow", "src": "h2", "dst": "h7"}),
    ("Enable traffic from iot to h8", {"type": "allow", "src": "iot", "dst": "h8"}),
    ("Allow h1 to reach h9", {"type": "allow", "src": "h1", "dst": "h9"}),
    ("Permit access from h4 to h5", {"type": "allow", "src": "h4", "dst": "h5"}),

    # ISOLATE (10)
    ("Isolate h1", {"type": "isolate", "target": "h1"}),
    ("Quarantine h3", {"type": "isolate", "target": "h3"}),
    ("Isolate host h6", {"type": "isolate", "target": "h6"}),
    ("Disconnect h4 from the network", {"type": "isolate", "target": "h4"}),
    ("Isolate h5", {"type": "isolate", "target": "h5"}),
    ("Quarantine h9", {"type": "isolate", "target": "h9"}),
    ("Isolate h10", {"type": "isolate", "target": "h10"}),
    ("Disconnect h2 from the network", {"type": "isolate", "target": "h2"}),
    ("Isolate iot", {"type": "isolate", "target": "iot"}),
    ("Isolate clients", {"type": "isolate", "target": "clients"}),

    # ROUTE VIA (10)
    ("Route traffic from h1 to h8 through s7", {"type": "route_via", "src": "h1", "dst": "h8", "via": "s7"}),
    ("Send traffic from h1 to h8 via s3", {"type": "route_via", "src": "h1", "dst": "h8", "via": "s3"}),
    ("Route packets from h4 to h7 through s8", {"type": "route_via", "src": "h4", "dst": "h7", "via": "s8"}),
    ("Forward traffic from h2 to h10 via s4", {"type": "route_via", "src": "h2", "dst": "h10", "via": "s4"}),
    ("Route traffic from h3 to h9 through s2", {"type": "route_via", "src": "h3", "dst": "h9", "via": "s2"}),
    ("Direct traffic from h5 to h7 via s9", {"type": "route_via", "src": "h5", "dst": "h7", "via": "s9"}),
    ("Send packets from h6 to h1 through s6", {"type": "route_via", "src": "h6", "dst": "h1", "via": "s6"}),
    ("Route traffic from h1 to h10 via s5", {"type": "route_via", "src": "h1", "dst": "h10", "via": "s5"}),
    ("Forward traffic from h4 to h9 through s10", {"type": "route_via", "src": "h4", "dst": "h9", "via": "s10"}),
    ("Route traffic from h2 to h7 via s1", {"type": "route_via", "src": "h2", "dst": "h7", "via": "s1"}),

    # LIMIT BANDWIDTH (10)
    ("Limit bandwidth between h1 and h2 to 10 mbps", {"type": "limit_bandwidth", "src": "h1", "dst": "h2", "mbps": 10.0}),
    ("Limit bandwidth between h2 and h10 to 10 mbps", {"type": "limit_bandwidth", "src": "h2", "dst": "h10", "mbps": 10.0}),
    ("Cap traffic from h4 to h8 at 20 mbps", {"type": "limit_bandwidth", "src": "h4", "dst": "h8", "mbps": 20.0}),
    ("Throttle bandwidth from h3 to h7 to 5 mbps", {"type": "limit_bandwidth", "src": "h3", "dst": "h7", "mbps": 5.0}),
    ("Set rate limit from h5 to h9 to 15 mbps", {"type": "limit_bandwidth", "src": "h5", "dst": "h9", "mbps": 15.0}),
    ("Limit bandwidth from clients to servers to 25 mbps", {"type": "limit_bandwidth", "src": "clients", "dst": "servers", "mbps": 25.0}),
    ("Restrict traffic from h6 to h8 to 8 mbps", {"type": "limit_bandwidth", "src": "h6", "dst": "h8", "mbps": 8.0}),
    ("Cap rate between h1 and h7 at 50 mbps", {"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": 50.0}),
    ("Limit bandwidth from iot to servers to 2 mbps", {"type": "limit_bandwidth", "src": "iot", "dst": "servers", "mbps": 2.0}),
    ("Throttle traffic from h9 to h10 to 12 mbps", {"type": "limit_bandwidth", "src": "h9", "dst": "h10", "mbps": 12.0}),
]


def matches_expected(got, expected):
    for key, val in expected.items():
        if got.get(key) != val:
            return False
    return True


def main():
    rows = []
    latencies = []
    per_type = {}

    for idx, (cmd, expected) in enumerate(TESTS, start=1):
        itype = expected["type"]
        per_type.setdefault(itype, {"total": 0, "exact_match": 0, "type_match": 0})
        per_type[itype]["total"] += 1

        t0 = time.perf_counter()
        got = None
        err = None
        exact_ok = False
        type_ok = False
        try:
            got = translate_intent(cmd)
            NetworkIntent.model_validate(got)
            type_ok = got.get("type") == itype
            exact_ok = matches_expected(got, expected)
        except Exception as exc:
            err = str(exc)
        ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(ms)

        per_type[itype]["type_match"] += int(type_ok)
        per_type[itype]["exact_match"] += int(exact_ok)
        rows.append({
            "index": idx,
            "command": cmd,
            "expected": expected,
            "got": got,
            "type_match": type_ok,
            "exact_match": exact_ok,
            "latency_ms": round(ms, 1),
            "error": err,
        })
        status = "PASS" if exact_ok else "FAIL"
        print(f"[{idx:02d}/50] {status} ({ms:6.1f} ms) | {cmd} -> {got or err}")

    total_exact = sum(v["exact_match"] for v in per_type.values())
    summary = {
        "total": len(TESTS),
        "exact_match": total_exact,
        "exact_accuracy_pct": round(100.0 * total_exact / len(TESTS), 1),
        "latency_mean_ms": round(st.mean(latencies), 1),
        "latency_std_ms": round(st.stdev(latencies), 1),
        "per_type": per_type,
    }
    print("\n=== 50-INTENT SUMMARY ===")
    print(json.dumps(summary, indent=2))

    with open("experiment_50_intents_results.json", "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "cases": rows}, f, indent=2)
    print("Saved experiment_50_intents_results.json")


if __name__ == "__main__":
    main()
