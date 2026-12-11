"""Intent Validator: schema check -> entity check -> conflicts -> safety rules."""
import json
from pathlib import Path

from jsonschema import Draft7Validator

from adapter import from_translator, is_translator_format
from conflicts import find_conflicts
from safety import check_safety
from topo import Network

with open(Path(__file__).parent / "schema.json") as f:
    SCHEMA = json.load(f)
_SCHEMA_VALIDATOR = Draft7Validator(SCHEMA)


def check_schema(intent):
    errors = []
    for e in sorted(_SCHEMA_VALIDATOR.iter_errors(intent), key=lambda e: list(map(str, e.path))):
        where = ".".join(map(str, e.path)) or "intent"
        errors.append(f"SCHEMA: {where}: {e.message}")
    return errors


def check_entities(net, intent):
    errors = []
    t = intent["type"]
    for field in ("src", "dst"):
        if field in intent and not net.is_endpoint(intent[field]):
            errors.append(f"UNKNOWN_ENTITY: '{intent[field]}' is not a host or group in the topology")
    if "target" in intent and not (net.is_endpoint(intent["target"]) or net.is_switch(intent["target"])):
        errors.append(f"UNKNOWN_ENTITY: '{intent['target']}' is not a host, group or switch in the topology")
    if "via" in intent and not net.is_switch(intent["via"]):
        errors.append(f"UNKNOWN_ENTITY: '{intent['via']}' is not a switch in the topology")
    if not errors and t != "isolate" and "src" in intent:
        s, d = net.resolve(intent["src"]), net.resolve(intent["dst"])
        if len(s) == 1 and s == d:
            errors.append("INVALID: src and dst are the same host")
    return errors


class Validator:
    def __init__(self, network=None, active_intents=None):
        self.net = network or Network()
        self.active = []
        self._next_id = 1
        for intent in active_intents or []:
            self._store(intent)

    def _store(self, intent):
        stored = dict(intent)
        stored["id"] = self._next_id
        self._next_id += 1
        self.active.append(stored)
        return stored

    @staticmethod
    def normalize(intent):
        """Accept both the validator format and the Translator (Member 1) format."""
        if is_translator_format(intent):
            return from_translator(intent)
        return intent, []

    def validate(self, intent):
        """Return {"valid", "errors", "conflicts", "warnings"}. Does not store anything."""
        result = {"valid": False, "errors": [], "conflicts": [], "warnings": []}

        intent, errors = self.normalize(intent)
        if errors:
            result["errors"] = errors
            return result

        errors = check_schema(intent)
        if not errors:
            errors = check_entities(self.net, intent)
        if errors:
            result["errors"] = errors
            return result

        result["conflicts"] = find_conflicts(self.net, intent, self.active)
        errors, warnings = check_safety(self.net, intent, self.active)
        result["errors"], result["warnings"] = errors, warnings
        result["valid"] = not errors and not result["conflicts"]
        return result

    def apply(self, intent):
        """Validate and store the intent only if it is valid. Rejected intents never get stored."""
        result = self.validate(intent)
        if result["valid"]:
            normalized, _ = self.normalize(intent)
            result["id"] = self._store(normalized)["id"]
        return result

    def remove(self, intent_id):
        before = len(self.active)
        self.active = [i for i in self.active if i["id"] != intent_id]
        return len(self.active) < before


def classify(result):
    """valid / invalid (schema or unknown entity) / unsafe / conflict."""
    if result["valid"]:
        return "valid"
    errors = result["errors"]
    if any(e.startswith(("SCHEMA", "UNKNOWN_ENTITY", "INVALID")) for e in errors):
        return "invalid"
    if any(e.startswith("UNSAFE") for e in errors):
        return "unsafe"
    return "conflict"
