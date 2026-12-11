"""Safety rules. Return (errors, warnings). Errors start with 'UNSAFE:'."""
import networkx as nx

PARTITION_RATIO = 0.5  # largest communicating group must keep at least half of the hosts


def _all_pairs(net):
    return {(a, b) for a in net.hosts for b in net.hosts if a != b}


def blocked_pairs(net, intent):
    """Directed (src, dst) host pairs that this intent cuts."""
    t = intent["type"]
    if t == "block":
        s, d = net.resolve(intent["src"]), net.resolve(intent["dst"])
        return {(a, b) for a in s for b in d if a != b}
    if t == "isolate":
        target = net.resolve(intent["target"])
        if target == net.hosts:  # isolate everything
            return _all_pairs(net)
        rest = net.hosts - target
        return {(a, b) for a in target for b in rest} | {(b, a) for a in target for b in rest}
    return set()


def allowed_pairs(net, intents):
    allowed = _all_pairs(net)
    for i in intents:
        allowed -= blocked_pairs(net, i)
    return allowed


def _cut_servers(net, pairs):
    clients = set(net.groups.get("clients", []))
    cut = set()
    for s in net.groups.get("servers", []):
        reached = any((c, s) in pairs for c in clients)
        replies = any((s, c) in pairs for c in clients)
        if not (reached and replies):
            cut.add(s)
    return cut


def check_safety(net, new, active):
    errors, warnings = [], []
    t = new["type"]

    if t == "limit_bandwidth":
        if new["mbps"] > net.capacity:
            errors.append(f"UNSAFE: {new['mbps']} Mbps is above the link capacity ({net.capacity} Mbps)")
        elif new["mbps"] < 1:
            warnings.append(f"{new['mbps']} Mbps is a very low limit; the flow will be almost unusable")
        for old in active:
            if old["type"] == "block" and net.resolve(old["src"]) & net.resolve(new["src"]) \
                    and net.resolve(old["dst"]) & net.resolve(new["dst"]):
                warnings.append(f"part of this flow is already blocked by intent {old.get('id', '?')}")

    elif t == "route_via":
        g, via = net.graph, new["via"]
        worst = 0
        for a in net.resolve(new["src"]):
            for b in net.resolve(new["dst"]):
                if a == b:
                    continue
                direct = nx.shortest_path_length(g, a, b)
                detour = nx.shortest_path_length(g, a, via) + nx.shortest_path_length(g, via, b)
                worst = max(worst, detour - direct)
        if worst >= 4:
            warnings.append(f"routing via {via} adds up to {worst} extra hops")

    elif t in ("block", "isolate"):
        before = allowed_pairs(net, active)
        after = before - blocked_pairs(net, new)

        # Rule 1: never partition the network / isolate all hosts
        comm = nx.Graph()
        comm.add_nodes_from(net.hosts)
        comm.add_edges_from(after)
        largest = max(len(c) for c in nx.connected_components(comm))
        if largest < len(net.hosts) * PARTITION_RATIO:
            errors.append(
                f"UNSAFE: intent would partition the network (largest group left: {largest} of {len(net.hosts)} hosts)"
            )

        # Rule 2: never cut the servers off unless the admin asked explicitly
        newly_cut = sorted(_cut_servers(net, after) - _cut_servers(net, before))
        if newly_cut:
            names = ", ".join(newly_cut)
            if new.get("explicit") is True:
                warnings.append(f"servers cut off explicitly by the admin: {names}")
            else:
                errors.append(f"UNSAFE: intent would cut off server(s) {names}; it needs explicit=true")

    return errors, warnings
