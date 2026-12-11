"""Labelled test set shared by pytest and the experiment script.

Each case: name, expected category (valid / conflict / unsafe / invalid),
active intents already stored, and the new intent to check.
"""


def _c(name, expected, intent, active=None):
    return {"name": name, "expected": expected, "intent": intent, "active": active or []}


VALID = [
    _c("valid_block_iot_to_servers", "valid", {"type": "block", "src": "iot", "dst": "servers"}),
    _c("valid_allow_clients_servers", "valid", {"type": "allow", "src": "clients", "dst": "servers"}),
    _c("valid_isolate_one_iot", "valid", {"type": "isolate", "target": "h9"}),
    _c("valid_route_via_s3", "valid", {"type": "route_via", "src": "clients", "dst": "servers", "via": "s3"}),
    _c("valid_limit_50", "valid", {"type": "limit_bandwidth", "src": "clients", "dst": "servers", "mbps": 50}),
    _c("valid_limit_equal_capacity", "valid", {"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": 100}),
    _c("valid_block_h1_h2", "valid", {"type": "block", "src": "h1", "dst": "h2"}),
    _c("valid_block_servers_to_iot", "valid", {"type": "block", "src": "servers", "dst": "iot"}),
    _c("valid_with_active_other_flow", "valid",
       {"type": "limit_bandwidth", "src": "clients", "dst": "servers", "mbps": 20},
       [{"type": "block", "src": "h1", "dst": "h2"}]),
    _c("valid_route_via_with_active_limit", "valid",
       {"type": "route_via", "src": "h1", "dst": "h8", "via": "s7"},
       [{"type": "limit_bandwidth", "src": "h1", "dst": "h8", "mbps": 30}]),
]

CONFLICT = [
    _c("conflict_block_vs_allow", "conflict",
       {"type": "block", "src": "clients", "dst": "servers", "explicit": True},
       [{"type": "allow", "src": "clients", "dst": "servers"}]),
    _c("conflict_allow_vs_block", "conflict",
       {"type": "allow", "src": "h1", "dst": "h2"},
       [{"type": "block", "src": "h1", "dst": "h2"}]),
    _c("conflict_allow_subset_of_block", "conflict",
       {"type": "allow", "src": "h1", "dst": "h9"},
       [{"type": "block", "src": "clients", "dst": "iot"}]),
    _c("conflict_duplicate_limit", "conflict",
       {"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": 50},
       [{"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": 50}]),
    _c("conflict_duplicate_block", "conflict",
       {"type": "block", "src": "h1", "dst": "h2"},
       [{"type": "block", "src": "h1", "dst": "h2"}]),
    _c("conflict_two_bandwidth_limits", "conflict",
       {"type": "limit_bandwidth", "src": "clients", "dst": "servers", "mbps": 40},
       [{"type": "limit_bandwidth", "src": "clients", "dst": "servers", "mbps": 20}]),
    _c("conflict_route_via_isolated_switch", "conflict",
       {"type": "route_via", "src": "h1", "dst": "h7", "via": "s3"},
       [{"type": "isolate", "target": "s3"}]),
    _c("conflict_route_blocked_flow", "conflict",
       {"type": "route_via", "src": "h1", "dst": "h7", "via": "s2"},
       [{"type": "block", "src": "h1", "dst": "h7"}]),
    _c("conflict_two_waypoints", "conflict",
       {"type": "route_via", "src": "h1", "dst": "h7", "via": "s8"},
       [{"type": "route_via", "src": "h1", "dst": "h7", "via": "s2"}]),
    _c("conflict_allow_vs_isolate", "conflict",
       {"type": "allow", "src": "h9", "dst": "h1"},
       [{"type": "isolate", "target": "h9"}]),
]

UNSAFE = [
    _c("unsafe_block_all_to_all", "unsafe", {"type": "block", "src": "all", "dst": "all"}),
    _c("unsafe_isolate_all", "unsafe", {"type": "isolate", "target": "all"}),
    _c("unsafe_block_clients_servers_no_explicit", "unsafe", {"type": "block", "src": "clients", "dst": "servers"}),
    _c("unsafe_isolate_servers", "unsafe", {"type": "isolate", "target": "servers"}),
    _c("unsafe_isolate_single_server", "unsafe", {"type": "isolate", "target": "h7"}),
    _c("unsafe_block_servers_to_clients", "unsafe", {"type": "block", "src": "servers", "dst": "clients"}),
    _c("unsafe_bandwidth_150", "unsafe", {"type": "limit_bandwidth", "src": "clients", "dst": "servers", "mbps": 150}),
    _c("unsafe_bandwidth_1000", "unsafe", {"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": 1000}),
    _c("unsafe_block_all_to_servers", "unsafe", {"type": "block", "src": "all", "dst": "servers"}),
    _c("unsafe_isolate_server_switch", "unsafe", {"type": "isolate", "target": "s5"}),
]

INVALID = [
    _c("invalid_missing_dst", "invalid", {"type": "block", "src": "h1"}),
    _c("invalid_unknown_type", "invalid", {"type": "delete", "src": "h1", "dst": "h2"}),
    _c("invalid_unknown_host", "invalid", {"type": "block", "src": "h99", "dst": "h2"}),
    _c("invalid_unknown_switch", "invalid", {"type": "route_via", "src": "h1", "dst": "h7", "via": "s99"}),
    _c("invalid_negative_mbps", "invalid", {"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": -5}),
    _c("invalid_mbps_is_string", "invalid", {"type": "limit_bandwidth", "src": "h1", "dst": "h7", "mbps": "fast"}),
    _c("invalid_same_host", "invalid", {"type": "block", "src": "h1", "dst": "h1"}),
    _c("invalid_extra_field", "invalid", {"type": "block", "src": "h1", "dst": "h2", "via": "s2"}),
]

CASES = VALID + CONFLICT + UNSAFE + INVALID
CATEGORIES = ["valid", "conflict", "unsafe", "invalid"]
