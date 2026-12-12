# Member 4 – Verifier & Testing

## 1. Overview

This module verifies whether network intents have been successfully enforced, collects OpenFlow/Ryu network statistics, executes rollback when verification fails, and runs evaluation experiments.

It is part of the **Intent-Based Networking with a Large Language Model (LLM)** project.

## 2. Responsibilities

Member 4 is responsible for:

- Verifying network intent execution results automatically.
- Testing connectivity and host isolation using Ping.
- Measuring network bandwidth using `iperf`.
- Collecting switch, flow, and port statistics from Ryu (`ofctl_rest`).
- Inferring active forwarding paths for `route_via` verification.
- Detecting execution and verification failures.
- Capturing pre-intent OpenFlow snapshots and executing rollback on failure.
- Running unit/integration tests, offline dry-run checks, and live Mininet + Ryu experiments.

## 3. Supported Intent Types

| Intent Type | Expected Behavior |
| --- | --- |
| `"block"` | Communication between two hosts should fail. |
| `"allow"` | Communication between two hosts should succeed. |
| `"isolate"` | The target host should not communicate with tested peer hosts. |
| `"route_via"` | Traffic must reach the destination and traverse the required switch. |
| `"limit_bandwidth"` | Measured bandwidth must be `> 0` and respect the configured limit and tolerance. |

## 4. Intent JSON Structure

The module follows the agreed project intent schema:

| Field | Type | Description |
| --- | --- | --- |
| `"id"` | Integer | Unique intent identifier. |
| `"type"` | String | Requested network operation. |
| `"src"` | String | Source host. |
| `"dst"` | String | Destination host. |
| `"target"` | String | Target host for isolation. |
| `"via"` | String | Required switch for routing. |
| `"mbps"` | Number | Requested bandwidth limit. |
| `"explicit"` | Boolean | Indicates whether a value was explicitly specified. |
| `"hosts"` | List (optional) | Explicit peer host list for `"isolate"`. |
| `"min_mbps"` | Number (optional) | Minimum acceptable bandwidth for `"limit_bandwidth"`. |

Supported types: `"block"`, `"allow"`, `"isolate"`, `"route_via"`, `"limit_bandwidth"`.

## 5. Project Structure

| File | Description |
| --- | --- |
| `verifier.py` | Main verification logic for supported intent types. |
| `ping_tester.py` | Tests connectivity and host isolation between Mininet hosts using Ping. |
| `iperf_tester.py` | Measures network bandwidth between Mininet hosts using `iperf`. |
| `stats_collector.py` | Queries Ryu `ofctl_rest` for switch/flow/port stats, infers active paths, and restores flow snapshots. |
| `rollback_manager.py` | Evaluates verification results, captures snapshots, executes rollback, and tracks rollback metrics. |
| `verification_pipeline.py` | Automates post-intent probing, verification, rollback execution, and recovery confirmation. |
| `experiment_runner.py` | Runs live Mininet + Ryu scenarios, offline dry-run checks, and exports JSON/CSV metrics. |
| `pytest.ini` | Configures `pytest` to collect `test_*.py` suites and skip standalone `real_*_test.py` Mininet scripts. |
| `test_*.py` | 10 automated unit and integration test files (58 tests total). |
| `real_ping_test.py` | Live Mininet Ping experiment. |
| `real_iperf_test.py` | Live Mininet `iperf` experiment (OpenFlow 1.3). |
| `real_isolation_test.py` | Live Mininet isolation failure-detection experiment. |
| `real_end_to_end_experiment.py` | Live Mininet (`DiamondTopo`) + Ryu end-to-end verification, stats, and rollback experiment. |

## 6. Main Components

### 6.1 Verifier (`verifier.py`)

Evaluates whether observed network behavior matches the requested intent:

- Ping-based verification for `"block"` and `"allow"`.
- Connectivity-based verification for `"isolate"`.
- Actual path verification for `"route_via"`.
- Bandwidth verification for `"limit_bandwidth"`.

Initialized via `Verifier(bandwidth_tolerance=0.10, min_bandwidth_ratio=0.0)` (default 10% tolerance, strictly rejecting `0 Mbps` dead links).

Returns a structured dictionary with: `"status"` (`PASS`, `FAIL`, or `ERROR`), `"test_type"`, `"expected_result"`, `"actual_result"`, `"failure_reason"`, `"intent_id"`, and `"intent_type"`.

### 6.2 Ping Tester (`ping_tester.py`)

Initialized via `PingTester(count=4, timeout=2)`:

