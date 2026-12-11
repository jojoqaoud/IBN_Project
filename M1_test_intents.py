from translator import translate_intent

tests = [
    # BLOCK (10)
    ("Block traffic from 192.168.1.10 to 192.168.1.20", "block"),
    ("Deny communication from PC1 to PC2", "block"),
    ("Drop packets from 10.0.0.1 to 10.0.0.2", "block"),
    ("Prevent host A from reaching host B", "block"),
    ("Stop traffic from 172.16.0.1 to 172.16.0.2", "block"),
    ("Block communication between PC3 and Server1", "block"),
    ("Reject packets from 192.168.2.1 to 192.168.2.2", "block"),
    ("Do not allow traffic from Host1 to Host2", "block"),
    ("Deny access from 10.10.0.1 to 10.10.0.5", "block"),
    ("Prevent PC4 from communicating with Server2", "block"),

    # ALLOW (10)
    ("Allow traffic from PC1 to PC2", "allow"),
    ("Permit packets from 172.16.0.1 to 172.16.0.2", "allow"),
    ("Enable communication from Host1 to Host2", "allow"),
    ("Let PC3 access Server1", "allow"),
    ("Allow communication between 10.0.0.1 and 10.0.0.2", "allow"),
    ("Permit traffic from Laptop1 to Server2", "allow"),
    ("Accept packets from 192.168.1.5 to 192.168.1.8", "allow"),
    ("Enable traffic from PC4 to PC5", "allow"),
    ("Allow HostA to communicate with HostB", "allow"),
    ("Permit access from 10.10.0.1 to 10.10.0.2", "allow"),

    # ISOLATE (10)
    ("Isolate host 10.1.1.5", "isolate"),
    ("Quarantine device 192.168.2.15", "isolate"),
    ("Isolate the IoT network", "isolate"),
    ("Disconnect host 192.168.1.10 from the network", "isolate"),
    ("Quarantine PC3", "isolate"),
    ("Isolate device HostA", "isolate"),
    ("Disconnect Server2 from the network", "isolate"),
    ("Put Laptop1 in isolation", "isolate"),
    ("Isolate the device with IP 10.0.0.15", "isolate"),
    ("Quarantine the IoT device", "isolate"),

    # ROUTE VIA (10)
    ("Route traffic from PC1 to Servers through switch S1", "route_via"),
    ("Forward traffic from PC2 to PC3 via switch S2", "route_via"),
    ("Send packets from Host1 to Host2 through S3", "route_via"),
    ("Route traffic from 10.0.0.1 to 10.0.0.2 via switch S4", "route_via"),
    ("Make traffic from PC4 to Server1 pass through S5", "route_via"),
    ("Forward packets from 192.168.1.1 to 192.168.1.2 through switch S6", "route_via"),
    ("Send traffic from Laptop1 to Server2 via S7", "route_via"),
    ("Route packets from HostA to HostB through switch S8", "route_via"),
    ("Use switch S9 for traffic from PC5 to PC6", "route_via"),
    ("Force traffic from 172.16.0.1 to 172.16.0.2 through S10", "route_via"),

    # LIMIT BANDWIDTH (10)
    ("Limit bandwidth from PC1 to Servers to 10 Mbps", "limit_bandwidth"),
    ("Set bandwidth between PC3 and Servers to 25 Mbps", "limit_bandwidth"),
    ("Restrict traffic from Host1 to Host2 to 5 Mbps", "limit_bandwidth"),
    ("Limit the connection from PC2 to PC3 to 15 Mbps", "limit_bandwidth"),
    ("Set a bandwidth limit of 20 Mbps from 10.0.0.1 to 10.0.0.2", "limit_bandwidth"),
    ("Cap traffic from Laptop1 to Server1 at 8 Mbps", "limit_bandwidth"),
    ("Restrict bandwidth from PC4 to PC5 to 30 Mbps", "limit_bandwidth"),
    ("Set maximum bandwidth between HostA and HostB to 12 Mbps", "limit_bandwidth"),
    ("Limit data rate from 192.168.1.1 to 192.168.1.2 to 50 Mbps", "limit_bandwidth"),
    ("Set bandwidth from PC6 to Server2 to 3 Mbps", "limit_bandwidth"),
]

passed = 0
failed = 0

for i, (text, expected_type) in enumerate(tests, start=1):
    try:
        result = translate_intent(text)

        if result.get("type") == expected_type:
            print(f"Test {i}: PASS")
            passed += 1
        else:
            print(f"Test {i}: FAIL")
            print("Input:", text)
            print("Expected type:", expected_type)
            print("Got:", result)
            failed += 1

    except Exception as e:
        print(f"Test {i}: ERROR - {e}")
        failed += 1

print("\n========== FINAL 50 TEST RESULTS ==========")
print(f"Passed: {passed}/{len(tests)}")
print(f"Failed: {failed}/{len(tests)}")
print(f"Accuracy: {passed / len(tests) * 100:.1f}%")
