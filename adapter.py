"""Converts the Translator's (Member 1, pydantic NetworkIntent) format to the validator's internal format.

Translator field          -> validator field
intent_type               -> type
source / destination      -> src / dst
host                      -> target        (isolate_host)
switch                    -> via           (route_through_switch)
bandwidth_mbps            -> mbps          (bandwidth_limit)
explicit (optional)       -> explicit

Fields with value null are dropped (the LLM often fills unused fields with null).
"""

FIELD_MAP = {
    "intent_type": "type",
    "source": "src",
    "destination": "dst",
    "host": "target",
    "switch": "via",
    "bandwidth_mbps": "mbps",
    "explicit": "explicit",
}

TYPE_MAP = {
    "block": "block",
    "allow": "allow",
    "isolate_host": "isolate",
    "route_through_switch": "route_via",
    "bandwidth_limit": "limit_bandwidth",
}


def is_translator_format(intent):
    return isinstance(intent, dict) and "intent_type" in intent


def from_translator(intent):
    """Return (internal_intent, errors)."""
    out, errors = {}, []
    for key, value in intent.items():
        if value is None:
            continue
        if key not in FIELD_MAP:
            errors.append(f"SCHEMA: unknown field '{key}'")
            continue
        out[FIELD_MAP[key]] = TYPE_MAP.get(value, value) if key == "intent_type" else value
    return out, errors
