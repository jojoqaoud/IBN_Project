Member 4 – Verifier & Testing

1. Overview

This module is responsible for verifying whether network intents have been successfully implemented and whether the actual network behavior matches the requested intent.

It is part of the Intent-Based Networking with a Large Language Model (LLM) project.

2. Responsibilities

Member 4 is responsible for:

- Verifying network intent execution results.
- Testing connectivity using Ping.
- Measuring network bandwidth using iperf.
- Verifying host isolation.
- Verifying routing paths.
- Checking bandwidth limits.
- Detecting execution and verification failures.
- Determining whether rollback is required.
- Running unit tests and Mininet experiments.

3. Supported Intent Types

Intent Type| Expected Behavior
"block"| Communication between two hosts should fail.
"allow"| Communication between two hosts should succeed.
"isolate"| The target host should not communicate with tested hosts.
"route_via"| The actual path should include the required switch.
"limit_bandwidth"| Measured bandwidth should respect the configured limit and tolerance.

4. Intent JSON Structure

The module follows the agreed project intent schema.

Field| Type| Description
"id"| Integer| Unique intent identifier.
"type"| String| Requested network operation.
"src"| String| Source host.
"dst"| String| Destination host.
"target"| String| Target host for isolation.
"via"| String| Required switch for routing.
"mbps"| Number| Requested bandwidth limit.
"explicit"| Boolean| Indicates whether a value was explicitly specified.

Supported types:

- "block"
- "allow"
- "isolate"
- "route_via"
- "limit_bandwidth"

5. Project Structure

File| Description
"verifier.py"| Main verification logic for supported intent types.
"ping_tester.py"| Tests connectivity between Mininet hosts using Ping.
"iperf_tester.py"| Measures network bandwidth using iperf.
"rollback_manager.py"| Determines whether rollback is required.
"test_verifier.py"| Unit tests for the Verifier.
"test_ping_tester.py"| Tests for the Ping Tester.
"test_iperf_tester.py"| Tests for the iperf Tester.
"test_routing_integration.py"| Routing verification tests.
"test_bandwidth_integration.py"| Bandwidth verification tests.
"test_rollback_manager.py"| Rollback decision tests.
"real_ping_test.py"| Real Mininet Ping experiment.
"real_iperf_test.py"| Real Mininet iperf experiment.
"real_isolation_test.py"| Mininet isolation verification experiment.

6. Main Components

6.1 Verifier

File: "verifier.py"

The Verifier checks whether observed network behavior matches the requested intent.

It supports:

- Ping-based verification for "block" and "allow".
- Connectivity-based verification for "isolate".
- Actual path verification for "route_via".
- Bandwidth verification for "limit_bandwidth".

The main class is:

Verifier(bandwidth_tolerance=0.10)

The default bandwidth tolerance is 10%.

The verification result contains:

- "status": PASS, FAIL, or ERROR.
- "test_type"
- "expected_result"
- "actual_result"
- "failure_reason"
- "intent_id"
- "intent_type"

6.2 Ping Tester

File: "ping_tester.py"

The Ping Tester checks connectivity between Mininet hosts.

It is initialized using:

PingTester(count=4, timeout=2)

It receives the Mininet network object, source host, and destination host.

It returns structured results containing:

- Test status.
- Test type.
- Source host.
- Destination host.
- "ping_success".
- Command output.

6.3 iperf Tester

File: "iperf_tester.py"

The iperf Tester measures network throughput between Mininet hosts.

It is initialized using:

IperfTester(duration=5)

Its workflow:

1. Starts an iperf server at the destination.
2. Runs an iperf client at the source.
3. Collects the command output.
4. Extracts the measured bandwidth.
5. Converts the measurement to Mbps.

The measured value is returned as "measured_mbps".

6.4 Rollback Manager

File: "rollback_manager.py"

The Rollback Manager processes the verification result and determines whether rollback is required.

Verification Status| Rollback Decision
PASS| NO_ROLLBACK
FAIL| ROLLBACK_REQUIRED
ERROR| ROLLBACK_REQUIRED

Important: The current Rollback Manager produces a rollback decision. It does not directly restore or delete OpenFlow rules. Actual network restoration must be coordinated with the Compiler/Ryu Controller module.

7. Verification Logic

Block

Expected behavior: communication between the source and destination must fail.

- "ping_success = false" → PASS
- "ping_success = true" → FAIL

Allow

Expected behavior: communication between the source and destination must succeed.

- "ping_success = true" → PASS
- "ping_success = false" → FAIL

Isolate

Expected behavior: all tested connections to the isolated target must fail.

- All tested connections fail → PASS
- At least one tested connection succeeds → FAIL
- Empty or invalid results → ERROR

Route Via

Expected behavior: the actual path must contain the required switch specified in the intent's "via" field.

