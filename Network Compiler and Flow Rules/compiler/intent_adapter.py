
import uuid


# Canonical Member 2 intent types -> internal compiler actions
TYPE_MAPPING = {
    "block": "block",
    "allow": "allow",
    "isolate": "isolate_host",
    "route_via": "route_through_switch",
    "limit_bandwidth": "bandwidth_limit",
}

ALLOWED_FIELDS = {
    "id",
    "type",
    "src",
    "dst",
    "target",
    "via",
    "mbps",
    "explicit",
    "hosts",
    "isolation_scope",
}


def validate_intent(intent):
    """Validate the Member 2 input format."""

    if not isinstance(intent, dict):
        raise ValueError("Intent must be a JSON object")

    unknown = set(intent) - ALLOWED_FIELDS
    if unknown:
        raise ValueError(f"Unknown fields: {sorted(unknown)}")

    intent_type = intent.get("type")

    if intent_type not in TYPE_MAPPING:
        raise ValueError(f"Unsupported intent type: {intent_type}")

    if "id" in intent:
        if (
            isinstance(intent["id"], bool)
            or not isinstance(intent["id"], int)
            or intent["id"] < 1
        ):
            raise ValueError("id must be a positive integer")

    def require_string(field):
        value = intent.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} is required and must be non-empty")
        return value.strip()

    def reject_fields(*fields):
        present = [field for field in fields if field in intent]
        if present:
            raise ValueError(
                f"Fields not allowed for {intent_type}: {present}"
            )

    normalized = {
        "intent_id": str(intent.get("id", f"local-{uuid.uuid4().hex}")),
        "action": TYPE_MAPPING[intent_type],
        "original_type": intent_type,
        "explicit": intent.get("explicit", False),
    }

    if not isinstance(normalized["explicit"], bool):
        raise ValueError("explicit must be a boolean")

    if intent_type in ("block", "allow"):
        normalized["src"] = require_string("src")
        normalized["dst"] = require_string("dst")
        reject_fields("target", "via", "mbps", "hosts", "isolation_scope")

    elif intent_type == "isolate":
        normalized["host"] = require_string("target")
        reject_fields("src", "dst", "via", "mbps")

        scope = (
            intent.get("hosts")
            if "hosts" in intent
            else intent.get("isolation_scope")
        )
        if scope is not None:
            if not isinstance(scope, list):
                raise ValueError("hosts / isolation_scope must be a list")
            if not all(
                isinstance(host, str) and host.strip()
                for host in scope
            ):
                raise ValueError(
                    "Every host in isolation scope must be a non-empty string"
                )
            normalized["isolation_scope"] = [
                host.strip() for host in scope
            ]
        else:
            normalized["isolation_scope"] = None

    elif intent_type == "route_via":
        normalized["src"] = require_string("src")
        normalized["dst"] = require_string("dst")
        normalized["switch"] = require_string("via")
        reject_fields("target", "mbps", "hosts", "isolation_scope")

    elif intent_type == "limit_bandwidth":
        normalized["src"] = require_string("src")
        normalized["dst"] = require_string("dst")

        mbps = intent.get("mbps")
        if (
            isinstance(mbps, bool)
            or not isinstance(mbps, (int, float))
            or mbps <= 0
        ):
            raise ValueError("mbps must be a positive number")

        normalized["bandwidth_mbps"] = float(mbps)
        reject_fields("target", "via", "hosts", "isolation_scope")

    return normalized


def adapt_intent(intent):
    """Return a normalized compiler-ready intent."""

    validate_intent(intent)

    normalized = {
        "intent_id": str(
            intent.get("id", f"local-{uuid.uuid4().hex}")
        ),
        "action": TYPE_MAPPING[intent["type"]],
        "original_type": intent["type"],
        "explicit": intent.get("explicit", False),
    }

    if intent["type"] in ("block", "allow", "route_via",
                          "limit_bandwidth"):
        normalized["src"] = intent["src"].strip()
        normalized["dst"] = intent["dst"].strip()

    if intent["type"] == "isolate":
        normalized["host"] = intent["target"].strip()
        scope = (
            intent.get("hosts")
            if "hosts" in intent
            else intent.get("isolation_scope")
        )
        normalized["isolation_scope"] = (
            [host.strip() for host in scope]
            if scope is not None
            else None
        )

    if intent["type"] == "route_via":
        normalized["switch"] = intent["via"].strip()

    if intent["type"] == "limit_bandwidth":
        normalized["bandwidth_mbps"] = float(intent["mbps"])

    return normalized
