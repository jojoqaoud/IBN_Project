"""Compare two LLM models and two prompt styles on intent translation accuracy & latency."""
import json
import os
import statistics as st
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from M1_intent_schema import NetworkIntent

TEST_CASES = [
    ("block traffic from h4 to h8", "block"),
    ("deny packets between h1 and h3", "block"),
    ("allow traffic from h5 to h9", "allow"),
    ("permit communication from h2 to h7", "allow"),
    ("isolate h6", "isolate"),
    ("quarantine host h4", "isolate"),
    ("route traffic from h1 to h8 through s7", "route_via"),
    ("send traffic from h2 to h10 via switch s4", "route_via"),
    ("limit bandwidth between h2 and h10 to 10 mbps", "limit_bandwidth"),
    ("cap rate from h1 to h7 at 5 mbps", "limit_bandwidth"),
]

MODELS = ["openai/gpt-oss-20b", "llama-3.3-70b-versatile"]

PROMPTS = {
    "zero_shot_minimal": (
        "Convert the network command into JSON with fields from "
        "[type, src, dst, target, via, mbps, explicit]. "
        "Types: block, allow, isolate, route_via, limit_bandwidth. "
        "Return JSON only.\nCommand: {cmd}"
    ),
    "structured_rules": (
        "You are an SDN intent translator. Return ONE valid JSON object only (no markdown).\n"
        "Types: block, allow, isolate, route_via, limit_bandwidth.\n"
        "Fields: type, src, dst, target, via, mbps, explicit.\n"
        "- block/allow: type, src, dst\n"
        "- isolate: type, target\n"
        "- route_via: type, src, dst, via\n"
        "- limit_bandwidth: type, src, dst, mbps (positive number)\n"
        "Command: {cmd}"
    ),
}


def extract_json(raw):
    text = (raw or "").strip()
    if text.startswith("```"):
        lines = [ln for ln in text.splitlines() if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    return json.loads(text)


def main():
    load_dotenv(Path(__file__).resolve().parent / ".env")
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY not found in .env or environment")

    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    results = []

    for model in MODELS:
        for prompt_name, template in PROMPTS.items():
            latencies = []
            schema_ok = 0
            type_ok = 0
            for cmd, expected_type in TEST_CASES:
                t0 = time.perf_counter()
                ok_schema = False
                ok_type = False
                try:
                    resp = client.chat.completions.create(
                        model=model,
                        messages=[{"role": "user", "content": template.format(cmd=cmd)}],
                        max_completion_tokens=300,
                    )
                    parsed = extract_json(resp.choices[0].message.content)
                    validated = NetworkIntent.model_validate(parsed)
                    ok_schema = True
                    ok_type = validated.type == expected_type
                except Exception:
                    pass
                ms = (time.perf_counter() - t0) * 1000.0
                latencies.append(ms)
                schema_ok += int(ok_schema)
                type_ok += int(ok_type)

            row = {
                "model": model,
                "prompt": prompt_name,
                "cases": len(TEST_CASES),
                "schema_valid_pct": round(100.0 * schema_ok / len(TEST_CASES), 1),
                "type_accuracy_pct": round(100.0 * type_ok / len(TEST_CASES), 1),
                "latency_mean_ms": round(st.mean(latencies), 1),
                "latency_std_ms": round(st.stdev(latencies), 1),
            }
            results.append(row)
            print(
                f"{model:24s} | {prompt_name:17s} | "
                f"acc={row['type_accuracy_pct']:5.1f}% | "
                f"schema={row['schema_valid_pct']:5.1f}% | "
                f"lat={row['latency_mean_ms']} +- {row['latency_std_ms']} ms"
            )

    with open("experiment_llm_comparison.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("\nSaved experiment_llm_comparison.json")


if __name__ == "__main__":
    main()
