# Intent-Based Networking (IBN) with a Large Language Model — Track 4

An end-to-end **Intent-Based Networking (IBN)** system built on **Mininet**, **Open vSwitch (OpenFlow 1.3)**, **Ryu SDN Controller**, **Flask**, and a **Groq-hosted Large Language Model (LLM)**. Administrators express network policies in plain natural language, and the system translates, validates, compiles, enforces, verifies, and (when needed) automatically rolls back OpenFlow rules on a **10-switch, 10-host** Software-Defined Network.

---

## 1. System Architecture

```
Plain-Language Command
        │
        ▼
[1] LLM Intent Translator (M1_translator.py, M1_intent_schema.py)
        │  Structured JSON (block | allow | isolate | route_via | limit_bandwidth)
        ▼
[2] Intent Validator & Safety (api.py, validator.py, conflicts.py, safety.py)
        │  Schema, entity, conflict & safety checks (port 5001)
        ▼
[3] Network Compiler & Flow Rules (Network Compiler and Flow Rules/, Ryu :8080)
        │  Shortest-path / constrained routing, OpenFlow 1.3 rules & meters
        ▼
[4] Verifier, Statistics & Rollback (Verifier and Testing Module/)
        │  Ping / iperf / path-inference probes + cookie-verified rollback
        ▼
[5] Unified Orchestrator & REST Backend (backend.py :8000, start_all.sh)
```

### Supported Intent Types
| Intent Type | Required Fields | Behavior |
|---|---|---|
| `block` | `src`, `dst` | Drops IPv4 traffic bidirectionally between `src` and `dst`. |
| `allow` | `src`, `dst` | Installs bidirectional forwarding rules along the shortest path. |
| `isolate` | `target` | Blocks all traffic between `target` and all other hosts in the network. |
| `route_via` | `src`, `dst`, `via` | Steers traffic along a loop-free shortest path traversing switch `via`. |
| `limit_bandwidth` | `src`, `dst`, `mbps` | Enforces OpenFlow 1.3 meters capping throughput to `mbps` Mbps. |

---

## 2. Track 4 Topology & Host Groups

Defined in [`topology.json`](topology.json) and [`groups.json`](groups.json):
- **Switches (`10`)**: `s1`–`s10` arranged in a **2×5 grid** (`13` bidirectional switch-to-switch links using `TCLink(bw=100, delay="2ms")`).
- **Hosts (`10`)**: `h1`–`h10` (`10.0.0.1/24` – `10.0.0.10/24`, MACs `00:00:00:00:00:01` – `00:00:00:00:00:0a`):
  - **`clients`**: `h1, h2, h3, h4, h5, h6` (connected to `s1, s2, s3, s6, s7, s8`)
  - **`servers`**: `h7, h8` (connected to `s5, s10`, protected by safety rules unless `explicit=true`)
  - **`iot`**: `h9, h10` (connected to `s4, s9`)

Group-level intents (e.g., `block iot from servers`) are validated at group level and expanded end-to-end across host pairs by [`backend.py`](backend.py).

---

## 3. Common Core (C1–C5)

| Requirement | Implementation |
|---|---|
| **C1 — OpenFlow Handshake & Capture** | OpenFlow 1.3 (`port 6653`) verified via Wireshark (`OFPT_HELLO`, `OFPT_FEATURES_REQUEST/REPLY`, `OFPT_PORT_STATUS`, `OFPT_FLOW_MOD`). |
| **C2 — Topology Discovery & Shortest Path** | LLDP link discovery in `topology_controller.py` + Dijkstra shortest-path computation in `NetworkGraph`. |
| **C3 — Loop-Free ARP / Flooding** | Spanning-tree flood ports (`_flood_ports`) in `topology_controller.py`; `net.pingAll()` achieves **0% packet loss** on the looped 2×5 grid. |
| **C4 — Link Utilization Monitoring** | `StatsCollector.measure_link_utilization()` computes $\frac{\Delta \text{bytes} \times 8}{\Delta t \times C}$ via `/stats/port/{dpid}` and matches `iperf3` within **7.88% error** (`< 10%`). |
| **C5 — REST API Endpoints** | `backend.py` exposes `/health`, `/topology`, `/links`, `/utilization`, `/intents`, `/command`, `/explain`, and `DELETE /intents/{id}`. |

---

## 4. Repository Layout

