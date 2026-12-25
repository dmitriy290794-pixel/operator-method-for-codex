from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from operator_method.cli import main
from operator_method.policy import evaluate_boundary, evaluate_boundary_json
from operator_method.storage import OperatorError


REPOSITORY = Path(__file__).resolve().parents[1]
EXAMPLES = REPOSITORY / "examples" / "parent-boundary"


class BoundaryPolicyTestCase(unittest.TestCase):
    def load_example(self, relative: str):
        return json.loads((EXAMPLES / relative).read_text(encoding="utf-8"))

    def test_three_synthetic_requests_have_expected_outcomes(self) -> None:
        policy = self.load_example("policy.json")
        cases = [
            ("requests/local-room-design.json", "allow", "allow-local-room-design"),
            ("requests/external-freeform-child-chat.json", "block", "block-external-freeform-child-chat"),
            ("requests/artwork-publication.json", "ask_parent", "ask-parent-before-artwork-publication"),
        ]
        for request_path, expected_outcome, expected_rule in cases:
            with self.subTest(request=request_path):
                result = evaluate_boundary(policy, self.load_example(request_path))
                self.assertEqual(result["outcome"], expected_outcome)
                self.assertEqual([item["id"] for item in result["matched_rules"]], [expected_rule])
                self.assertEqual(len(result["reasons"]), 1)
                self.assertEqual(len(result["policy_hash"]), 64)
                self.assertEqual(len(result["request_hash"]), 64)

    def test_precedence_is_block_then_ask_parent_then_allow(self) -> None:
        policy = {
            "schema_version": 1,
            "default": {"effect": "block", "reason": "Safe default."},
            "rules": [
                {"id": "allow-local", "effect": "allow", "reason": "Local action.", "when": {"local": True}},
                {"id": "ask-publish", "effect": "ask_parent", "reason": "Publication.", "when": {"publish": True}},
                {"id": "block-transfer", "effect": "block", "reason": "Transfer.", "when": {"transfer": True}},
            ],
        }
        ask = evaluate_boundary(policy, {"local": True, "publish": True, "transfer": False})
        self.assertEqual(ask["outcome"], "ask_parent")
        self.assertEqual(ask["reasons"], ["Publication."])

        blocked = evaluate_boundary(policy, {"local": True, "publish": True, "transfer": True})
        self.assertEqual(blocked["outcome"], "block")
        self.assertEqual(blocked["reasons"], ["Transfer."])
        self.assertEqual(len(blocked["matched_rules"]), 2)

    def test_allow_rule_fails_closed_for_unhandled_or_dangerous_fields(self) -> None:
        policy = self.load_example("policy.json")
        request = self.load_example("requests/local-room-design.json")
        request.update({
            "data_transfer": "proposed",
            "destination": "public",
            "direct_child_identifier": "synthetic-child-id",
        })

        result = evaluate_boundary(policy, request)

        self.assertEqual(result["outcome"], "block")
        self.assertEqual(result["matched_rules"], [])
        self.assertEqual(result["reasons"], [policy["default"]["reason"]])

    def test_allow_rule_requires_the_complete_explicit_request_schema(self) -> None:
        policy = self.load_example("policy.json")
        safe_request = self.load_example("requests/local-room-design.json")
        cases = {
            "missing-data-transfer": {key: value for key, value in safe_request.items() if key != "data_transfer"},
            "missing-destination": {key: value for key, value in safe_request.items() if key != "destination"},
            "unknown-field": {**safe_request, "unhandled_capability": "synthetic"},
        }

        for name, request in cases.items():
            with self.subTest(case=name):
                result = evaluate_boundary(policy, request)
                self.assertEqual(result["outcome"], "block")
                self.assertEqual(result["matched_rules"], [])

    def test_hashes_are_canonical_and_key_order_independent(self) -> None:
        first = evaluate_boundary_json(
            '{"schema_version":1,"default":{"effect":"block","reason":"No match."},"rules":[]}',
            '{"action":"inspect","local":true}',
        )
        second = evaluate_boundary_json(
            '{"rules":[],"default":{"reason":"No match.","effect":"block"},"schema_version":1}',
            '{"local":true,"action":"inspect"}',
        )
        self.assertEqual(first["policy_hash"], second["policy_hash"])
        self.assertEqual(first["request_hash"], second["request_hash"])
        self.assertEqual(first["outcome"], "block")
        self.assertEqual(first["matched_rules"], [])

    def test_validation_rejects_ambiguous_or_unsafe_policy(self) -> None:
        cases = [
            (
                '{"schema_version":1,"default":{"effect":"allow","reason":"Implicit."},"rules":[]}',
                '{"action":"x"}',
            ),
            (
                '{"schema_version":1,"default":{"effect":"block","reason":"Safe."},"rules":[],"rules":[]}',
                '{"action":"x"}',
            ),
            (
                '{"schema_version":1,"default":{"effect":"block","reason":"Safe."},"rules":'
                '[{"id":"bad","effect":"allow","reason":"Too broad.","when":{}}]}',
                '{"action":"x"}',
            ),
        ]
        for policy, request in cases:
            with self.subTest(policy=policy):
                with self.assertRaises(OperatorError) as raised:
                    evaluate_boundary_json(policy, request)
                self.assertEqual(raised.exception.code, "invalid_policy")

    def test_cli_is_stateless_and_returns_stable_json_envelope(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "store-must-not-be-created"
            policy = (EXAMPLES / "policy.json").read_text(encoding="utf-8")
            request = (EXAMPLES / "requests" / "local-room-design.json").read_text(encoding="utf-8")
            stdout = io.StringIO()
            stderr = io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exit_code = main([
                    "boundary-check",
                    "--policy",
                    policy,
                    "--request",
                    request,
                    "--root",
                    str(root),
                    "--json",
                ])
            self.assertEqual(exit_code, 0, stderr.getvalue())
            payload = json.loads(stdout.getvalue())
            self.assertEqual(list(payload), ["command", "data", "error", "ok", "schema_version"])
            self.assertEqual(payload["command"], "boundary-check")
            self.assertEqual(payload["data"]["outcome"], "allow")
            self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
