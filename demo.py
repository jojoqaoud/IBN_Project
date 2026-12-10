"""Quick demo: runs example intents through the Validator and prints the result.

Run:  python demo.py
Edit the CASES list below to try your own intents.
"""
from validator import Validator

# (description, intent, store_it_if_valid)
CASES = [
    ("Valid: block IoT from servers",
     {"type": "block", "src": "iot", "dst": "servers"}, False),
    ("UNSAFE: block clients from servers (no explicit)",
     {"type": "block", "src": "clients", "dst": "servers"}, False),
    ("Valid with warning: same, but the admin asked explicitly",
     {"type": "block", "src": "clients", "dst": "servers", "explicit": True}, False),
    ("UNSAFE: bandwidth 150 Mbps (link capacity is 100)",
     {"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": 150}, False),
    ("UNSAFE: block everyone from everyone",
     {"type": "block", "src": "all", "dst": "all"}, False),
    ("INVALID: host h99 does not exist",
     {"type": "block", "src": "h99", "dst": "h2"}, False),
    ("INVALID: missing 'dst'",
     {"type": "block", "src": "h1"}, False),
    ("Member 1 format: route through s3",
     {"intent_type": "route_through_switch", "source": "clients", "destination": "servers", "switch": "s3"}, False),
    ("Store: allow h1 -> h2",
     {"type": "allow", "src": "h1", "dst": "h2"}, True),
    ("CONFLICT: now block h1 -> h2",
     {"type": "block", "src": "h1", "dst": "h2"}, False),
    ("CONFLICT: exact duplicate of the stored allow",
     {"type": "allow", "src": "h1", "dst": "h2"}, False),
    ("Store: isolate switch s3",
     {"type": "isolate", "target": "s3"}, True),
    ("CONFLICT: route via the isolated switch s3",
     {"type": "route_via", "src": "h1", "dst": "h7", "via": "s3"}, False),
]

v = Validator()
for i, (desc, intent, store) in enumerate(CASES, 1):
    result = v.apply(intent) if store else v.validate(intent)
    status = "ACCEPTED" if result["valid"] else "REJECTED"
    print(f"{i:>2}. {desc}")
    print(f"    intent : {intent}")
    print(f"    result : {status}" + (" (stored, id=%s)" % result["id"] if store and result["valid"] else ""))
    for key in ("errors", "conflicts", "warnings"):
        for msg in result[key]:
            print(f"    {key[:-1]:<8}: {msg}")
    print()

print("Active intents now:", v.active)
