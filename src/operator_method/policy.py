"""Deterministic, local-only evaluation of explicit boundary policies.

The adapter classifies a proposed request. It does not execute the request,
contact a network service, or alter the Operator Method decision lifecycle.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Dict, List, Sequence, Tuple

from .storage import OperatorError
from .utils import canonical_json, sha256_text


SCHEMA_VERSION = 1
EFFECTS = {"allow", "ask_parent", "block"}
PRECEDENCE = {"allow": 1, "ask_parent": 2, "block": 3}
MAX_INPUT_BYTES = 64 * 1024
MAX_DEPTH = 10
MAX_NODES = 1_000
MAX_RULES = 256
MAX_KEY_LENGTH = 128
MAX_STRING_LENGTH = 4_096
MAX_REASON_LENGTH = 1_024
MAX_INTEGER = (2**63) - 1
RULE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")


def _strict_object(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    value: Dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate JSON key: {key}")
        value[key] = item
    return value


def _reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON number: {value}")


def parse_json_object(raw: str, kind: str) -> Dict[str, Any]:
    """Parse one bounded, unambiguous literal JSON object."""

    if not isinstance(raw, str):
        raise OperatorError(f"invalid_{kind}", f"{kind.capitalize()} must be supplied as literal JSON text.")
    try:
        input_bytes = raw.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise OperatorError(f"invalid_{kind}", f"{kind.capitalize()} must be valid UTF-8 text.") from exc
    if len(input_bytes) > MAX_INPUT_BYTES:
        raise OperatorError(
            "input_too_large",
            f"{kind.capitalize()} JSON exceeds the {MAX_INPUT_BYTES}-byte limit.",
            {"kind": kind, "maximum_bytes": MAX_INPUT_BYTES},
        )
    try:
        value = json.loads(raw, object_pairs_hook=_strict_object, parse_constant=_reject_constant)
    except (json.JSONDecodeError, ValueError, UnicodeError) as exc:
        raise OperatorError(
            f"invalid_{kind}",
            f"{kind.capitalize()} must be valid, unambiguous JSON.",
            {"reason": str(exc)},
        ) from exc
    if not isinstance(value, dict):
        raise OperatorError(f"invalid_{kind}", f"{kind.capitalize()} must be a JSON object.")
    _validate_json_tree(value, kind)
    return value


def _validate_json_tree(value: Any, kind: str) -> None:
    node_count = 0

    def visit(item: Any, depth: int) -> None:
        nonlocal node_count
        node_count += 1
        if node_count > MAX_NODES:
            raise OperatorError(
                f"invalid_{kind}",
                f"{kind.capitalize()} contains too many JSON values.",
                {"maximum_nodes": MAX_NODES},
            )
        if depth > MAX_DEPTH:
            raise OperatorError(
                f"invalid_{kind}",
                f"{kind.capitalize()} exceeds the maximum nesting depth.",
                {"maximum_depth": MAX_DEPTH},
            )
        if item is None or isinstance(item, bool):
            return
        if isinstance(item, int):
            if abs(item) > MAX_INTEGER:
                raise OperatorError(f"invalid_{kind}", f"{kind.capitalize()} contains an out-of-range integer.")
            return
        if isinstance(item, float):
            if not math.isfinite(item):
                raise OperatorError(f"invalid_{kind}", f"{kind.capitalize()} contains a non-finite number.")
            return
        if isinstance(item, str):
            if len(item) > MAX_STRING_LENGTH:
                raise OperatorError(
                    f"invalid_{kind}",
                    f"{kind.capitalize()} contains a string that is too long.",
                    {"maximum_characters": MAX_STRING_LENGTH},
                )
            return
        if isinstance(item, list):
            for child in item:
                visit(child, depth + 1)
            return
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str) or not key or len(key) > MAX_KEY_LENGTH:
                    raise OperatorError(
                        f"invalid_{kind}",
                        f"{kind.capitalize()} contains an empty or oversized key.",
                        {"maximum_key_characters": MAX_KEY_LENGTH},
                    )
                visit(child, depth + 1)
            return
        raise OperatorError(f"invalid_{kind}", f"{kind.capitalize()} contains an unsupported JSON value.")

    visit(value, 0)


def _require_exact_keys(value: Dict[str, Any], expected: set, kind: str) -> None:
    actual = set(value)
    if actual != expected:
        raise OperatorError(
            "invalid_policy",
            f"{kind} must contain exactly: {', '.join(sorted(expected))}.",
            {"missing": sorted(expected - actual), "unknown": sorted(actual - expected)},
        )


def _require_string(value: Any, field: str, maximum: int = MAX_STRING_LENGTH) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise OperatorError(
            "invalid_policy",
            f"Policy field '{field}' must be a non-empty string of at most {maximum} characters.",
        )
    return value


def _validate_condition(value: Dict[str, Any], field: str = "when") -> None:
    if not value:
        raise OperatorError("invalid_policy", f"Policy field '{field}' must not be empty.")
    for key, expected in value.items():
        if isinstance(expected, dict):
            _validate_condition(expected, f"{field}.{key}")


def validate_policy(policy: Dict[str, Any]) -> None:
    _require_exact_keys(policy, {"schema_version", "default", "rules"}, "Policy")
    schema_version = policy["schema_version"]
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        raise OperatorError(
            "invalid_policy",
            f"Policy schema_version must be {SCHEMA_VERSION}.",
            {"supported_schema_version": SCHEMA_VERSION},
        )

    default = policy["default"]
    if not isinstance(default, dict):
        raise OperatorError("invalid_policy", "Policy default must be an object.")
    _require_exact_keys(default, {"effect", "reason"}, "Policy default")
    default_effect = _require_string(default["effect"], "default.effect")
    if default_effect not in {"ask_parent", "block"}:
        raise OperatorError(
            "invalid_policy",
            "Policy default.effect must be 'ask_parent' or 'block'; implicit allow is unsafe.",
        )
    _require_string(default["reason"], "default.reason", MAX_REASON_LENGTH)

    rules = policy["rules"]
    if not isinstance(rules, list) or len(rules) > MAX_RULES:
        raise OperatorError(
            "invalid_policy",
            f"Policy rules must be an array with at most {MAX_RULES} entries.",
        )
    seen = set()
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise OperatorError("invalid_policy", f"Policy rule {index} must be an object.")
        _require_exact_keys(rule, {"id", "effect", "reason", "when"}, f"Policy rule {index}")
        rule_id = _require_string(rule["id"], f"rules[{index}].id", 128)
        if not RULE_ID_RE.fullmatch(rule_id):
            raise OperatorError(
                "invalid_policy",
                f"Policy rule id '{rule_id}' must use lowercase letters, digits, '.', '_' or '-'.",
            )
        if rule_id in seen:
            raise OperatorError("invalid_policy", f"Policy contains duplicate rule id '{rule_id}'.")
        seen.add(rule_id)
        effect = _require_string(rule["effect"], f"rules[{index}].effect")
        if effect not in EFFECTS:
            raise OperatorError(
                "invalid_policy",
                f"Policy rule '{rule_id}' has an unsupported effect.",
                {"allowed_effects": sorted(EFFECTS)},
            )
        _require_string(rule["reason"], f"rules[{index}].reason", MAX_REASON_LENGTH)
        if not isinstance(rule["when"], dict):
            raise OperatorError("invalid_policy", f"Policy rule '{rule_id}' when must be an object.")
        _validate_condition(rule["when"], f"rules[{index}].when")


def validate_request(request: Dict[str, Any]) -> None:
    if not request:
        raise OperatorError("invalid_request", "Request must be a non-empty JSON object.")


def _matches(condition: Dict[str, Any], request: Dict[str, Any], *, exact: bool = False) -> bool:
    """Match a recursive subset, or the complete request for an allow rule."""

    if exact and set(condition) != set(request):
        return False

    for key, expected in condition.items():
        if key not in request:
            return False
        actual = request[key]
        if isinstance(expected, dict):
            if not isinstance(actual, dict) or not _matches(expected, actual, exact=exact):
                return False
        elif canonical_json(expected) != canonical_json(actual):
            return False
    return True


def evaluate_boundary(policy: Dict[str, Any], request: Dict[str, Any]) -> Dict[str, Any]:
    """Classify one proposed request without executing it."""

    _validate_json_tree(policy, "policy")
    _validate_json_tree(request, "request")
    validate_policy(policy)
    validate_request(request)

    matched: List[Dict[str, str]] = []
    for rule in policy["rules"]:
        # An allow rule is a closed request schema: unreviewed fields must fall
        # through to the safe default. Restrictive rules remain subset matches.
        if _matches(rule["when"], request, exact=rule["effect"] == "allow"):
            matched.append({
                "id": rule["id"],
                "effect": rule["effect"],
                "reason": rule["reason"],
            })

    if matched:
        outcome = max((item["effect"] for item in matched), key=PRECEDENCE.__getitem__)
        reasons = [item["reason"] for item in matched if item["effect"] == outcome]
    else:
        outcome = policy["default"]["effect"]
        reasons = [policy["default"]["reason"]]

    return {
        "outcome": outcome,
        "matched_rules": matched,
        "reasons": reasons,
        "policy_hash": sha256_text(canonical_json(policy)),
        "request_hash": sha256_text(canonical_json(request)),
    }


def evaluate_boundary_json(policy_json: str, request_json: str) -> Dict[str, Any]:
    policy = parse_json_object(policy_json, "policy")
    request = parse_json_object(request_json, "request")
    return evaluate_boundary(policy, request)
