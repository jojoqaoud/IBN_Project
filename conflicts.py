"""Conflict detection between a new intent and the active (stored) intents."""


def _norm(intent):
    d = {k: v for k, v in intent.items() if k != "id"}
    d.setdefault("explicit", False)
    return d


def _overlap(net, a, b):
    return bool(net.resolve(a) & net.resolve(b))


def same_flow(net, x, y):
    """Two intents talk about overlapping flows (src sets and dst sets both intersect)."""
    return _overlap(net, x["src"], y["src"]) and _overlap(net, x["dst"], y["dst"])


def crosses_isolation(net, flow, isolate):
    """The flow goes between the isolated hosts and the rest of the network."""
    t = net.resolve(isolate["target"])
    s, d = net.resolve(flow["src"]), net.resolve(flow["dst"])
    return bool((s & t) and (d - t)) or bool((d & t) and (s - t))


def find_conflicts(net, new, active):
    conflicts = []
    for old in active:
        oid = old.get("id", "?")
        if _norm(old) == _norm(new):
            conflicts.append(f"duplicate of existing intent {oid}")
            continue

        ot, nt = old["type"], new["type"]
        label = f"{nt} conflicts with existing {ot} (intent {oid})"

        # 1. block <-> allow on the same flow
        if {ot, nt} == {"block", "allow"} and same_flow(net, old, new):
            conflicts.append(label + ": same flow is both blocked and allowed")

        # 2. two different bandwidth limits on the same flow
        elif ot == nt == "limit_bandwidth" and same_flow(net, old, new) and old["mbps"] != new["mbps"]:
            conflicts.append(label + f": already limited to {old['mbps']} Mbps")

        # 3. two different mandatory waypoints on the same flow
        elif ot == nt == "route_via" and same_flow(net, old, new) and old["via"] != new["via"]:
            conflicts.append(label + f": flow already routed via {old['via']}")

        # 4. route_via for a flow that is blocked
        elif {ot, nt} == {"route_via", "block"} and same_flow(net, old, new):
            conflicts.append(label + ": cannot route a blocked flow")

        # 5. isolate <-> allow / route_via across the isolation boundary
        elif "isolate" in (ot, nt) and {ot, nt} & {"allow", "route_via"}:
            iso, flow = (old, new) if ot == "isolate" else (new, old)
            if crosses_isolation(net, flow, iso):
                conflicts.append(label + f": {iso['target']} is isolated")

        # 6. route_via through an isolated switch
        if {ot, nt} == {"isolate", "route_via"}:
            iso, route = (old, new) if ot == "isolate" else (new, old)
            if iso["target"] == route["via"] and net.is_switch(iso["target"]):
                msg = f"{nt} conflicts with existing {ot} (intent {oid}): switch {route['via']} is isolated"
                if msg not in conflicts:
                    conflicts.append(msg)
    return conflicts