- Required switch exists in "actual_path" → PASS
- Required switch is missing → FAIL
- Missing or invalid path → ERROR

Limit Bandwidth

Expected behavior: measured bandwidth must not exceed the requested limit beyond the allowed tolerance.

The verification condition is:

measured_mbps <= expected_mbps * (1 + bandwidth_tolerance)

For example, with a 10 Mbps limit and 10% tolerance, measurements up to 11 Mbps pass.

8. Integration Interface

The current Verifier is designed to receive two separate dictionaries:

verification_result = verifier.verify_intent(intent, test_result)

Where:

- "intent" contains the original canonical intent.
- "test_result" contains the execution status and behavioral test results.

The expected test result fields are:

Intent Type| Required Fields
"block"| "execution_status", "ping_success"
"allow"| "execution_status", "ping_success"
"isolate"| "execution_status", "ping_results"
"route_via"| "execution_status", "actual_path"
"limit_bandwidth"| "execution_status", "measured_mbps"

The expected execution status values are:

- "SUCCESS"
- "FAILED"
- "ERROR"

Example:

{
  "execution_status": "SUCCESS",
  "ping_success": true,
  "ping_results": {
    "h2": false,
    "h3": false
  },
  "actual_path": ["s1", "s2", "s3"],
  "measured_mbps": 10.5
}

Only the fields required for the current intent type need to be provided.

These are the field names expected by the current implementation. The final execution report format must be agreed upon with Member 3 before integration.

9. Rollback Workflow

The proposed integration workflow is:

1. The Compiler applies the requested network rules.
2. The Verifier checks the resulting network behavior.
3. If verification passes, no rollback is required.
4. If verification fails or encounters an error, the Rollback Manager returns "ROLLBACK_REQUIRED".
5. The Controller/Compiler restores the previous network state.
6. The system confirms whether restoration succeeded.

Actual rollback execution is not implemented inside the current Rollback Manager.

10. Environment Setup

The project uses a dedicated Python virtual environment for verification tests.

Activate it using:

cd ~/IBN_Project
source val_env/bin/activate
cd member4_verifier

Tools used:

- Python 3
- pytest
- Mininet
- Open vSwitch
- iperf
- Ryu Controller

11. Running the Test Suite

Run the complete test suite using:

cd ~/IBN_Project
source val_env/bin/activate
cd member4_verifier

pytest -v test_verifier.py test_ping_tester.py test_iperf_tester.py test_routing_integration.py test_bandwidth_integration.py test_rollback_manager.py

Test Results

The complete independent test suite passed:

40 tests passed.

Test File| Tests Passed
"test_verifier.py"| 20
"test_ping_tester.py"| 4
"test_iperf_tester.py"| 5
"test_routing_integration.py"| 3
"test_bandwidth_integration.py"| 3
"test_rollback_manager.py"| 5
Total| 40

12. Mininet Experiments

12.1 Starting Ryu

Run Ryu in a separate terminal:

cd ~/IBN_Project
source ryu_env/bin/activate
ryu-manager ryu.app.simple_switch_13

Keep the Ryu terminal running.

12.2 Real Ping Test

sudo env PYTHONPATH=/home/jana/IBN_Project/member4_verifier /usr/bin/python3 /home/jana/IBN_Project/member4_verifier/real_ping_test.py

12.3 Real iperf Test

sudo env PYTHONPATH=/home/jana/IBN_Project/member4_verifier /usr/bin/python3 /home/jana/IBN_Project/member4_verifier/real_iperf_test.py

12.4 Real Isolation Test

sudo env PYTHONPATH=/home/jana/IBN_Project/member4_verifier /usr/bin/python3 /home/jana/IBN_Project/member4_verifier/real_isolation_test.py

The isolation experiment checks connectivity between Mininet hosts and passes the results to the Verifier.

Important: The experiment detected failed isolation because communication was still possible. This demonstrates failure detection, not successful isolation enforcement.

13. Current Integration Status

The Verifier, Ping Tester, iperf Tester, and Rollback Manager have been developed and tested independently.

Final integration with Member 3 (Compiler and Ryu Controller) is still required.

The integration must provide:

- Original intent information.
- Compiler execution status.
- Ping results.
- Actual routing path.
- Measured bandwidth.
- Information required for rollback.

The exact execution report structure and field names must be agreed upon between Member 3 and Member 4.

The following still require integration testing:

- Actual routing enforcement through the Compiler/Ryu Controller.
- Actual bandwidth shaping and verification.
- Successful isolation enforcement.
- Actual rollback execution and confirmation.

14. Summary

Member 4 provides the verification and testing layer of the Intent-Based Networking system.

It checks whether actual network behavior matches the requested intent, detects failures, and determines whether rollback is required.

The independent test suite currently passes all 40 tests.

Final end-to-end verification will be performed after integration with Member 3.