```text
.
├── start_all.sh                          # Launches Ryu (:8080), Validator (:5001), and Backend (:8000)
├── backend.py                            # Mininet Track 4 10-switch stack, REST API, group expansion & bonus features
├── topology.json                         # 10-switch 2x5 grid specification (bw=100, delay=2ms)
├── groups.json                           # Host groups (clients, servers, iot)
├── M1_translator.py                      # LLM-based natural-language-to-JSON translator (Groq API)
├── M1_intent_schema.py                   # Pydantic schema for canonical intents
├── api.py / validator.py / conflicts.py / safety.py  # Intent Validator & Safety service (port 5001)
├── Network Compiler and Flow Rules/      # Ryu TopologyController + OpenFlow 1.3 compilers & unit tests
├── Verifier and Testing Module/          # Ping/iperf probes, StatsCollector, RollbackManager, Pipeline & tests
├── experiment_50_intents.py              # 50-command translation accuracy evaluation
├── experiment_llm_compare.py             # LLM model & prompt comparison
├── experiment_10switch_e2e.py            # 5-run end-to-end 10-switch live evaluation
├── experiment_baseline_compare.py        # 5-run Baseline (no validator/verifier) vs Full IBN comparison
├── verify_c4_utilization.py              # Common Core C4 verification against iperf3
└── generate_charts.py                    # Generates summary PNG charts from experiment JSON outputs
```

---

## 5. Quick Start (Ubuntu)

1. **Configure Groq API key** (stored in `.env` so it works under `sudo`):
   ```bash
   echo 'GROQ_API_KEY=your_groq_api_key_here' > .env
   ```

2. **Start the full stack** (Ryu + Validator + 10-switch Mininet Backend):
   ```bash
   chmod +x start_all.sh
   bash start_all.sh
   ```
   Wait until the terminal prints `pingAll loss: 0.0%` and `Backend ready on port 8000`.

3. **Test via REST API** (in a second terminal):
   ```bash
   curl http://127.0.0.1:8000/health
   curl http://127.0.0.1:8000/topology
   curl -X POST http://127.0.0.1:8000/command -H "Content-Type: application/json" \
        -d '{"text": "route traffic from h1 to h8 through s7"}'
   curl -X DELETE http://127.0.0.1:8000/intents/1
   ```

### Bonus Features
- **Ambiguity Clarification (`NEEDS_CLARIFICATION`)**: Incomplete commands (e.g., `"block traffic from h1"`) return a bilingual (EN/AR) clarifying question instead of failing.
- **Bilingual Network Explanation (`EXPLAINED` / `GET /explain?lang=ar|en`)**: Summarizes live switch/host counts, active intents, and Ryu flow/packet statistics in English or Arabic.

---

## 6. Running Tests & Experiments

### Unit Tests
```bash
rm -f "Network Compiler and Flow Rules/state/flow_tracking.json"
PYTHONPATH="Network Compiler and Flow Rules" python3 -B -m pytest "Network Compiler and Flow Rules/tests" -p no:cacheprovider -v
PYTHONPATH="Verifier and Testing Module" python3 -B -m pytest "Verifier and Testing Module" -p no:cacheprovider -v
```
- **Compiler Suite**: `26 passed`
- **Verifier & Testing Suite**: `66 passed`

### Live Experimental Results (10 Switches, 10 Hosts, 5 Runs)
| Evaluation | Measured Result |
|---|---|
| **50-Intent Translation (`experiment_50_intents_results.json`)** | **50/50 (100.0%)** exact JSON match (`1975.8 ± 1555.1 ms`) |
| **Prompt Comparison (`openai/gpt-oss-20b`)** | `structured_rules`: **100.0%** vs `zero_shot_minimal`: **80.0%** |
| **Validator 5-Run Evaluation (`results.json`)** | **38/38 (100.0%)** (`0.104 ± 0.022 ms` mean validation time) |
| **10-Switch E2E Accuracy (`experiment_10switch_results.json`)** | **30/30 (100.0%)** across `block`, `allow`, `isolate`, `limit_bandwidth`, `route_via_s7`, and `unsafe_server` (`5` runs each) |
| **Baseline vs Full IBN (`experiment_baseline_results.json`)** | Baseline catches **0.0%** of unsafe/conflicting intents; Full IBN catches **100.0%** |
| **C4 Link Utilization vs `iperf3` (`experiment_c4_utilization.json`)** | `98.324 Mbps` (`iperf3`) vs `90.576 Mbps` (Ryu, `90.576%` util on `100 Mbps` link) — **7.88% error** (`< 10%`) |