- `test_ping(net, source, destination)` — tests reachability between two hosts and returns structured status, `"ping_success"`, and command output.
- `test_isolation(net, target, peer_hosts=None, bidirectional=False)` — discovers peer hosts in `net.hosts` (excluding `target`) and returns `"ping_results"` formatted for `Verifier.verify_isolation`.

### 6.3 iperf Tester (`iperf_tester.py`)

Initialized via `IperfTester(duration=5, startup_delay=0.5)`:

1. Starts `iperf -s` on the destination host.
2. Waits `startup_delay` seconds for the socket to bind.
3. Runs `iperf -c <dst_ip> -t <duration>` on the source host.
4. Parses `Kbits/sec`, `Mbits/sec`, or `Gbits/sec` into `"measured_mbps"`.
5. Safely terminates (or force-kills on timeout) the server process.

### 6.4 Rollback Manager (`rollback_manager.py`)

| Verification Status | Rollback Decision |
| --- | --- |
| `PASS` | `NO_ROLLBACK` |
| `FAIL` | `ROLLBACK_REQUIRED` |
| `ERROR` | `ROLLBACK_REQUIRED` |

Capabilities:

- `process_verification(verification_result)` — returns `NO_ROLLBACK`, `ROLLBACK_REQUIRED`, or `ERROR`.
- `capture_snapshot(intent_id=None, flows=None, metadata=None)` — stores pre-intent flow tables (via `StatsCollector` if configured).
- `execute_rollback(intent_id=None, rollback_handler=None, snapshot=None)` — restores state via Member 3's `rollback_handler`, `DELETE /intent/{id}` (`create_http_delete_handler` / `compiler_base_url`), or `StatsCollector.restore_flow_snapshot()` and measures `rollback_time_ms` (plus `deletion_verified` when verifying cookie removal).
- `handle_verification_and_rollback(...)` — evaluates verification, executes rollback on failure/error, and optionally runs `post_rollback_verifier`.
- `get_rollback_metrics()` — aggregates rollback count, success rate, and min/avg/max latency.

### 6.5 Stats Collector (`stats_collector.py`)

`StatsCollector(base_url="http://127.0.0.1:8080", timeout=3.0, request_fn=None)` queries Ryu `ofctl_rest` using Python's standard library (plus injectable `request_fn` for unit testing):

- `get_switches()`, `get_flow_stats(dpid)`, `get_all_flow_stats()`, `get_port_stats(dpid)`, `get_all_port_stats()`, `get_aggregate_flow_stats(dpid)`, `get_meter_stats(dpid)`, `get_meter_config(dpid)`, and `verify_cookies_removed(removed_rules)`.
- `summarize_network_stats()` — aggregates switches, flow counts, packet/byte counters, rx/tx packets, drops, and errors.
- `infer_active_path(before_flows, after_flows, src_ip=None, dst_ip=None)` — detects switches whose forwarding flow `packet_count` increased during a test (excluding `DROP` rules, `OUTPUT:CONTROLLER` table-miss rules, and unrelated IP matches).
- `add_flow()`, `delete_flow()`, `clear_flows(dpid)`, and `restore_flow_snapshot(snapshot)` (pre-converts and validates all snapshot flows across all switches before clearing any switch table, so a conversion error leaves existing flows untouched).

### 6.6 Verification Pipeline (`verification_pipeline.py`)

```python
summary = pipeline.verify_and_recover(
    intent=intent,
    net=net,
    execution_report=execution_report,
    pre_snapshot=pre_snapshot,
    rollback_handler=rollback_handler,
    post_rollback_verifier=post_rollback_verifier,
)
```

Automatically runs missing Mininet/Ryu probes (`ping`, `isolation`, `route_via` flow-delta path inference + reachability check, or `iperf`), verifies the result via `Verifier`, triggers `RollbackManager` on `FAIL`/`ERROR`, verifies recovery if provided, and records `verification_time_ms`.

### 6.7 Experiment Runner (`experiment_runner.py`)

- `run_live_scenarios(net, scenarios, stats_collector=None, rollback_handler=None)` — runs live Mininet + Ryu verification and rollback scenarios.
- `run_simulated_experiments(rollback_trials=20)` — offline dry-run harness using mocked hosts and mocked Ryu calls.
- `export_json(report, output_path)`, `export_csv(report, output_path)`, and `format_summary(report)`.

## 7. Verification Logic

