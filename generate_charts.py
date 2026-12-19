"""Generate PNG charts from the experiment JSON outputs."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def chart_10switch():
    p = Path("experiment_10switch_results.json")
    if not p.exists():
        return
    data = json.loads(p.read_text(encoding="utf-8"))["summary"]
    names = list(data.keys())
    means = [data[n]["e2e_mean_ms"] for n in names]
    stds = [data[n]["e2e_std_ms"] for n in names]

    plt.figure(figsize=(8, 4.5))
    plt.bar(names, means, yerr=stds, capsize=5, color="#2b6cb0")
    plt.ylabel("End-to-End Latency (ms)")
    plt.title("Track 4 (10 Switches, 10 Hosts): End-to-End Time (Mean ± Std, n=5)")
    plt.xticks(rotation=20, ha="right")
    plt.tight_layout()
    plt.savefig("chart_e2e_latency.png", dpi=150)
    plt.close()
    print("Saved chart_e2e_latency.png")


def chart_llm():
    p = Path("experiment_llm_comparison.json")
    if not p.exists():
        return
    rows = json.loads(p.read_text(encoding="utf-8"))
    labels = [f"{r['model'].split('/')[-1]}\n({r['prompt']})" for r in rows]
    acc = [r["type_accuracy_pct"] for r in rows]

    plt.figure(figsize=(8, 4.5))
    plt.bar(labels, acc, color="#2f855a")
    plt.ylim(0, 110)
    plt.ylabel("Translation Accuracy (%)")
    plt.title("LLM Model & Prompt Comparison")
    plt.tight_layout()
    plt.savefig("chart_llm_compare.png", dpi=150)
    plt.close()
    print("Saved chart_llm_compare.png")


def chart_50_intents():
    p = Path("experiment_50_intents_results.json")
    if not p.exists():
        return
    per_type = json.loads(p.read_text(encoding="utf-8"))["summary"]["per_type"]
    types = list(per_type.keys())
    accs = [100.0 * per_type[t]["exact_match"] / per_type[t]["total"] for t in types]

    plt.figure(figsize=(7.5, 4.2))
    plt.bar(types, accs, color="#6b46c1")
    plt.ylim(0, 110)
    plt.ylabel("Exact JSON Match Accuracy (%)")
    plt.title("50-Intent Translation Accuracy by Intent Type")
    plt.tight_layout()
    plt.savefig("chart_50_intents.png", dpi=150)
    plt.close()
    print("Saved chart_50_intents.png")


def chart_baseline():
    p = Path("experiment_baseline_results.json")
    if not p.exists():
        return
    summary = json.loads(p.read_text(encoding="utf-8"))["summary"]
    cats = ["unsafe_server", "conflict_pair"]
    base_vals = [summary["baseline_no_val_ver"][c]["caught_pct"] for c in cats]
    full_vals = [summary["full_ibn"][c]["caught_pct"] for c in cats]

    x = range(len(cats))
    w = 0.35
    plt.figure(figsize=(7, 4.2))
    plt.bar([i - w / 2 for i in x], base_vals, width=w, label="Baseline (No Validator/Verifier)", color="#c53030")
    plt.bar([i + w / 2 for i in x], full_vals, width=w, label="Full IBN System", color="#2f855a")
    plt.xticks(list(x), ["Unsafe Server", "Conflicting Pair"])
    plt.ylim(0, 128)
    plt.ylabel("Safety / Conflict Detection (%)")
    plt.title("Baseline vs Full IBN Protection")
    plt.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig("chart_baseline.png", dpi=150)
    plt.close()
    print("Saved chart_baseline.png")


def main():
    chart_10switch()
    chart_llm()
    chart_50_intents()
    chart_baseline()


if __name__ == "__main__":
    main()
