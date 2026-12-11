from intent_schema import NetworkIntent
from translator import translate_intent, send_intent_to_ryu

tests = [
    ("Block traffic from PC1 to PC2", "block"),
    ("Allow communication from PC1 to PC2", "allow"),
    ("Isolate the IoT network", "isolate"),
    ("Route traffic from PC1 to Servers through switch S1", "route_via"),
    ("Limit bandwidth from PC1 to Servers to 10 Mbps", "limit_bandwidth")
]

passed = 0
failed = 0

print("\n========== MEMBER 1 FINAL TEST ==========\n")

for i, (text, expected_type) in enumerate(tests, start=1):
    print(f"\nTest {i}: {expected_type}")

    try:
        # Step 1: Translate natural language
        intent = translate_intent(text)
        print("Translated:", intent)

        # Step 2: Validate schema
        validated = NetworkIntent.model_validate(intent)
        print("Schema: PASS")

        # Step 3: Check expected intent type
        assert validated.type == expected_type
        print("Intent Type: PASS")

        # Step 4: Send to Ryu
        response = send_intent_to_ryu(intent)
        print("Ryu:", response)

        assert response.get("status") == "received"
        print("Ryu Communication: PASS")

        passed += 1

    except Exception as e:
        print("FAILED:", e)
        failed += 1

print("\n========== FINAL RESULTS ==========")
print(f"Passed: {passed}/5")
print(f"Failed: {failed}/5")
print(f"Accuracy: {passed / 5 * 100:.1f}%")

if failed == 0:
    print("\nALL INTEGRATION TESTS PASSED!")
else:
    print("\nSOME TESTS FAILED. CHECK THE ERRORS.")