- **Block:** `"ping_success = false"` → `PASS`; `"ping_success = true"` → `FAIL`.
- **Allow:** `"ping_success = true"` → `PASS`; `"ping_success = false"` → `FAIL`.
- **Isolate:** all tested peer connections fail → `PASS`; any connection succeeds → `FAIL`; empty/invalid → `ERROR`.
- **Route Via:** connectivity succeeds (`ping_success = true`) AND `intent["via"] in actual_path` → `PASS`; connectivity fails or switch missing → `FAIL`; missing/invalid path → `ERROR`.
- **Limit Bandwidth:** `0 < measured_mbps <= expected_mbps * (1 + bandwidth_tolerance)` (and `>= min_mbps` if provided) → `PASS`. A dead link measuring `0 Mbps` returns `FAIL`.

## 8. Integration Interface

`Verifier.verify_intent(intent, test_result)` and `VerificationPipeline.verify_and_recover(...)` accept the canonical intent dict and an optional compiler `execution_report` dict:

| Intent Type | Expected Fields in `test_result` / `execution_report` |
| --- | --- |
| `"block"` / `"allow"` | `"execution_status"` (optional), `"ping_success"` (auto-probed if `net` supplied) |
| `"isolate"` | `"execution_status"` (optional), `"ping_results"` (auto-probed via `test_isolation` if `net` supplied) |
| `"route_via"` | `"execution_status"` (optional), `"actual_path"` (inferred via `StatsCollector` if `net` supplied) |
| `"limit_bandwidth"` | `"execution_status"` (optional), `"measured_mbps"` (auto-probed via `IperfTester` if `net` supplied) |

### 8.1 Contract with Member 3 (Compiler)

For Member 3 (Compiler) integration, follow these four requirements:

1. **Call order when applying any intent:**
```python
snap = pipeline.capture_pre_intent_state(intent_id=intent["id"])   # 1. before any rule is installed
report = compiler.apply(intent)                                    # 2. Member 3 installs rules
summary = pipeline.verify_and_recover(                             # 3. Member 4 probes, verifies & rolls back
    intent,
    net=net,
    execution_report=report,
    pre_snapshot=snap,
    rollback_handler=handler,
)
```

2. **`execution_report` returned by Member 3:**
   - Must include `"execution_status": "SUCCESS" | "FAILED" | "ERROR"`. Any `"FAILED"` or `"ERROR"` skips network probing and triggers rollback immediately.
   - Pre-collected measurements (`ping_success`, `ping_results`, `actual_path`, `measured_mbps`) may optionally be included; if omitted, `VerificationPipeline` measures them automatically from Mininet and Ryu.

3. **`rollback_handler(intent_id, snapshot) -> dict`:**
   - Expected return format: `{"success": bool, "restored_switches": [...], "restored_flows_count": int, "reason": str}`.
   - **Required** whenever installed rules use `METER`, `SET_FIELD`, or OVS queues, and must delete any meters/queues it created (default REST snapshot restore cannot recreate external meters/queues).

4. **Topology, Ryu, and OpenFlow requirements:**
   - **Naming:** hosts `h1..hN`, switches `s1..sN`, with `dpid == switch number`.
   - **Intent fields:** `id`, `type` (`block` | `allow` | `isolate` | `route_via` | `limit_bandwidth`), `src`, `dst`, `target`, `via`, `mbps`, `hosts` (optional peer list for `isolate`), `min_mbps` (optional lower bound for `limit_bandwidth`).
   - **Ryu:** start `ryu.app.ofctl_rest` alongside Member 3's Ryu app (OpenFlow 1.3, REST API on port `8080`).
   - **OpenFlow rules:** represent `DROP` with an empty action list (`actions=[]`); match IPs using `ipv4_src`/`ipv4_dst` (or `nw_src`/`nw_dst`); ensure rules do not expire during verification (`idle_timeout=0`); and preserve the table-miss entry.
   - **Multi-path `route_via` testing:** use a multi-path topology (such as `DiamondTopo` in `real_end_to_end_experiment.py`) so steering via the requested switch is genuinely tested rather than forced by a single-path linear topology.

## 9. Rollback Workflow

1. `VerificationPipeline.capture_pre_intent_state()` snapshots OpenFlow flow tables before rules are applied.
2. The Compiler applies the requested network rules.
3. `VerificationPipeline.verify_and_recover()` runs automated Ping, `iperf`, or flow-path probes and passes results to `Verifier`.
4. If verification passes (`PASS`), `RollbackManager` returns `NO_ROLLBACK`.
5. If verification fails (`FAIL` or `ERROR`), `RollbackManager` executes rollback via Member 3's `rollback_handler` or `StatsCollector.restore_flow_snapshot()`, measuring `rollback_time_ms`.
6. If `post_rollback_verifier` is provided, the pipeline confirms whether network recovery succeeded.

