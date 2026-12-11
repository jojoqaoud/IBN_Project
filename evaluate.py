"""Experiment: "conflicts and unsafe intents caught".

Runs the labelled test set 5 times, reports detection rate per category,
false positives / false negatives, and validation time (mean +- std over runs).
Outputs: results.json, results.md, results.png
"""
import json
import statistics as st
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from testset import CASES, CATEGORIES
from topo import Network
from validator import Validator, classify

RUNS = 5
net = Network()


def run_once():
    rows = []
    for case in CASES:
        v = Validator(net, case["active"])
        t0 = time.perf_counter()
        result = v.validate(case["intent"])
        ms = (time.perf_counter() - t0) * 1000
        rows.append((case, classify(result), ms))
    return rows


runs = [run_once() for _ in range(RUNS)]

# Detection (deterministic, so identical across runs; checked on every run)
summary = {}
for cat in CATEGORIES:
    total = sum(1 for c in CASES if c["expected"] == cat)
    per_run_correct = [sum(1 for c, got, _ in r if c["expected"] == cat and got == cat) for r in runs]
    per_run_time = [st.mean(ms for c, _, ms in r if c["expected"] == cat) for r in runs]
    summary[cat] = {
        "total": total,
        "correct": min(per_run_correct),
        "detection_pct": 100 * min(per_run_correct) / total,
        "time_ms_mean": st.mean(per_run_time),
        "time_ms_std": st.stdev(per_run_time),
    }

last = runs[-1]
false_positives = [c["name"] for c, got, _ in last if c["expected"] == "valid" and got != "valid"]
false_negatives = [c["name"] for c, got, _ in last if c["expected"] != "valid" and got == "valid"]
misclassified = [(c["name"], c["expected"], got) for c, got, _ in last if got != c["expected"]]
all_times = [st.mean(ms for _, _, ms in r) for r in runs]

results = {
    "runs": RUNS,
    "cases": len(CASES),
    "per_category": summary,
    "false_positives": false_positives,
    "false_negatives": false_negatives,
    "misclassified": misclassified,
    "time_ms_mean_all": st.mean(all_times),
    "time_ms_std_all": st.stdev(all_times),
}
with open("results.json", "w") as f:
    json.dump(results, f, indent=2)

# Markdown table
lines = [
    f"| Category | Cases | Correct | Detection % | Time per intent (ms, mean ± std over {RUNS} runs) |",
    "|---|---|---|---|---|",
]
for cat in CATEGORIES:
    s = summary[cat]
    lines.append(
        f"| {cat} | {s['total']} | {s['correct']} | {s['detection_pct']:.1f} | "
        f"{s['time_ms_mean']:.3f} ± {s['time_ms_std']:.3f} |"
    )
lines.append(f"| **all** | {len(CASES)} | {len(CASES) - len(misclassified)} | "
             f"{100 * (len(CASES) - len(misclassified)) / len(CASES):.1f} | "
             f"{results['time_ms_mean_all']:.3f} ± {results['time_ms_std_all']:.3f} |")
lines += ["", f"False positives (valid intents rejected): {len(false_positives)}",
          f"False negatives (bad intents accepted): {len(false_negatives)}"]
table = "\n".join(lines)
with open("results.md", "w") as f:
    f.write(table + "\n")
print(table)

# Graph: one hue, direct value labels, light grid
INK, MUTED, BAR = "#2b2b2b", "#8a8a8a", "#2a6fb0"
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4), dpi=150)
for ax in (a1, a2):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(MUTED)
    ax.tick_params(colors=INK)
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)

det = [summary[c]["detection_pct"] for c in CATEGORIES]
bars = a1.bar(CATEGORIES, det, color=BAR, width=0.55)
a1.set_ylim(0, 115)
a1.set_ylabel("Detection rate (%)", color=INK)
a1.set_title("Correctly classified intents", color=INK, loc="left", fontsize=11)
for b, c in zip(bars, CATEGORIES):
    a1.text(b.get_x() + b.get_width() / 2, b.get_height() + 2,
            f"{summary[c]['correct']}/{summary[c]['total']}", ha="center", color=INK, fontsize=9)

means = [summary[c]["time_ms_mean"] for c in CATEGORIES]
errs = [summary[c]["time_ms_std"] for c in CATEGORIES]
a2.bar(CATEGORIES, means, yerr=errs, color=BAR, width=0.55, capsize=4, ecolor=INK)
a2.set_ylabel("Validation time (ms)", color=INK)
a2.set_title(f"Time per intent (mean ± std, {RUNS} runs)", color=INK, loc="left", fontsize=11)
fig.tight_layout()
fig.savefig("results.png")
print("saved results.json, results.md, results.png")
