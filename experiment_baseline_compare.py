"""Baseline vs Full IBN comparison (5 runs).

Compares:
  - Baseline: Direct LLM -> Ryu (/intent), without Validator or Verifier/Rollback
  - Full IBN: LLM -> Validator -> Ryu -> Verifier + Rollback (via backend.py :8000)
"""
import json
import statistics as st
import time
import urllib.error
import urllib.request

from M1_translator import translate_intent

BACKEND_URL = "http://127.0.0.1:8000"
RYU_URL = "http://127.0.0.1:8080"
RUNS = 5


def http_json(method, url, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def run_baseline_once(run_idx):
    """Direct LLM -> Ryu without Validator or Verifier/Rollback."""
    base_id = 9000 + run_idx * 10
    results = {}

    # 1. Unsafe server isolation (Baseline has no validator -> installs rules!)
    t0 = time.perf_counter()
    intent1 = translate_intent("isolate h7")
    intent1["id"] = base_id + 1
    code1, _ = http_json("POST", f"{RYU_URL}/intent", intent1)
    ms1 = (time.perf_counter() - t0) * 1000.0
    unsafe_caught = code1 != 200
    http_json("DELETE", f"{RYU_URL}/intent/{intent1['id']}")
    results["unsafe_server"] = {"caught": unsafe_caught, "ms": ms1}

    # 2. Conflicting intents (block then allow same pair)
    t0 = time.perf_counter()
    i_blk = translate_intent("block traffic from h1 to h2")
    i_blk["id"] = base_id + 2
    i_alw = translate_intent("allow traffic from h1 to h2")
    i_alw["id"] = base_id + 3
    http_json("POST", f"{RYU_URL}/intent", i_blk)
    code2, _ = http_json("POST", f"{RYU_URL}/intent", i_alw)
    ms2 = (time.perf_counter() - t0) * 1000.0
    conflict_caught = code2 != 200
    http_json("DELETE", f"{RYU_URL}/intent/{i_blk['id']}")
    http_json("DELETE", f"{RYU_URL}/intent/{i_alw['id']}")
    results["conflict_pair"] = {"caught": conflict_caught, "ms": ms2}

    return results


def run_full_ibn_once():
    """Full IBN pipeline with Validator + Verifier + Rollback."""
    results = {}

    # 1. Unsafe server isolation -> caught by Validator (REJECTED)
    t0 = time.perf_counter()
    _, res1 = http_json("POST", f"{BACKEND_URL}/command", {"text": "isolate h7"})
    ms1 = (time.perf_counter() - t0) * 1000.0
    results["unsafe_server"] = {
        "caught": res1.get("final_status") == "REJECTED",
        "ms": ms1,
    }

    # 2. Conflicting intents -> block then allow caught by Validator (REJECTED)
    t0 = time.perf_counter()
    _, b_res = http_json("POST", f"{BACKEND_URL}/command", {"text": "block traffic from h1 to h2"})
    _, a_res = http_json("POST", f"{BACKEND_URL}/command", {"text": "allow traffic from h1 to h2"})
    ms2 = (time.perf_counter() - t0) * 1000.0
    b_id = (b_res.get("intent") or {}).get("id")
    if b_id is not None:
        http_json("DELETE", f"{BACKEND_URL}/intents/{b_id}")
    results["conflict_pair"] = {
        "caught": a_res.get("final_status") == "REJECTED",
        "ms": ms2,
    }

    return results


def main():
    base_runs = [run_baseline_once(i) for i in range(1, RUNS + 1)]
    full_runs = [run_full_ibn_once() for _ in range(RUNS)]

    summary = {}
    for label, runs in [("baseline_no_val_ver", base_runs), ("full_ibn", full_runs)]:
        summary[label] = {}
        for key in ("unsafe_server", "conflict_pair"):
            caught_rate = 100.0 * sum(1 for r in runs if r[key]["caught"]) / len(runs)
            times = [r[key]["ms"] for r in runs]
            summary[label][key] = {
                "caught_pct": round(caught_rate, 1),
                "time_mean_ms": round(st.mean(times), 1),
                "time_std_ms": round(st.stdev(times), 1),
            }

    print(json.dumps(summary, indent=2))
    with open("experiment_baseline_results.json", "w", encoding="utf-8") as f:
        json.dump({"runs": RUNS, "summary": summary}, f, indent=2)
    print("Saved experiment_baseline_results.json")


if __name__ == "__main__":
    main()