## 10. Environment Setup

From the module directory, activate your Python virtual environment (e.g., `val_env`):

```bash
source ~/IBN_Project/val_env/bin/activate
```

Tools used: Python 3, `pytest`, Mininet (Linux), Open vSwitch (Linux), `iperf` (Linux), Ryu Controller (`simple_switch_13` / `simple_switch_stp_13` + `ofctl_rest`).

## 11. Running the Test Suite

Run the complete unit and integration test suite from the module directory:

```bash
python3 -B -m pytest -p no:cacheprovider -v
```

(`pytest.ini` limits discovery to `test_*.py` so standalone `real_*_test.py` Mininet scripts are excluded.)

| Test File | Tests Passed |
| --- | --- |
| `test_verifier.py` | 24 |
| `test_ping_tester.py` | 4 |
| `test_iperf_tester.py` | 5 |
| `test_routing_integration.py` | 3 |
| `test_bandwidth_integration.py` | 3 |
| `test_rollback_manager.py` | 5 |
| `test_stats_collector.py` | 7 |
| `test_rollback_execution.py` | 6 |
| `test_verification_pipeline.py` | 8 |
| `test_experiment_runner.py` | 1 |
| **Total** | **66** |

## 12. Experiments

### 12.1 Offline Dry-Run Harness (Windows or Linux)

Uses mocked hosts and mocked Ryu calls for offline software validation (not a substitute for live Mininet/Ryu results):

```bash
python3 experiment_runner.py
```

### 12.2 Starting Ryu (for Live Mininet Experiments on Linux)

Run `sudo mn -c` **before** starting Ryu (because `mn -c` terminates `ryu-manager`), then start Ryu with `ofctl_rest` in a separate terminal (use `simple_switch_stp_13` for the 4-switch `DiamondTopo` in `real_end_to_end_experiment.py`):

```bash
sudo mn -c
source ~/IBN_Project/ryu_env/bin/activate
ryu-manager ryu.app.simple_switch_stp_13 ryu.app.ofctl_rest
```

### 12.3 Live Mininet Tests (from the module directory)

```bash
sudo env PYTHONPATH="$PWD" /usr/bin/python3 real_ping_test.py
sudo env PYTHONPATH="$PWD" /usr/bin/python3 real_iperf_test.py
sudo env PYTHONPATH="$PWD" /usr/bin/python3 real_isolation_test.py
sudo env PYTHONPATH="$PWD" /usr/bin/python3 real_end_to_end_experiment.py
```

Observed live run on Ubuntu Mininet + Ryu (`DiamondTopo`, `simple_switch_stp_13` + `ofctl_rest`):
- **58/58** automated tests passed (`0.79 s`).
- **5/5 (100.0%)** live scenario expectations matched (`3 PASS / 2 FAIL`):
  - `live_allow_h1_h2` → `PASS` (`3044.238 ms`)
  - `live_route_via_s2_on_diamond` → `PASS` (`3185.012 ms`)
  - `live_route_via_s3_on_diamond` → `FAIL` → `ROLLED_BACK` (`3354.704 ms`, rollback `156.881 ms`)
  - `live_isolate_h1_without_rules_triggers_rollback` → `FAIL` → `ROLLED_BACK` (`7197.488 ms`, rollback `127.668 ms`, `recovery_verified = true`)
  - `live_bandwidth_check_h1_h2` → `PASS` (`11099.888 ms`)
- **2/2 (100.0%)** live OpenFlow snapshot rollbacks executed via Ryu REST (mean rollback latency `142.274 ms`).

## 13. Current Integration Status

Member 4's modules are implemented, tested across **66 automated tests**, and verified live on Mininet + Ryu (`DiamondTopo`) for probing, path discrimination (`s2` vs `s3`), statistics collection, failure detection, and snapshot rollback.

The following still require final live integration testing with Member 3's Compiler on Linux:

- Compiler-enforced routing (`route_via` steering) through Ryu.
- Compiler-enforced bandwidth shaping (`limit_bandwidth` with OpenFlow meters or OVS queues) and `iperf` verification.
- Positive isolation enforcement (`isolate` with block rules applied) and `>= 5`-run statistical evaluation.

## 14. Summary

Member 4 provides the verification, statistics, automated rollback, and experimentation layer of the Intent-Based Networking system. All 66 automated tests and the live `DiamondTopo` Mininet + Ryu diagnostic run pass, and the module is ready for final integration with Member 3 (Compiler) and Member 5 (Dashboard).
