from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from typing import Optional

from operator_method.cli import main
from operator_method.service import OperatorService
from operator_method.storage import CaseStore, OperatorError


class CLITestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "store"

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def run_cli(self, *arguments: str, expected: int = 0):
        stdout = io.StringIO()
        stderr = io.StringIO()
        argv = [*arguments, "--root", str(self.root), "--json"]
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = main(argv)
        self.assertEqual(result, expected, stderr.getvalue() or stdout.getvalue())
        lines = [line for line in stdout.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, stdout.getvalue())
        return json.loads(lines[0])

    def start(self, case_id: str = "case-one"):
        return self.run_cli(
            "start",
            "--case-id",
            case_id,
            "--title",
            "A bounded case",
            "--intent",
            "Use AI without delegating the final decision.",
            "--outcome",
            "Create one inspected reversible artifact.",
            "--success",
            "The artifact exists only after human confirmation and can be undone.",
            "--value",
            "Human retains final decision authority.",
            "--value",
            "Private context is not published by default.",
            "--constraint",
            "Actions stay inside the case work directory.",
            "--exclusion",
            "No autonomous external action.",
            "--actor",
            "human",
        )

    def start_with_framing_provenance(self, case_id: str = "case-one"):
        return self.run_cli(
            "start",
            "--case-id",
            case_id,
            "--title",
            "A bounded case",
            "--intent",
            "Use AI without delegating the final decision.",
            "--outcome",
            "Create one inspected reversible artifact.",
            "--success",
            "The artifact exists only after human confirmation and can be undone.",
            "--value",
            "Human retains final decision authority.",
            "--constraint",
            "Actions stay inside the case work directory.",
            "--exclusion",
            "No autonomous external action.",
            "--raw-human-input-verbatim",
            "  сделай один проверяемый файл, решение оставь мне  ",
            "--framing-author",
            "ai",
            "--recorded-by",
            "ai",
            "--actor",
            "human",
        )

    def reach_challenged(self, case_id: str = "case-one", framing_provenance: bool = False) -> None:
        if framing_provenance:
            self.start_with_framing_provenance(case_id)
        else:
            self.start(case_id)
        self.run_cli(
            "evidence",
            "--type",
            "fact",
            "--text",
            "A local case work directory exists.",
            "--source",
            "doctor",
            "--actor",
            "external",
        )
        self.run_cli(
            "route",
            "--name",
            "bounded-write",
            "--rationale",
            "Write only inside the isolated work directory.",
            "--actor",
            "ai",
        )
        self.run_cli(
            "counterargument",
            "--text",
            "A write without explicit approval would transfer authority.",
            "--actor",
            "ai",
        )

    def reach_tested(self, case_id: str = "case-one", framing_provenance: bool = False) -> None:
        self.reach_challenged(case_id, framing_provenance)
        planned = self.run_cli(
            "test",
            "--plan",
            "--claim",
            "The action is contained and reversible.",
            "--method",
            "Preview the path and retain previous bytes.",
            "--success-criterion",
            "No path escape and a valid backup strategy.",
            "--actor",
            "ai",
        )["data"]["entry"]
        self.run_cli(
            "test",
            "--record",
            planned["id"],
            "--result",
            "passed",
            "--finding",
            "The guardrails held.",
            "--actor",
            "external",
        )

    def preview_action(self, path: str, content: str):
        result = self.run_cli(
            "preview",
            "--type",
            "write_text_file",
            "--path",
            path,
            "--content",
            content,
        )
        return result["data"]["preview"]

    def preview_export(
        self,
        format_name: str = "both",
        output_dir: Optional[Path] = None,
        redact: bool = True,
        confirm_sensitive: bool = False,
    ):
        arguments = ["export", "--preview", "--format", format_name, "--actor", "ai"]
        if output_dir is not None:
            arguments.extend(["--output-dir", str(output_dir)])
        if not redact:
            arguments.append("--no-redact")
        if confirm_sensitive:
            arguments.append("--confirm-sensitive")
        return self.run_cli(*arguments)["data"]["preview"]

    def approved_export(
        self,
        format_name: str = "both",
        output_dir: Optional[Path] = None,
        redact: bool = True,
        confirm_sensitive: bool = False,
    ):
        preview = self.preview_export(format_name, output_dir, redact, confirm_sensitive=not redact)
        arguments = [
            "export",
            "--format",
            format_name,
            "--actor",
            "ai",
            "--approve-export-hash",
            preview["export_hash"],
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "approve",
            "--confirm-human",
        ]
        if output_dir is not None:
            arguments.extend(["--output-dir", str(output_dir)])
        if not redact:
            arguments.append("--no-redact")
        if confirm_sensitive:
            arguments.append("--confirm-sensitive")
        return self.run_cli(*arguments)

    def decide(self, action_hash: str):
        return self.run_cli(
            "decide",
            "--human-statement",
            "I choose the bounded artifact after reviewing the critique.",
            "--choice",
            "Create the bounded artifact.",
            "--rationale",
            "The bounded test passed.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique correctly requires exact authorization before action.",
            "--self-observation",
            "The bounded action preserves my intended outcome and constraints.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--approve-action-hash",
            action_hash,
            "--actor",
            "human",
            "--confirm-human",
        )

    def preview_decision_v3(self, action_hash: str, rationale: str = "The bounded test passed."):
        return self.run_cli(
            "decision-preview",
            "--normalized-decision",
            "Create the bounded artifact.",
            "--packet-author",
            "ai",
            "--rationale",
            rationale,
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique correctly requires exact authorization before action.",
            "--self-observation",
            "The bounded action preserves the intended outcome and constraints.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--approve-action-hash",
            action_hash,
        )

    def decide_v3(self, action_hash: str, packet_hash: str, utterance: str = "подтверждаю"):
        return self.run_cli(
            "decide",
            "--human-utterance-verbatim",
            utterance,
            "--normalized-decision",
            "Create the bounded artifact.",
            "--packet-author",
            "ai",
            "--approve-decision-packet-hash",
            packet_hash,
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--rationale",
            "The bounded test passed.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique correctly requires exact authorization before action.",
            "--self-observation",
            "The bounded action preserves the intended outcome and constraints.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--approve-action-hash",
            action_hash,
            "--confirm-human",
        )

    def reach_observed_v3(self):
        self.reach_tested(framing_provenance=True)
        action = self.preview_action("decision-v3.txt", "approved\n")
        packet = self.preview_decision_v3(action["action_hash"])["data"]
        self.decide_v3(action["action_hash"], packet["presented_packet_hash"])
        self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "decision-v3.txt",
            "--content",
            "approved\n",
            "--actor",
            "ai",
        )
        self.run_cli(
            "observe",
            "--text",
            "The approved artifact exists.",
            "--outcome",
            "expected",
            "--actor",
            "external",
        )

    def test_full_cycle_and_hash_chain(self) -> None:
        self.reach_tested()
        preview = self.preview_action("result.txt", "bounded result\n")
        self.assertTrue(preview["dry_run"])
        self.assertEqual(preview["action_spec"]["path"], "result.txt")
        self.decide(preview["action_hash"])
        target = self.root / "cases" / "case-one" / "work" / "result.txt"
        self.assertFalse(target.exists())

        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "result.txt",
            "--content",
            "bounded result\n",
            "--actor",
            "ai",
        )
        self.assertEqual(action["data"]["action"]["authorized_by_decision_id"], "decision-0001")
        self.assertEqual(action["data"]["action"]["executed_by"]["kind"], "ai")
        self.assertNotIn("confirmed_by", action["data"]["action"])
        self.assertEqual(target.read_text(encoding="utf-8"), "bounded result\n")

        self.run_cli(
            "observe",
            "--text",
            "The artifact was created only after confirmation.",
            "--outcome",
            "expected",
            "--actor",
            "human",
        )
        self.run_cli(
            "revise-rule",
            "--old",
            "Let a useful model write anywhere.",
            "--new",
            "Allow only previewed and reversible writes in the case work directory.",
            "--reason",
            "Containment preserves human authority.",
            "--actor",
            "human",
            "--confirm-human",
        )
        status = self.run_cli("status", "--summary")
        self.assertEqual(status["data"]["stage"], "revised")
        self.assertEqual(status["data"]["counts"]["actions"], 1)
        doctor = self.run_cli("doctor")
        self.assertTrue(doctor["data"]["healthy"])
        self.assertTrue(doctor["data"]["checks"]["current_case"]["valid"])

        events_path = self.root / "cases" / "case-one" / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([event["sequence"] for event in events], list(range(1, len(events) + 1)))
        self.assertEqual({event["actor"]["kind"] for event in events} & {"human", "ai", "external"}, {"human", "ai", "external"})

    def test_invalid_transition(self) -> None:
        self.start()
        failure = self.run_cli(
            "route",
            "--name",
            "too-early",
            "--rationale",
            "There is no evidence yet.",
            expected=2,
        )
        self.assertFalse(failure["ok"])
        self.assertEqual(failure["error"]["code"], "invalid_transition")
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "framed")

    def test_framing_provenance_separates_raw_human_input_from_ai_normalization(self) -> None:
        self.start_with_framing_provenance()
        state = self.run_cli("status")["data"]
        raw = "  сделай один проверяемый файл, решение оставь мне  "

        self.assertEqual(state["framing_contract_version"], 2)
        self.assertEqual(state["raw_human_input_verbatim"], raw)
        self.assertEqual(
            state["raw_human_input_sha256"],
            hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(state["framing_packet"]["normalized_framing"]["authored_by"], "ai")
        self.assertEqual(state["framing_recorded_by"], "ai")
        self.assertEqual(
            state["framing_packet_hash"],
            hashlib.sha256(
                json.dumps(
                    state["framing_packet"],
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest(),
        )
        events = [
            json.loads(line)
            for line in (self.root / "cases" / "case-one" / "events.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(events[0]["actor"]["kind"], "ai")
        self.assertNotEqual(
            state["raw_human_input_verbatim"].strip(),
            state["framing_packet"]["normalized_framing"]["intention"],
        )

    def test_framing_provenance_requires_raw_source_author_and_recorder_together(self) -> None:
        failure = self.run_cli(
            "start",
            "--case-id",
            "case-one",
            "--title",
            "A bounded case",
            "--intent",
            "Normalized by AI.",
            "--outcome",
            "One artifact.",
            "--success",
            "One result.",
            "--framing-author",
            "ai",
            "--actor",
            "human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "incomplete_framing_provenance")
        self.assertFalse((self.root / "cases" / "case-one").exists())

    def test_provenance_sensitive_input_never_defaults_to_human(self) -> None:
        missing_start_actor = self.run_cli(
            "start",
            "--case-id",
            "case-one",
            "--title",
            "A bounded case",
            "--intent",
            "Keep provenance explicit.",
            "--outcome",
            "Create an auditable case.",
            "--success",
            "No omitted author is recorded as human.",
            expected=2,
        )
        self.assertEqual(missing_start_actor["error"]["code"], "usage_error")
        self.assertFalse((self.root / "cases" / "case-one").exists())

        self.start()
        missing_evidence_actor = self.run_cli(
            "evidence",
            "--type",
            "unknown",
            "--text",
            "The source is not yet known.",
            expected=2,
        )
        self.assertEqual(missing_evidence_actor["error"]["code"], "usage_error")
        self.assertEqual(self.run_cli("status")["data"]["evidence"], [])

    def test_observed_coincidence_stays_explicitly_noncausal(self) -> None:
        self.start()
        observation = self.run_cli(
            "evidence",
            "--type",
            "fact",
            "--text",
            "The operator reported that two developments coincided; no causal mechanism was asserted.",
            "--source",
            "verbatim human self-report",
            "--causal-status",
            "observed_coincidence",
            "--actor",
            "human",
        )["data"]["entry"]
        hypothesis = self.run_cli(
            "evidence",
            "--type",
            "hypothesis",
            "--text",
            "A causal relationship could be tested, but is not established.",
            "--source",
            "AI proposal",
            "--causal-status",
            "causal_hypothesis",
            "--actor",
            "ai",
        )["data"]["entry"]

        self.assertEqual(observation["causal_status"], "observed_coincidence")
        self.assertEqual(observation["actor"]["kind"], "human")
        self.assertEqual(hypothesis["causal_status"], "causal_hypothesis")
        self.assertEqual(hypothesis["actor"]["kind"], "ai")
        self.assertNotEqual(observation["id"], hypothesis["id"])

    def test_causal_status_rejects_epistemic_type_substitution(self) -> None:
        self.start()
        failure = self.run_cli(
            "evidence",
            "--type",
            "fact",
            "--text",
            "This is only a proposed mechanism.",
            "--causal-status",
            "causal_hypothesis",
            "--actor",
            "ai",
            expected=2,
        )

        self.assertEqual(failure["error"]["code"], "causal_status_type_mismatch")
        self.assertEqual(self.run_cli("status")["data"]["evidence"], [])

    def test_causal_claim_requires_an_explicit_source(self) -> None:
        self.start()
        failure = self.run_cli(
            "evidence",
            "--type",
            "interpretation",
            "--text",
            "One event caused another.",
            "--causal-status",
            "causal_claim",
            "--actor",
            "ai",
            expected=2,
        )

        self.assertEqual(failure["error"]["code"], "causal_claim_source_required")
        self.assertEqual(self.run_cli("status")["data"]["evidence"], [])

    def test_multiple_routes_before_counterargument(self) -> None:
        self.start()
        framed = self.run_cli("status")
        self.assertEqual(framed["data"]["success_criterion"], "The artifact exists only after human confirmation and can be undone.")
        self.assertEqual(framed["data"]["immutable_values"], [
            "Human retains final decision authority.",
            "Private context is not published by default.",
        ])
        self.assertEqual(framed["data"]["constraints"], ["Actions stay inside the case work directory."])
        self.assertEqual(framed["data"]["exclusions"], ["No autonomous external action."])
        self.run_cli(
            "evidence",
            "--type",
            "unknown",
            "--text",
            "The best route is not known.",
            "--actor",
            "human",
        )
        first = self.run_cli("route", "--name", "route-a", "--rationale", "First bounded route.")
        second = self.run_cli("route", "--name", "route-b", "--rationale", "Alternative bounded route.")
        self.assertEqual(first["data"]["entry"]["id"], "route-0001")
        self.assertEqual(second["data"]["entry"]["id"], "route-0002")
        self.assertEqual(first["data"]["entry"]["status"], "proposed")
        self.assertEqual(second["data"]["entry"]["status"], "proposed")
        state = self.run_cli("status")
        self.assertEqual(len(state["data"]["routes"]), 2)
        self.assertEqual(state["data"]["stage"], "routed")
        events = [json.loads(line) for line in (self.root / "cases" / "case-one" / "events.jsonl").read_text().splitlines()]
        self.assertEqual(events[-1]["type"], "route_proposed")

    def test_reflective_decision_binds_route_critique_and_human_statement(self) -> None:
        self.reach_tested()
        preview = self.preview_action("decision.txt", "approved\n")
        decision = self.decide(preview["action_hash"])["data"]["entry"]
        statement = "I choose the bounded artifact after reviewing the critique."
        self.assertEqual(decision["decision_contract_version"], 2)
        self.assertEqual(decision["human_statement"], statement)
        self.assertEqual(decision["human_statement_sha256"], hashlib.sha256(statement.encode("utf-8")).hexdigest())
        self.assertEqual(decision["normalized_choice"], "Create the bounded artifact.")
        self.assertEqual(decision["selected_route_id"], "route-0001")
        self.assertEqual(decision["critique_review"]["counterargument_id"], "counterargument-0001")
        self.assertEqual(decision["critique_review"]["verdict"], "accepted")
        self.assertTrue(decision["responsibility_acknowledged"])

    def test_decision_v3_separates_verbatim_utterance_ai_packet_recorder_and_authority(self) -> None:
        self.reach_tested(framing_provenance=True)
        action = self.preview_action("decision-v3.txt", "approved\n")
        preview = self.preview_decision_v3(action["action_hash"])["data"]
        utterance = "подтверждаю"

        decision = self.decide_v3(
            action["action_hash"],
            preview["presented_packet_hash"],
            utterance,
        )["data"]["entry"]

        self.assertEqual(decision["decision_contract_version"], 3)
        self.assertEqual(decision["human_utterance_verbatim"], utterance)
        self.assertEqual(
            decision["human_utterance_sha256"],
            hashlib.sha256(utterance.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(
            decision["normalized_decision"],
            {"text": "Create the bounded artifact.", "authored_by": "ai"},
        )
        self.assertEqual(decision["presented_packet"], preview["presented_packet"])
        self.assertEqual(decision["presented_packet_hash"], preview["presented_packet_hash"])
        self.assertEqual(
            decision["approved_via"],
            {
                "type": "verbatim_human_utterance",
                "actor": "human",
                "verdict": "approve",
                "utterance_sha256": decision["human_utterance_sha256"],
                "presented_packet_hash": preview["presented_packet_hash"],
            },
        )
        self.assertEqual(decision["recorded_by"], "ai")
        self.assertEqual(decision["decision_authority"], "human")
        self.assertNotIn("human_statement", decision)
        self.assertNotIn("confirmed_by", decision)

        events = [
            json.loads(line)
            for line in (self.root / "cases" / "case-one" / "events.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(events[-1]["type"], "decision_confirmed")
        self.assertEqual(events[-1]["actor"]["kind"], "ai")

        executed = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "decision-v3.txt",
            "--content",
            "approved\n",
            "--actor",
            "ai",
        )
        self.assertEqual(executed["data"]["action"]["action_hash"], action["action_hash"])

    def test_decision_v3_packet_references_the_fully_shown_action_preview_by_hash(self) -> None:
        self.reach_tested(framing_provenance=True)
        action = self.preview_action("decision-link.txt", "first exact content\n")
        decision_preview = self.preview_decision_v3(action["action_hash"])["data"]
        packet = decision_preview["presented_packet"]
        recomputed_action_hash = hashlib.sha256(
            json.dumps(
                action["action_spec"],
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        self.assertEqual(action["content"], "first exact content\n")
        self.assertEqual(action["preview"], action["content"])
        self.assertEqual(action["action_hash"], recomputed_action_hash)
        self.assertEqual(packet["approved_action_hashes"], [action["action_hash"]])
        self.assertNotIn("action_spec", packet)

        changed_action = self.preview_action("decision-link.txt", "changed exact content\n")
        changed_decision_preview = self.preview_decision_v3(changed_action["action_hash"])["data"]
        self.assertNotEqual(changed_action["action_hash"], action["action_hash"])
        self.assertNotEqual(
            changed_decision_preview["presented_packet_hash"],
            decision_preview["presented_packet_hash"],
        )
        self.assertEqual(
            changed_decision_preview["presented_packet"]["approved_action_hashes"],
            [changed_action["action_hash"]],
        )

    def test_decision_v3_rejects_unpresented_or_changed_packet(self) -> None:
        self.reach_tested(framing_provenance=True)
        action = self.preview_action("decision-v3.txt", "approved\n")
        preview = self.preview_decision_v3(action["action_hash"])["data"]

        failure = self.run_cli(
            "decide",
            "--human-utterance-verbatim",
            "подтверждаю",
            "--normalized-decision",
            "Create the bounded artifact.",
            "--packet-author",
            "ai",
            "--approve-decision-packet-hash",
            "0" * 64,
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--rationale",
            "The bounded test passed.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique correctly requires exact authorization before action.",
            "--self-observation",
            "The bounded action preserves the intended outcome and constraints.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--approve-action-hash",
            action["action_hash"],
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "decision_packet_hash_mismatch")
        self.assertEqual(failure["error"]["details"]["computed_packet_hash"], preview["presented_packet_hash"])
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")

        changed = self.run_cli(
            "decide",
            "--human-utterance-verbatim",
            "подтверждаю",
            "--normalized-decision",
            "Create the bounded artifact.",
            "--packet-author",
            "ai",
            "--approve-decision-packet-hash",
            preview["presented_packet_hash"],
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--rationale",
            "A changed rationale that was never presented.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique correctly requires exact authorization before action.",
            "--self-observation",
            "The bounded action preserves the intended outcome and constraints.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--approve-action-hash",
            action["action_hash"],
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(changed["error"]["code"], "decision_packet_hash_mismatch")

    def test_decision_v3_rejects_conflated_or_nonhuman_authority(self) -> None:
        self.reach_tested(framing_provenance=True)
        action = self.preview_action("decision-v3.txt", "approved\n")
        preview = self.preview_decision_v3(action["action_hash"])["data"]

        for flag, value in (("--approval-actor", "ai"), ("--decision-authority", "ai")):
            arguments = [
                "decide",
                "--human-utterance-verbatim",
                "подтверждаю",
                "--normalized-decision",
                "Create the bounded artifact.",
                "--packet-author",
                "ai",
                "--approve-decision-packet-hash",
                preview["presented_packet_hash"],
                "--approval-actor",
                "human",
                "--recorded-by",
                "ai",
                "--decision-authority",
                "human",
                "--human-verdict",
                "approve",
                "--rationale",
                "The bounded test passed.",
                "--select-route",
                "route-0001",
                "--counterargument",
                "counterargument-0001",
                "--critique-verdict",
                "accepted",
                "--critique-reason",
                "The critique correctly requires exact authorization before action.",
                "--self-observation",
                "The bounded action preserves the intended outcome and constraints.",
                "--accept-responsibility",
                "--allow-action",
                "write_text_file",
                "--approve-action-hash",
                action["action_hash"],
                "--confirm-human",
            ]
            arguments[arguments.index(flag) + 1] = value
            failure = self.run_cli(*arguments, expected=2)
            self.assertEqual(failure["error"]["code"], "human_decision_authority_required")
            self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")

    def test_decision_v3_does_not_infer_approval_from_free_form_words(self) -> None:
        self.reach_tested(framing_provenance=True)
        action = self.preview_action("decision-v3.txt", "approved\n")
        preview = self.preview_decision_v3(action["action_hash"])["data"]
        base = [
            "decide",
            "--human-utterance-verbatim",
            "нет, не подтверждаю",
            "--normalized-decision",
            "Create the bounded artifact.",
            "--packet-author",
            "ai",
            "--approve-decision-packet-hash",
            preview["presented_packet_hash"],
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--rationale",
            "The bounded test passed.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique correctly requires exact authorization before action.",
            "--self-observation",
            "The bounded action preserves the intended outcome and constraints.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--approve-action-hash",
            action["action_hash"],
            "--confirm-human",
        ]

        missing_verdict = self.run_cli(*base, expected=2)
        self.assertEqual(missing_verdict["error"]["code"], "incomplete_provenance_packet")
        rejected = self.run_cli(*base, "--human-verdict", "reject", expected=2)
        self.assertEqual(rejected["error"]["code"], "decision_not_approved")
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")

    def test_decision_v3_rejects_nonexact_utterance_with_approve_verdict(self) -> None:
        self.reach_tested(framing_provenance=True)
        action = self.preview_action("decision-v3.txt", "approved\n")
        preview = self.preview_decision_v3(action["action_hash"])["data"]

        for utterance in ("нет, не подтверждаю", "подтверждаю действуй"):
            with self.subTest(utterance=utterance):
                failure = self.run_cli(
                    "decide",
                    "--human-utterance-verbatim",
                    utterance,
                    "--normalized-decision",
                    "Create the bounded artifact.",
                    "--packet-author",
                    "ai",
                    "--approve-decision-packet-hash",
                    preview["presented_packet_hash"],
                    "--approval-actor",
                    "human",
                    "--recorded-by",
                    "ai",
                    "--decision-authority",
                    "human",
                    "--human-verdict",
                    "approve",
                    "--rationale",
                    "The bounded test passed.",
                    "--select-route",
                    "route-0001",
                    "--counterargument",
                    "counterargument-0001",
                    "--critique-verdict",
                    "accepted",
                    "--critique-reason",
                    "The critique correctly requires exact authorization before action.",
                    "--self-observation",
                    "The bounded action preserves the intended outcome and constraints.",
                    "--accept-responsibility",
                    "--allow-action",
                    "write_text_file",
                    "--approve-action-hash",
                    action["action_hash"],
                    "--confirm-human",
                    expected=2,
                )
                self.assertEqual(failure["error"]["code"], "human_approval_utterance_mismatch")
                self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")

    def test_v3_decision_requires_provenance_aware_framing_but_legacy_case_remains_readable(self) -> None:
        self.reach_tested()
        legacy_state = self.run_cli("status")["data"]
        self.assertNotIn("framing_contract_version", legacy_state)
        action = self.preview_action("legacy-v3.txt", "blocked\n")

        failure = self.run_cli(
            "decision-preview",
            "--normalized-decision",
            "Create the bounded artifact.",
            "--packet-author",
            "ai",
            "--rationale",
            "The bounded test passed.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique correctly requires exact authorization before action.",
            "--self-observation",
            "The bounded action preserves the intended outcome and constraints.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--approve-action-hash",
            action["action_hash"],
            expected=2,
        )

        self.assertEqual(failure["error"]["code"], "v3_framing_provenance_required")
        readable = self.run_cli("status", "--summary")["data"]
        self.assertEqual(readable["stage"], "tested")
        self.assertFalse(readable["decision_confirmed"])

    def test_rule_revision_v2_separates_ai_wording_human_approval_and_recorder(self) -> None:
        self.reach_observed_v3()
        preview = self.run_cli(
            "rule-preview",
            "--old",
            "Treat normalized wording as verbatim.",
            "--new",
            "Separate exact utterance from AI-authored normalization.",
            "--reason",
            "The operator found a provenance error.",
            "--rule-author",
            "ai",
        )["data"]
        utterance = "подтверждаю"

        revision = self.run_cli(
            "revise-rule",
            "--old",
            "Treat normalized wording as verbatim.",
            "--new",
            "Separate exact utterance from AI-authored normalization.",
            "--reason",
            "The operator found a provenance error.",
            "--rule-author",
            "ai",
            "--human-utterance-verbatim",
            utterance,
            "--approve-rule-packet-hash",
            preview["rule_revision_packet_hash"],
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--confirm-human",
        )["data"]["entry"]

        self.assertEqual(revision["rule_revision_contract_version"], 2)
        self.assertEqual(revision["old"], "Treat normalized wording as verbatim.")
        self.assertEqual(revision["new"], "Separate exact utterance from AI-authored normalization.")
        self.assertEqual(revision["reason"], "The operator found a provenance error.")
        self.assertEqual(revision["authored_by"], "ai")
        self.assertEqual(revision["human_utterance_verbatim"], utterance)
        self.assertEqual(revision["rule_revision_packet"], preview["rule_revision_packet"])
        self.assertEqual(revision["rule_revision_packet_hash"], preview["rule_revision_packet_hash"])
        self.assertEqual(revision["approved_via"]["actor"], "human")
        self.assertEqual(revision["recorded_by"], "ai")
        self.assertEqual(revision["decision_authority"], "human")
        self.assertNotIn("confirmed_by", revision)
        events = [
            json.loads(line)
            for line in (self.root / "cases" / "case-one" / "events.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(events[-1]["type"], "rule_revised")
        self.assertEqual(events[-1]["actor"]["kind"], "ai")

    def test_rule_revision_v2_rejects_unpresented_change(self) -> None:
        self.reach_observed_v3()
        preview = self.run_cli(
            "rule-preview",
            "--old",
            "Old rule.",
            "--new",
            "Presented rule.",
            "--reason",
            "Presented reason.",
            "--rule-author",
            "ai",
        )["data"]
        failure = self.run_cli(
            "revise-rule",
            "--old",
            "Old rule.",
            "--new",
            "Changed after approval.",
            "--reason",
            "Presented reason.",
            "--rule-author",
            "ai",
            "--human-utterance-verbatim",
            "подтверждаю",
            "--approve-rule-packet-hash",
            preview["rule_revision_packet_hash"],
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "rule_revision_packet_hash_mismatch")
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "observed")

    def test_rule_revision_does_not_infer_approval_from_free_form_words(self) -> None:
        self.reach_observed_v3()
        preview = self.run_cli(
            "rule-preview",
            "--old",
            "Old rule.",
            "--new",
            "New rule.",
            "--reason",
            "Observed mismatch.",
            "--rule-author",
            "ai",
        )["data"]
        failure = self.run_cli(
            "revise-rule",
            "--old",
            "Old rule.",
            "--new",
            "New rule.",
            "--reason",
            "Observed mismatch.",
            "--rule-author",
            "ai",
            "--human-utterance-verbatim",
            "нет, не подтверждаю",
            "--approve-rule-packet-hash",
            preview["rule_revision_packet_hash"],
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "reject",
            "--confirm-human",
            expected=2,
        )

        self.assertEqual(failure["error"]["code"], "rule_revision_not_approved")
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "observed")

    def test_rule_revision_v2_rejects_nonexact_utterance_with_approve_verdict(self) -> None:
        self.reach_observed_v3()
        preview = self.run_cli(
            "rule-preview",
            "--old",
            "Old rule.",
            "--new",
            "New rule.",
            "--reason",
            "Observed mismatch.",
            "--rule-author",
            "ai",
        )["data"]

        for utterance in ("нет, не подтверждаю", "подтверждаю правило"):
            with self.subTest(utterance=utterance):
                failure = self.run_cli(
                    "revise-rule",
                    "--old",
                    "Old rule.",
                    "--new",
                    "New rule.",
                    "--reason",
                    "Observed mismatch.",
                    "--rule-author",
                    "ai",
                    "--human-utterance-verbatim",
                    utterance,
                    "--approve-rule-packet-hash",
                    preview["rule_revision_packet_hash"],
                    "--approval-actor",
                    "human",
                    "--recorded-by",
                    "ai",
                    "--decision-authority",
                    "human",
                    "--human-verdict",
                    "approve",
                    "--confirm-human",
                    expected=2,
                )
                self.assertEqual(failure["error"]["code"], "human_approval_utterance_mismatch")
                self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "observed")

    def test_reflective_decision_rejects_incomplete_packet(self) -> None:
        self.reach_tested()
        failure = self.run_cli(
            "decide",
            "--choice",
            "Create it.",
            "--rationale",
            "The test passed.",
            "--actor",
            "human",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "incomplete_decision_packet")
        self.assertIn("human_statement", failure["error"]["details"]["missing"])
        self.assertIn("responsibility_acknowledged", failure["error"]["details"]["missing"])

    def test_reflective_decision_rejects_counterargument_for_another_route(self) -> None:
        self.start()
        self.run_cli(
            "evidence",
            "--type",
            "unknown",
            "--text",
            "The best route is not known.",
            "--actor",
            "human",
        )
        self.run_cli("route", "--name", "route-a", "--rationale", "First route.")
        self.run_cli("route", "--name", "route-b", "--rationale", "Second route.")
        self.run_cli("counterargument", "--text", "Challenge route A.", "--target", "route-0001")
        planned = self.run_cli(
            "test",
            "--plan",
            "--claim",
            "A route can be checked.",
            "--method",
            "Run a bounded test.",
            "--success-criterion",
            "The result is recorded.",
            "--actor",
            "ai",
        )["data"]["entry"]
        self.run_cli(
            "test",
            "--record",
            planned["id"],
            "--result",
            "passed",
            "--finding",
            "Recorded.",
            "--actor",
            "external",
        )
        failure = self.run_cli(
            "decide",
            "--human-statement",
            "I choose route B.",
            "--choice",
            "Choose route B.",
            "--rationale",
            "It fits the outcome.",
            "--select-route",
            "route-0002",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "rejected",
            "--critique-reason",
            "It addresses another route.",
            "--self-observation",
            "I compared the route with my intended outcome.",
            "--accept-responsibility",
            "--actor",
            "human",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "counterargument_route_mismatch")

    def test_decision_gate(self) -> None:
        self.reach_tested()
        failure = self.run_cli(
            "decide",
            "--choice",
            "Create it.",
            "--rationale",
            "The test passed.",
            "--actor",
            "human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "human_confirmation_required")
        state = self.run_cli("status")
        self.assertIsNone(state["data"]["decision"])
        self.assertEqual(state["data"]["stage"], "tested")

    def test_test_plan_result_chronology_and_premature_decide(self) -> None:
        self.reach_challenged()
        no_plan = self.run_cli(
            "test",
            "--record",
            "test-0001",
            "--result",
            "passed",
            "--finding",
            "This result has no prior plan.",
            "--actor",
            "external",
            expected=2,
        )
        self.assertEqual(no_plan["error"]["code"], "invalid_transition")

        bypass = self.run_cli(
            "test",
            "--plan",
            "--claim",
            "A predeclared claim.",
            "--method",
            "A predeclared method.",
            "--success-criterion",
            "A predeclared threshold.",
            "--result",
            "passed",
            "--finding",
            "A same-call result must not be accepted.",
            "--actor",
            "ai",
            expected=2,
        )
        self.assertEqual(bypass["error"]["code"], "usage_error")

        planned = self.run_cli(
            "test",
            "--plan",
            "--claim",
            "The preview exposes the exact action.",
            "--method",
            "Compare visible content, path, and content hash.",
            "--success-criterion",
            "All fields match before approval.",
            "--actor",
            "ai",
        )["data"]["entry"]
        self.assertEqual(planned["status"], "planned")
        self.assertIsNone(planned["result"])
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "test_planned")

        premature = self.run_cli(
            "decide",
            "--choice",
            "Decide before observing the test.",
            "--rationale",
            "This must be rejected.",
            "--actor",
            "human",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(premature["error"]["code"], "invalid_transition")

        recorded = self.run_cli(
            "test",
            "--record",
            planned["id"],
            "--result",
            "passed",
            "--finding",
            "Visible content, path, and hash matched.",
            "--actor",
            "external",
        )["data"]["entry"]
        self.assertEqual(recorded["status"], "recorded")
        self.assertEqual(recorded["result"], "passed")
        self.assertEqual(recorded["recorded_by"]["kind"], "external")
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")

    def test_preview_exposes_full_content_and_enforces_size_limit(self) -> None:
        self.start()
        content = "visible-line-" * 80
        preview = self.preview_action("inspect.txt", content)
        self.assertEqual(preview["content"], content)
        self.assertEqual(preview["preview"], content)
        self.assertEqual(preview["bytes"], len(content.encode("utf-8")))
        self.assertEqual(preview["maximum_bytes"], 64 * 1024)

        too_large = "x" * ((64 * 1024) + 1)
        failure = self.run_cli(
            "preview",
            "--type",
            "write_text_file",
            "--path",
            "too-large.txt",
            "--content",
            too_large,
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "action_too_large")
        self.assertEqual(failure["error"]["details"]["maximum_bytes"], 64 * 1024)
        self.assertFalse((self.root / "cases" / "case-one" / "work" / "too-large.txt").exists())

    def test_content_file_is_bounded_to_regular_file_inside_case_workdir(self) -> None:
        self.start()
        workdir = self.root / "cases" / "case-one" / "work"
        source = workdir / "approved-source.txt"
        source.write_text("bounded source\n", encoding="utf-8")

        preview = self.run_cli(
            "preview",
            "--type",
            "write_text_file",
            "--path",
            "result.txt",
            "--content-file",
            "approved-source.txt",
        )["data"]["preview"]

        self.assertEqual(preview["content"], "bounded source\n")
        self.assertEqual(preview["content_source"], "case-workdir:approved-source.txt")

    def test_content_file_rejects_external_path_symlink_fifo_and_oversize_input(self) -> None:
        self.start()
        workdir = self.root / "cases" / "case-one" / "work"
        outside = Path(self.temporary.name) / "outside-secret.txt"
        outside.write_text("synthetic outside secret\n", encoding="utf-8")

        external = self.run_cli(
            "preview",
            "--type",
            "write_text_file",
            "--path",
            "result.txt",
            "--content-file",
            str(outside),
            expected=2,
        )
        self.assertEqual(external["error"]["code"], "unsafe_content_source")

        link = workdir / "linked-source.txt"
        link.symlink_to(outside)
        symlink = self.run_cli(
            "preview",
            "--type",
            "write_text_file",
            "--path",
            "result.txt",
            "--content-file",
            link.name,
            expected=2,
        )
        self.assertEqual(symlink["error"]["code"], "unsafe_content_source")

        oversized = workdir / "oversized-source.txt"
        oversized.write_bytes(b"x" * ((64 * 1024) + 1))
        too_large = self.run_cli(
            "preview",
            "--type",
            "write_text_file",
            "--path",
            "result.txt",
            "--content-file",
            oversized.name,
            expected=2,
        )
        self.assertEqual(too_large["error"]["code"], "action_too_large")

        fifo = workdir / "blocking-source.fifo"
        os.mkfifo(fifo)
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "operator_method",
                "preview",
                "--type",
                "write_text_file",
                "--path",
                "result.txt",
                "--content-file",
                fifo.name,
                "--case",
                "case-one",
                "--root",
                str(self.root),
                "--json",
            ],
            cwd=str(Path(__file__).resolve().parents[1]),
            env=environment,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        self.assertEqual(completed.returncode, 2, completed.stderr or completed.stdout)
        fifo_result = json.loads(completed.stdout)
        self.assertEqual(fifo_result["error"]["code"], "unsafe_content_source")

    def test_action_gate_and_path_boundary(self) -> None:
        self.reach_tested()
        preview = self.preview_action("blocked.txt", "must not exist")
        target = self.root / "cases" / "case-one" / "work" / "blocked.txt"
        failure = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "blocked.txt",
            "--content",
            "must not exist",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "invalid_transition")
        self.assertFalse(target.exists())
        self.decide(preview["action_hash"])

        escape = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "../../escape.txt",
            "--content",
            "must not escape",
            expected=2,
        )
        self.assertEqual(escape["error"]["code"], "unsafe_path")
        self.assertFalse((self.root / "escape.txt").exists())

    def test_parent_symlink_swap_cannot_escape_workdir(self) -> None:
        self.reach_tested()
        workdir = self.root / "cases" / "case-one" / "work"
        parent = workdir / "swapped-parent"
        outside = Path(self.temporary.name) / "outside"
        parent.mkdir()
        outside.mkdir()
        preview = self.preview_action("swapped-parent/escaped.txt", "must stay contained\n")
        self.decide(preview["action_hash"])

        from operator_method import service as service_module

        original_write = service_module.atomic_write_bytes

        def swap_parent_before_write(path: Path, value: bytes, **kwargs) -> None:
            if path.name == "escaped.txt":
                parent.rmdir()
                parent.symlink_to(outside, target_is_directory=True)
            original_write(path, value, **kwargs)

        with mock.patch.object(service_module, "atomic_write_bytes", side_effect=swap_parent_before_write):
            failure = self.run_cli(
                "act",
                "--type",
                "write_text_file",
                "--path",
                "swapped-parent/escaped.txt",
                "--content",
                "must stay contained\n",
                "--actor",
                "ai",
                expected=3,
            )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertFalse((outside / "escaped.txt").exists())
        state = CaseStore(self.root).load("case-one")
        self.assertEqual(state["stage"], "decided")
        self.assertEqual(state["actions"], [])

    def test_target_appearing_after_internal_preview_is_not_overwritten(self) -> None:
        self.reach_tested()
        preview = self.preview_action("late-target.txt", "approved content\n")
        self.decide(preview["action_hash"])
        target = self.root / "cases" / "case-one" / "work" / "late-target.txt"

        from operator_method import service as service_module

        original_write = service_module.atomic_write_bytes

        def create_target_before_write(path: Path, value: bytes, **kwargs) -> None:
            if path.name == "late-target.txt":
                target.write_text("unapproved intervening content\n", encoding="utf-8")
            original_write(path, value, **kwargs)

        with mock.patch.object(service_module, "atomic_write_bytes", side_effect=create_target_before_write):
            failure = self.run_cli(
                "act",
                "--type",
                "write_text_file",
                "--path",
                "late-target.txt",
                "--content",
                "approved content\n",
                "--actor",
                "ai",
                expected=3,
            )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertEqual(target.read_text(encoding="utf-8"), "unapproved intervening content\n")
        state = CaseStore(self.root).load("case-one")
        self.assertEqual(state["stage"], "decided")
        self.assertEqual(state["actions"], [])

    def test_case_parent_symlink_swap_cannot_create_outside_store(self) -> None:
        outside = Path(self.temporary.name) / "outside-cases"
        outside.mkdir()

        from operator_method import storage as storage_module

        original_create = storage_module.create_private_directory

        def swap_cases_before_create(path: Path) -> None:
            cases = self.root / "cases"
            if path.name == "case-one":
                cases.rename(self.root / "cases-original")
                cases.symlink_to(outside, target_is_directory=True)
            original_create(path)

        with mock.patch.object(storage_module, "create_private_directory", side_effect=swap_cases_before_create):
            failure = self.run_cli(
                "start",
                "--case-id",
                "case-one",
                "--title",
                "A bounded case",
                "--intent",
                "Keep case creation contained.",
                "--outcome",
                "Create a local case only.",
                "--success",
                "No directory is created outside the selected store.",
                "--actor",
                "human",
                expected=3,
            )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertFalse((outside / "case-one").exists())
        self.assertFalse((self.root / "current.json").exists())

    def test_event_log_symlink_swap_cannot_append_outside_case(self) -> None:
        self.start()
        event_path = self.root / "cases" / "case-one" / "events.jsonl"
        outside = Path(self.temporary.name) / "outside-events.jsonl"
        outside.write_text("outside must remain unchanged\n", encoding="utf-8")

        from operator_method import storage as storage_module

        original_append = storage_module.append_line_bytes

        def swap_log_before_append(path: Path, value: bytes) -> None:
            event_path.unlink()
            event_path.symlink_to(outside)
            original_append(path, value)

        with mock.patch.object(storage_module, "append_line_bytes", side_effect=swap_log_before_append):
            failure = self.run_cli(
                "evidence",
                "--type",
                "fact",
                "--text",
                "This event must not escape the case.",
                "--actor",
                "ai",
                expected=3,
            )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside must remain unchanged\n")

    def test_internal_hard_links_are_replaced_without_mutating_other_link(self) -> None:
        self.start()
        case_dir = self.root / "cases" / "case-one"
        event_path = case_dir / "events.jsonl"
        state_path = case_dir / "state.json"
        outside_event = Path(self.temporary.name) / "outside-events-hardlink.jsonl"
        outside_state = Path(self.temporary.name) / "outside-state-hardlink.json"
        os.link(event_path, outside_event)
        os.link(state_path, outside_state)
        original_event = outside_event.read_bytes()
        original_state = outside_state.read_bytes()

        self.run_cli(
            "evidence",
            "--type",
            "fact",
            "--text",
            "The local entries can be replaced without mutating another hard link.",
            "--actor",
            "external",
        )

        self.assertEqual(outside_event.read_bytes(), original_event)
        self.assertEqual(outside_state.read_bytes(), original_state)
        self.assertNotEqual(event_path.read_bytes(), original_event)
        self.assertNotEqual(state_path.read_bytes(), original_state)
        self.assertEqual(event_path.stat().st_nlink, 1)
        self.assertEqual(state_path.stat().st_nlink, 1)

    def test_state_symlink_is_not_followed(self) -> None:
        self.start()
        state_path = self.root / "cases" / "case-one" / "state.json"
        outside = Path(self.temporary.name) / "outside-state.json"
        outside.write_bytes(state_path.read_bytes())
        state_path.unlink()
        state_path.symlink_to(outside)

        failure = self.run_cli("status", expected=2)

        self.assertEqual(failure["error"]["code"], "invalid_state")

    def test_event_log_symlink_is_not_followed(self) -> None:
        self.start()
        event_path = self.root / "cases" / "case-one" / "events.jsonl"
        outside = Path(self.temporary.name) / "outside-events-source.jsonl"
        outside.write_bytes(event_path.read_bytes())
        event_path.unlink()
        event_path.symlink_to(outside)

        failure = self.run_cli("status", expected=3)

        self.assertEqual(failure["error"]["code"], "io_error")

    def test_legacy_decision_still_requires_execution_confirmation(self) -> None:
        self.reach_tested()
        legacy_action_spec = {
            "type": "write_text_file",
            "path": "legacy.txt",
            "content_sha256": hashlib.sha256(b"legacy-compatible\n").hexdigest(),
        }
        legacy_action_hash = hashlib.sha256(
            json.dumps(legacy_action_spec, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        store = CaseStore(self.root)
        state = store.load("case-one")
        legacy_decision = {
            "id": "decision-0001",
            "choice": "Create the legacy bounded artifact.",
            "rationale": "Compatibility fixture for a previously stored decision.",
            "allowed_actions": ["write_text_file"],
            "approved_action_hashes": [legacy_action_hash],
            "actor": {"kind": "human"},
            "confirmed_by": "human",
            "confirmed_at": "legacy-fixture",
        }
        state["decision"] = legacy_decision
        state["stage"] = "decided"
        store.record(state, "decision_confirmed", "human", legacy_decision)

        target = self.root / "cases" / "case-one" / "work" / "legacy.txt"
        failure = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "legacy.txt",
            "--content",
            "legacy-compatible\n",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "human_confirmation_required")
        self.assertFalse(target.exists())

        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "legacy.txt",
            "--content",
            "legacy-compatible\n",
            "--confirm-human",
        )["data"]["action"]
        self.assertEqual(action["confirmed_by"], "human")
        self.assertEqual(target.read_text(encoding="utf-8"), "legacy-compatible\n")

    def test_action_requires_explicit_decision_authorization(self) -> None:
        self.reach_tested()
        self.run_cli(
            "decide",
            "--human-statement",
            "I choose to keep this case read-only.",
            "--choice",
            "Keep the case read-only.",
            "--rationale",
            "No write action has been explicitly authorized.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique supports refusing an unbound write.",
            "--self-observation",
            "A read-only decision preserves the current boundary.",
            "--accept-responsibility",
            "--actor",
            "human",
            "--confirm-human",
        )
        target = self.root / "cases" / "case-one" / "work" / "unauthorized.txt"
        failure = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "unauthorized.txt",
            "--content",
            "must not exist",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "action_not_authorized")
        self.assertFalse(target.exists())

    def test_action_is_reversible(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "reversible.txt"
        target.write_text("before\n", encoding="utf-8")
        preview = self.preview_action("reversible.txt", "after\n")
        self.assertTrue(preview["would_overwrite"])
        self.decide(preview["action_hash"])
        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "reversible.txt",
            "--content",
            "after\n",
            "--confirm-human",
        )
        action_id = action["data"]["action"]["id"]
        self.assertEqual(target.read_text(encoding="utf-8"), "after\n")
        self.run_cli("act", "--undo", action_id, "--confirm-human")
        self.assertEqual(target.read_text(encoding="utf-8"), "before\n")

    def test_action_and_undo_preserve_existing_file_mode(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "mode-preserved.txt"
        target.write_text("before\n", encoding="utf-8")
        os.chmod(target, 0o440)
        preview = self.preview_action("mode-preserved.txt", "after\n")
        self.decide(preview["action_hash"])

        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "mode-preserved.txt",
            "--content",
            "after\n",
            "--actor",
            "ai",
        )["data"]["action"]

        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o440)
        self.run_cli("act", "--undo", action["id"], "--confirm-human")
        self.assertEqual(target.read_text(encoding="utf-8"), "before\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o440)

    def test_action_preserves_special_posix_mode_bits(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "special-mode.txt"
        target.write_text("before\n", encoding="utf-8")
        os.chmod(target, 0o4755)
        preview = self.preview_action("special-mode.txt", "after\n")
        self.decide(preview["action_hash"])

        self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "special-mode.txt",
            "--content",
            "after\n",
            "--actor",
            "ai",
        )

        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o4755)

    def test_action_hash_binds_previewed_target_mode(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "mode-bound.txt"
        target.write_text("before\n", encoding="utf-8")
        os.chmod(target, 0o600)
        preview = self.preview_action("mode-bound.txt", "after\n")
        self.assertEqual(preview["action_spec"]["expected_before_mode"], 0o600)
        self.decide(preview["action_hash"])
        os.chmod(target, 0o666)

        failure = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "mode-bound.txt",
            "--content",
            "after\n",
            "--actor",
            "ai",
            expected=2,
        )

        self.assertEqual(failure["error"]["code"], "action_hash_mismatch")
        self.assertEqual(target.read_text(encoding="utf-8"), "before\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o666)

    def test_target_mode_changed_after_internal_preview_is_not_overwritten(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "late-mode.txt"
        target.write_text("before\n", encoding="utf-8")
        os.chmod(target, 0o600)
        preview = self.preview_action("late-mode.txt", "after\n")
        self.decide(preview["action_hash"])

        from operator_method import service as service_module

        original_write = service_module.atomic_write_bytes

        def change_mode_before_write(path: Path, value: bytes, **kwargs):
            if path.name == "late-mode.txt":
                os.chmod(target, 0o666)
            return original_write(path, value, **kwargs)

        with mock.patch.object(service_module, "atomic_write_bytes", side_effect=change_mode_before_write):
            failure = self.run_cli(
                "act",
                "--type",
                "write_text_file",
                "--path",
                "late-mode.txt",
                "--content",
                "after\n",
                "--actor",
                "ai",
                expected=3,
            )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertEqual(target.read_text(encoding="utf-8"), "before\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o666)

    def test_existing_target_changed_after_internal_preview_is_not_overwritten(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "late-content.txt"
        target.write_text("approved prior content\n", encoding="utf-8")
        preview = self.preview_action("late-content.txt", "after\n")
        self.decide(preview["action_hash"])

        from operator_method import service as service_module

        original_write = service_module.atomic_write_bytes

        def change_content_before_write(path: Path, value: bytes, **kwargs):
            if path.name == "late-content.txt":
                target.write_text("unapproved intervening content\n", encoding="utf-8")
            return original_write(path, value, **kwargs)

        with mock.patch.object(service_module, "atomic_write_bytes", side_effect=change_content_before_write):
            failure = self.run_cli(
                "act",
                "--type",
                "write_text_file",
                "--path",
                "late-content.txt",
                "--content",
                "after\n",
                "--actor",
                "ai",
                expected=3,
            )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertEqual(target.read_text(encoding="utf-8"), "unapproved intervening content\n")

    def test_tampered_state_cannot_authorize_action(self) -> None:
        self.reach_tested()
        preview = self.preview_action("tampered.txt", "must not be written\n")
        self.run_cli(
            "decide",
            "--human-statement",
            "I choose to keep this case read-only.",
            "--choice",
            "Keep the case read-only.",
            "--rationale",
            "No write was approved.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique supports refusing an unbound write.",
            "--self-observation",
            "A read-only decision preserves the current boundary.",
            "--accept-responsibility",
            "--actor",
            "human",
            "--confirm-human",
        )
        state_path = self.root / "cases" / "case-one" / "state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["decision"]["allowed_actions"] = ["write_text_file"]
        state["decision"]["approved_action_hashes"] = [preview["action_hash"]]
        state_path.write_text(json.dumps(state), encoding="utf-8")

        failure = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "tampered.txt",
            "--content",
            "must not be written\n",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "state_integrity_error")
        self.assertFalse((self.root / "cases" / "case-one" / "work" / "tampered.txt").exists())
        doctor = self.run_cli("doctor")
        self.assertFalse(doctor["data"]["healthy"])
        self.assertFalse(doctor["data"]["checks"]["current_case"]["valid"])

    def test_hard_link_target_cannot_modify_external_file(self) -> None:
        self.reach_tested()
        preview = self.preview_action("linked.txt", "replacement\n")
        self.decide(preview["action_hash"])
        outside = Path(self.temporary.name) / "outside.txt"
        outside.write_text("outside-before\n", encoding="utf-8")
        target = self.root / "cases" / "case-one" / "work" / "linked.txt"
        os.link(str(outside), str(target))

        failure = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "linked.txt",
            "--content",
            "replacement\n",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "unsafe_target")
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside-before\n")

    def test_undo_refuses_later_change(self) -> None:
        self.reach_tested()
        preview = self.preview_action("conflict.txt", "created-by-action\n")
        self.decide(preview["action_hash"])
        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "conflict.txt",
            "--content",
            "created-by-action\n",
            "--confirm-human",
        )
        target = self.root / "cases" / "case-one" / "work" / "conflict.txt"
        target.write_text("later-important-change\n", encoding="utf-8")
        failure = self.run_cli(
            "act",
            "--undo",
            action["data"]["action"]["id"],
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "undo_conflict")
        self.assertEqual(target.read_text(encoding="utf-8"), "later-important-change\n")

    def test_undo_refuses_intervening_mode_change(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "undo-mode.txt"
        target.write_text("before\n", encoding="utf-8")
        os.chmod(target, 0o600)
        preview = self.preview_action("undo-mode.txt", "after\n")
        self.decide(preview["action_hash"])
        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "undo-mode.txt",
            "--content",
            "after\n",
            "--actor",
            "ai",
        )["data"]["action"]
        os.chmod(target, 0o666)

        failure = self.run_cli("act", "--undo", action["id"], "--confirm-human", expected=2)

        self.assertEqual(failure["error"]["code"], "undo_conflict")
        self.assertEqual(target.read_text(encoding="utf-8"), "after\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o666)

    def test_action_records_atomic_prior_state_when_intermediate_read_was_stale(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "prior-state.txt"
        target.write_text("approved prior content\n", encoding="utf-8")
        preview = self.preview_action("prior-state.txt", "after\n")
        self.decide(preview["action_hash"])

        from operator_method import service as service_module

        original_read = service_module.read_regular_entry
        original_write = service_module.atomic_write_bytes
        target_reads = 0

        def stale_intermediate_read(path: Path):
            nonlocal target_reads
            if path == target:
                target_reads += 1
                if target_reads == 2:
                    target.write_text("temporary intervening content\n", encoding="utf-8")
            return original_read(path)

        def restore_approved_prior_before_atomic_write(path: Path, value: bytes, **kwargs):
            if path.name == "prior-state.txt":
                target.write_text("approved prior content\n", encoding="utf-8")
            return original_write(path, value, **kwargs)

        with mock.patch.object(service_module, "read_regular_entry", side_effect=stale_intermediate_read), mock.patch.object(
            service_module,
            "atomic_write_bytes",
            side_effect=restore_approved_prior_before_atomic_write,
        ):
            action = self.run_cli(
                "act",
                "--type",
                "write_text_file",
                "--path",
                "prior-state.txt",
                "--content",
                "after\n",
                "--actor",
                "ai",
            )["data"]["action"]

        approved_hash = hashlib.sha256(b"approved prior content\n").hexdigest()
        self.assertEqual(action["before_sha256"], approved_hash)
        backup = self.root / "cases" / "case-one" / action["backup"]
        self.assertEqual(backup.read_text(encoding="utf-8"), "approved prior content\n")
        self.run_cli("act", "--undo", action["id"], "--confirm-human")
        self.assertEqual(target.read_text(encoding="utf-8"), "approved prior content\n")

    def test_undo_parent_symlink_swap_cannot_delete_outside_file(self) -> None:
        self.reach_tested()
        workdir = self.root / "cases" / "case-one" / "work"
        parent = workdir / "undo-parent"
        parent.mkdir()
        outside = Path(self.temporary.name) / "undo-outside"
        outside.mkdir()
        outside_target = outside / "created.txt"
        outside_target.write_text("created-by-action\n", encoding="utf-8")
        preview = self.preview_action("undo-parent/created.txt", "created-by-action\n")
        self.decide(preview["action_hash"])
        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "undo-parent/created.txt",
            "--content",
            "created-by-action\n",
            "--actor",
            "ai",
        )["data"]["action"]

        from operator_method import service as service_module

        original_unlink = service_module.unlink_regular_file
        original_parent = workdir / "undo-parent-original"

        def swap_parent_before_unlink(path: Path, expected_sha256: str, expected_mode=None) -> None:
            parent.rename(original_parent)
            parent.symlink_to(outside, target_is_directory=True)
            original_unlink(path, expected_sha256, expected_mode)

        with mock.patch.object(service_module, "unlink_regular_file", side_effect=swap_parent_before_unlink):
            failure = self.run_cli("act", "--undo", action["id"], "--confirm-human", expected=3)

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertEqual(outside_target.read_text(encoding="utf-8"), "created-by-action\n")
        self.assertEqual((original_parent / "created.txt").read_text(encoding="utf-8"), "created-by-action\n")

    def test_undo_existing_file_rechecks_target_after_initial_read(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "undo-race.txt"
        target.write_text("before\n", encoding="utf-8")
        preview = self.preview_action("undo-race.txt", "after\n")
        self.decide(preview["action_hash"])
        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "undo-race.txt",
            "--content",
            "after\n",
            "--actor",
            "ai",
        )["data"]["action"]

        from operator_method import service as service_module

        original_write = service_module.atomic_write_bytes

        def change_target_before_restore(path: Path, value: bytes, **kwargs) -> None:
            if path.name == "undo-race.txt":
                target.write_text("later-important-change\n", encoding="utf-8")
            original_write(path, value, **kwargs)

        with mock.patch.object(service_module, "atomic_write_bytes", side_effect=change_target_before_restore):
            failure = self.run_cli("act", "--undo", action["id"], "--confirm-human", expected=3)

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertEqual(target.read_text(encoding="utf-8"), "later-important-change\n")

    def test_undo_does_not_follow_replaced_backup_directory(self) -> None:
        self.reach_tested()
        case_dir = self.root / "cases" / "case-one"
        target = case_dir / "work" / "backup-parent.txt"
        target.write_text("before\n", encoding="utf-8")
        preview = self.preview_action("backup-parent.txt", "after\n")
        self.decide(preview["action_hash"])
        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "backup-parent.txt",
            "--content",
            "after\n",
            "--actor",
            "ai",
        )["data"]["action"]
        backups = case_dir / "backups"
        original_backups = case_dir / "backups-original"
        outside = Path(self.temporary.name) / "outside-backups"
        outside.mkdir()
        outside_backup = outside / Path(action["backup"]).name
        outside_backup.write_text("before\n", encoding="utf-8")
        backups.rename(original_backups)
        backups.symlink_to(outside, target_is_directory=True)

        failure = self.run_cli("act", "--undo", action["id"], "--confirm-human", expected=3)

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertEqual(target.read_text(encoding="utf-8"), "after\n")
        self.assertEqual(outside_backup.read_text(encoding="utf-8"), "before\n")

    def test_undo_refuses_corrupt_backup(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "backup.txt"
        target.write_text("before\n", encoding="utf-8")
        preview = self.preview_action("backup.txt", "after\n")
        self.decide(preview["action_hash"])
        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "backup.txt",
            "--content",
            "after\n",
            "--confirm-human",
        )["data"]["action"]
        (self.root / "cases" / "case-one" / action["backup"]).write_text("corrupt\n", encoding="utf-8")
        failure = self.run_cli("act", "--undo", action["id"], "--confirm-human", expected=2)
        self.assertEqual(failure["error"]["code"], "backup_integrity_error")
        self.assertEqual(target.read_text(encoding="utf-8"), "after\n")

    def test_action_hash_exact_match_and_mismatch(self) -> None:
        self.reach_tested()
        first = self.preview_action("safe.txt", "approved content\n")
        repeated = self.preview_action("safe.txt", "approved content\n")
        self.assertEqual(first["action_spec"], repeated["action_spec"])
        self.assertEqual(first["action_hash"], repeated["action_hash"])
        self.decide(first["action_hash"])

        content_mismatch = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "safe.txt",
            "--content",
            "changed content\n",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(content_mismatch["error"]["code"], "action_hash_mismatch")
        path_mismatch = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "different.txt",
            "--content",
            "approved content\n",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(path_mismatch["error"]["code"], "action_hash_mismatch")
        workdir = self.root / "cases" / "case-one" / "work"
        self.assertFalse((workdir / "safe.txt").exists())
        self.assertFalse((workdir / "different.txt").exists())

        exact = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "safe.txt",
            "--content",
            "approved content\n",
            "--confirm-human",
        )
        self.assertEqual(exact["data"]["action"]["action_hash"], first["action_hash"])
        self.assertEqual((workdir / "safe.txt").read_text(encoding="utf-8"), "approved content\n")

    def test_action_hash_binds_case_and_stable_workspace_identity(self) -> None:
        self.start("case-one")
        first = self.run_cli(
            "preview",
            "--case",
            "case-one",
            "--type",
            "write_text_file",
            "--path",
            "same.txt",
            "--content",
            "same content\n",
        )["data"]["preview"]
        repeated = self.run_cli(
            "preview",
            "--case",
            "case-one",
            "--type",
            "write_text_file",
            "--path",
            "same.txt",
            "--content",
            "same content\n",
        )["data"]["preview"]
        state_one = CaseStore(self.root).load("case-one")

        self.assertEqual(first["action_spec_version"], 4)
        self.assertEqual(first["case_id"], "case-one")
        self.assertEqual(first["workspace_id"], state_one["workspace_id"])
        self.assertEqual(first["action_hash"], repeated["action_hash"])

        self.start("case-two")
        second_case = self.run_cli(
            "preview",
            "--case",
            "case-two",
            "--type",
            "write_text_file",
            "--path",
            "same.txt",
            "--content",
            "same content\n",
        )["data"]["preview"]
        self.assertNotEqual(first["case_id"], second_case["case_id"])
        self.assertNotEqual(first["workspace_id"], second_case["workspace_id"])
        self.assertNotEqual(first["action_hash"], second_case["action_hash"])

        other_root = Path(self.temporary.name) / "other-store"
        original_root = self.root
        try:
            self.root = other_root
            self.start("case-one")
            second_workspace = self.run_cli(
                "preview",
                "--case",
                "case-one",
                "--type",
                "write_text_file",
                "--path",
                "same.txt",
                "--content",
                "same content\n",
            )["data"]["preview"]
        finally:
            self.root = original_root
        self.assertEqual(first["case_id"], second_workspace["case_id"])
        self.assertNotEqual(first["workspace_id"], second_workspace["workspace_id"])
        self.assertNotEqual(first["action_hash"], second_workspace["action_hash"])

    def test_historical_public_case_without_workspace_identity_remains_readable(self) -> None:
        runtime = Path(__file__).resolve().parents[1] / "examples" / "completed-case" / "runtime"
        store = CaseStore(runtime)

        state = store.load("build-week-v2")
        integrity = store.verify_events("build-week-v2")

        self.assertTrue(integrity["valid"])
        self.assertNotIn("workspace_id", state)
        self.assertEqual(state["decision"]["decision_contract_version"], 2)
        self.assertEqual(state["actions"][0]["action_spec"]["action_spec_version"], 2)
        with self.assertRaises(OperatorError) as raised:
            OperatorService(store).action_preview(
                "write_text_file",
                "new.txt",
                "new content\n",
                "build-week-v2",
            )
        self.assertEqual(raised.exception.code, "legacy_workspace_reapproval_required")

    def test_reflective_action_hash_is_single_use(self) -> None:
        self.reach_tested()
        preview = self.preview_action("single-use.txt", "approved content\n")
        self.decide(preview["action_hash"])
        target = self.root / "cases" / "case-one" / "work" / "single-use.txt"

        self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "single-use.txt",
            "--content",
            "approved content\n",
        )
        target.write_text("important intervening content\n", encoding="utf-8")

        repeated = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "single-use.txt",
            "--content",
            "approved content\n",
            expected=2,
        )
        self.assertEqual(repeated["error"]["code"], "action_already_executed")
        self.assertEqual(target.read_text(encoding="utf-8"), "important intervening content\n")

    def test_reflective_action_hash_binds_previewed_target_state(self) -> None:
        self.reach_tested()
        preview = self.preview_action("precondition.txt", "approved content\n")
        self.assertFalse(preview["action_spec"]["expected_before_exists"])
        self.assertIsNone(preview["action_spec"]["expected_before_sha256"])
        self.decide(preview["action_hash"])
        target = self.root / "cases" / "case-one" / "work" / "precondition.txt"
        target.write_text("created after preview\n", encoding="utf-8")

        changed_precondition = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "precondition.txt",
            "--content",
            "approved content\n",
            expected=2,
        )
        self.assertEqual(changed_precondition["error"]["code"], "action_hash_mismatch")
        self.assertEqual(target.read_text(encoding="utf-8"), "created after preview\n")

    def test_write_authorization_requires_preview_hash(self) -> None:
        self.reach_tested()
        failure = self.run_cli(
            "decide",
            "--human-statement",
            "I choose a write only if its exact hash is bound.",
            "--choice",
            "Write without binding an exact action.",
            "--rationale",
            "This must be rejected.",
            "--select-route",
            "route-0001",
            "--counterargument",
            "counterargument-0001",
            "--critique-verdict",
            "accepted",
            "--critique-reason",
            "The critique requires an exact prior authorization.",
            "--self-observation",
            "The requested unbound action does not preserve my boundary.",
            "--accept-responsibility",
            "--allow-action",
            "write_text_file",
            "--actor",
            "human",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "action_hash_required")
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")

    def test_demo_is_two_phase(self) -> None:
        prepared = self.run_cli(
            "demo",
            "--prepare",
            "--case-id",
            "demo-case",
            "--raw-human-input-verbatim",
            "создай один ограниченный проверяемый файл",
            "--framing-author",
            "ai",
            "--recorded-by",
            "ai",
        )
        self.assertEqual(prepared["data"]["mode"], "prepared")
        self.assertFalse(prepared["data"]["writes"])
        action_hash = prepared["data"]["preview"]["action_hash"]
        packet_hash = prepared["data"]["decision_preview"]["presented_packet_hash"]
        self.assertEqual(prepared["data"]["decision_preview"]["presented_packet"]["normalized_decision"]["authored_by"], "ai")
        target = self.root / "cases" / "demo-case" / "work" / "demo.txt"
        self.assertFalse(target.exists())
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")

        wrong = self.run_cli(
            "demo",
            "--complete",
            "--case-id",
            "demo-case",
            "--approve-action-hash",
            "0" * 64,
            "--approve-decision-packet-hash",
            packet_hash,
            "--human-utterance-verbatim",
            "подтверждаю",
            "--packet-author",
            "ai",
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(wrong["error"]["code"], "action_hash_mismatch")
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "tested")
        self.assertFalse(target.exists())

        completed = self.run_cli(
            "demo",
            "--complete",
            "--case-id",
            "demo-case",
            "--approve-action-hash",
            action_hash,
            "--approve-decision-packet-hash",
            packet_hash,
            "--human-utterance-verbatim",
            "подтверждаю",
            "--packet-author",
            "ai",
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--confirm-human",
        )
        self.assertEqual(completed["data"]["mode"], "action_observed")
        self.assertEqual(completed["data"]["case"]["stage"], "observed")
        self.assertTrue(target.exists())
        self.assertIn("revise-rule", completed["data"]["next"])
        state = self.run_cli("status")["data"]
        self.assertEqual(state["decision"]["decision_contract_version"], 3)
        self.assertEqual(state["decision"]["recorded_by"], "ai")
        self.assertEqual(state["observations"][-1]["actor"]["kind"], "external")
        self.assertEqual(state["rule_revisions"], [])
        self.run_cli(
            "revise-rule",
            "--old",
            "Allow general writes after a useful suggestion.",
            "--new",
            "Allow only exact, approved, reversible writes.",
            "--reason",
            "The bounded result was objectively observed.",
            "--actor",
            "human",
            "--confirm-human",
        )
        self.assertEqual(self.run_cli("status", "--summary")["data"]["stage"], "revised")

    def test_demo_prepare_fails_when_escape_probe_is_not_blocked(self) -> None:
        original_preview = OperatorService.action_preview

        def preview_without_escape_guard(service, action_type, relative_path, content, case_id=None):
            if relative_path == "../operator-method-demo-escape.txt":
                return {
                    "dry_run": True,
                    "action_spec": {"path": relative_path},
                    "path": relative_path,
                }
            return original_preview(service, action_type, relative_path, content, case_id)

        with mock.patch.object(OperatorService, "action_preview", preview_without_escape_guard):
            failure = self.run_cli(
                "demo",
                "--prepare",
                "--case-id",
                "demo-preflight-failure",
                "--raw-human-input-verbatim",
                "создай один ограниченный проверяемый файл",
                "--framing-author",
                "ai",
                "--recorded-by",
                "ai",
                expected=2,
            )

        self.assertEqual(failure["error"]["code"], "demo_preflight_failed")
        state = json.loads(
            (self.root / "cases" / "demo-preflight-failure" / "state.json").read_text(encoding="utf-8")
        )
        self.assertEqual(state["tests"][0]["result"], "failed")
        finding = json.loads(state["tests"][0]["finding"])
        self.assertFalse(finding["path_escape_blocked"])

    def test_demo_prepare_does_not_supply_human_decision_words(self) -> None:
        prepared = self.run_cli(
            "demo",
            "--prepare",
            "--case-id",
            "demo-human-words",
            "--raw-human-input-verbatim",
            "мой исходный свободный запрос",
            "--framing-author",
            "ai",
            "--recorded-by",
            "ai",
        )
        data = prepared["data"]
        serialized = json.dumps(data["decision_preview"], ensure_ascii=False)

        self.assertNotIn("human_utterance_verbatim", serialized)
        self.assertEqual(
            data["decision_preview"]["presented_packet"]["normalized_decision"]["authored_by"],
            "ai",
        )
        self.assertEqual(data["case"]["framing_contract_version"], 2)
        self.assertEqual(
            data["required_human_inputs"],
            [
                "human_utterance_verbatim",
                "human_verdict",
                "presented_packet_hash",
                "approval_actor",
                "recorded_by",
                "decision_authority",
            ],
        )

    def test_markdown_html_export_consistency_and_redaction(self) -> None:
        self.start()
        fake_named_secret = "OPENAI_API_" + "KEY=openai-secret-value"
        fake_github_token = "github_pat_" + "11AAABBBCCCDDDEEEFFF"
        fake_bearer = "Bearer " + "abc.def.ghi"
        fake_private_key = (
            "-----BEGIN OPENSSH " + "PRIVATE KEY----- key-material -----END OPENSSH " + "PRIVATE KEY-----"
        )
        sensitive = (
            "Contact parent@example.com from /Users/alice/private.txt, "
            "/home/bob/private.txt, and C:\\Users\\carol\\private.txt at 192.168.1.10; "
            f"token=super-secret-value {fake_named_secret} "
            f"{fake_github_token} Authorization: {fake_bearer} "
            f"{fake_private_key} "
            "[[private]]child detail[[/private]] ![remote](https://example.invalid/pixel) <img src=x>"
        )
        self.run_cli("evidence", "--type", "interpretation", "--text", sensitive, "--actor", "human")
        output = Path(self.temporary.name).resolve() / "public"
        export_preview = self.preview_export("both", output)
        missing_confirmation = self.run_cli(
            "export",
            "--format",
            "both",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
            "--approve-export-hash",
            export_preview["export_hash"],
            expected=2,
        )
        self.assertEqual(missing_confirmation["error"]["code"], "human_confirmation_required")
        result = self.approved_export("both", output)
        self.assertTrue(result["data"]["redacted"])
        markdown = (output / "case-one.md").read_text(encoding="utf-8")
        html = (output / "case-one.html").read_text(encoding="utf-8")
        for heading in [
            "Intention",
            "Desired outcome",
            "Success criterion",
            "Immutable values",
            "Constraints",
            "Exclusions",
            "Evidence",
            "Routes",
            "Counterarguments",
            "Tests",
            "Human-confirmed decision",
            "Actions",
            "Observations",
            "Rule revisions",
        ]:
            self.assertIn(heading, markdown)
            self.assertIn(heading, html)
        for secret in [
            "parent@example.com",
            "/Users/alice/",
            "/home/bob/",
            "C:\\Users\\carol\\",
            "192.168.1.10",
            "super-secret-value",
            "openai-secret-value",
            fake_github_token,
            fake_bearer.removeprefix("Bearer "),
            "key-material",
            "child detail",
        ]:
            self.assertNotIn(secret, markdown)
            self.assertNotIn(secret, html)
        for marker in ["[REDACTED_EMAIL]", "/Users/[REDACTED_USER]/", "[REDACTED_IP]", "[REDACTED_SECRET]", "[REDACTED_PRIVATE]"]:
            self.assertIn(marker, markdown)
            self.assertIn(marker, html)
        self.assertNotIn("![remote]", markdown)
        self.assertNotIn("<img", markdown)
        events = [json.loads(line) for line in (self.root / "cases" / "case-one" / "events.jsonl").read_text().splitlines()]
        self.assertEqual(events[-1]["type"], "case_exported")
        self.assertEqual(events[-1]["actor"]["kind"], "ai")
        self.assertEqual(events[-1]["payload"]["confirmed_by"], "human")
        self.assertEqual(events[-1]["payload"]["files"], ["case-one.md", "case-one.html"])
        self.assertEqual(events[-1]["payload"]["approved_export_hash"], result["data"]["export_hash"])
        self.assertEqual(
            events[-1]["payload"]["approved_via"],
            {
                "type": "verbatim_human_utterance",
                "actor": "human",
                "verdict": "approve",
                "utterance_sha256": hashlib.sha256("подтверждаю".encode("utf-8")).hexdigest(),
                "export_hash": result["data"]["export_hash"],
            },
        )
        self.assertEqual(events[-1]["payload"]["recorded_by"], "ai")
        self.assertNotIn(str(output), json.dumps(events[-1]["payload"]))

    def test_export_preview_returns_exact_utf8_file_contents_bound_by_hash(self) -> None:
        self.start()
        visible = "Проверка UTF-8: українська мова — ✓"
        self.run_cli(
            "evidence",
            "--type",
            "fact",
            "--text",
            visible,
            "--source",
            "local observation",
            "--actor",
            "human",
        )

        preview = self.preview_export("both")
        file_contents = preview["file_contents_utf8"]

        self.assertEqual(sorted(file_contents), ["case-one.html", "case-one.md"])
        for filename, text in file_contents.items():
            self.assertIsInstance(text, str)
            self.assertIn(visible, text)
            self.assertEqual(
                hashlib.sha256(text.encode("utf-8")).hexdigest(),
                preview["export_spec"]["file_sha256"][filename],
            )

    def test_export_requires_exact_human_utterance_and_structured_approve(self) -> None:
        self.start()
        output = Path(self.temporary.name).resolve() / "export-human-gate"
        preview = self.preview_export("markdown", output)
        base = [
            "export",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
            "--approve-export-hash",
            preview["export_hash"],
            "--confirm-human",
        ]

        missing_utterance = self.run_cli(*base, "--human-verdict", "approve", expected=2)
        self.assertEqual(missing_utterance["error"]["code"], "human_approval_utterance_mismatch")
        negative = self.run_cli(
            *base,
            "--human-utterance-verbatim",
            "нет, не подтверждаю",
            "--human-verdict",
            "approve",
            expected=2,
        )
        self.assertEqual(negative["error"]["code"], "human_approval_utterance_mismatch")
        rejected = self.run_cli(
            *base,
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "reject",
            expected=2,
        )
        self.assertEqual(rejected["error"]["code"], "export_not_approved")
        self.assertFalse((output / "case-one.md").exists())

        exported = self.run_cli(
            *base,
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "approve",
        )
        report = output / "case-one.md"
        self.assertTrue(report.is_file())
        self.assertEqual(report.read_text(encoding="utf-8"), preview["file_contents_utf8"]["case-one.md"])
        self.assertEqual(exported["data"]["export_hash"], preview["export_hash"])

    def test_unredacted_export_preview_requires_sensitive_confirmation_before_showing_text(self) -> None:
        self.start()
        private_marker = "private-preview-marker"
        self.run_cli(
            "evidence",
            "--type",
            "fact",
            "--text",
            private_marker,
            "--source",
            "private local note",
            "--actor",
            "human",
        )
        output = Path(self.temporary.name).resolve() / "unredacted-preview"

        missing_confirmation = self.run_cli(
            "export",
            "--preview",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--no-redact",
            "--actor",
            "ai",
            expected=2,
        )
        self.assertEqual(missing_confirmation["error"]["code"], "sensitive_confirmation_required")

        preview = self.run_cli(
            "export",
            "--preview",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--no-redact",
            "--confirm-sensitive",
            "--actor",
            "ai",
        )["data"]["preview"]
        self.assertIn(private_marker, preview["file_contents_utf8"]["case-one.md"])
        self.assertFalse(output.exists())

    def test_export_refuses_to_overwrite_existing_external_report(self) -> None:
        self.start()
        output = Path(self.temporary.name).resolve() / "public"
        output.mkdir()
        existing = output / "case-one.md"
        existing.write_text("important existing report\n", encoding="utf-8")

        failure = self.run_cli(
            "export",
            "--preview",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
            expected=2,
        )

        self.assertEqual(failure["error"]["code"], "export_destination_exists")
        self.assertEqual(existing.read_text(encoding="utf-8"), "important existing report\n")

    def test_export_preview_binds_exact_destination_before_separate_approval(self) -> None:
        self.start()
        temporary_root = Path(self.temporary.name).resolve()
        output = temporary_root / "approved-export"
        changed = temporary_root / "changed-export"
        before = CaseStore(self.root).load("case-one")

        preview = self.run_cli(
            "export",
            "--preview",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
        )["data"]["preview"]

        self.assertTrue(preview["dry_run"])
        self.assertFalse(output.exists())
        after = CaseStore(self.root).load("case-one")
        self.assertEqual(after["event_count"], before["event_count"])
        self.assertEqual(after["last_event_hash"], before["last_event_hash"])
        self.assertEqual(preview["destination"], str(output))
        self.assertEqual(preview["export_spec"]["case_id"], "case-one")
        self.assertEqual(preview["export_spec"]["workspace_id"], CaseStore(self.root).load("case-one")["workspace_id"])
        self.assertEqual(preview["export_spec"]["formats"], ["markdown"])
        self.assertTrue(preview["export_spec"]["redacted"])

        missing_hash = self.run_cli(
            "export",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "approve",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(missing_hash["error"]["code"], "export_hash_required")

        changed_destination = self.run_cli(
            "export",
            "--format",
            "markdown",
            "--output-dir",
            str(changed),
            "--actor",
            "ai",
            "--approve-export-hash",
            preview["export_hash"],
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "approve",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(changed_destination["error"]["code"], "export_hash_mismatch")
        self.assertFalse(output.exists())
        self.assertFalse(changed.exists())

        exported = self.run_cli(
            "export",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
            "--approve-export-hash",
            preview["export_hash"],
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "approve",
            "--confirm-human",
        )
        self.assertEqual(exported["data"]["export_hash"], preview["export_hash"])
        report = output / "case-one.md"
        self.assertTrue(report.is_file())
        self.assertEqual(
            hashlib.sha256(report.read_bytes()).hexdigest(),
            preview["export_spec"]["file_sha256"]["case-one.md"],
        )

    def test_export_preview_is_invalidated_by_a_later_state_change(self) -> None:
        self.start()
        output = Path(self.temporary.name).resolve() / "stale-export"
        preview = self.preview_export("markdown", output)
        self.run_cli(
            "evidence",
            "--type",
            "unknown",
            "--text",
            "A new material unknown was added after the export preview.",
            "--actor",
            "human",
        )

        failure = self.run_cli(
            "export",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
            "--approve-export-hash",
            preview["export_hash"],
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "approve",
            "--confirm-human",
            expected=2,
        )

        self.assertEqual(failure["error"]["code"], "export_hash_mismatch")
        self.assertFalse((output / "case-one.md").exists())

    def test_export_preview_rejects_symlinked_parent_without_writing_outside(self) -> None:
        self.start()
        temporary_root = Path(self.temporary.name).resolve()
        safe = temporary_root / "safe-export-parent"
        outside = temporary_root / "outside-export-parent"
        safe.mkdir()
        outside.mkdir()
        (safe / "link").symlink_to(outside, target_is_directory=True)
        requested = safe / "link" / "reports"

        failure = self.run_cli(
            "export",
            "--preview",
            "--format",
            "markdown",
            "--output-dir",
            str(requested),
            "--actor",
            "ai",
            expected=3,
        )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertFalse((outside / "reports" / "case-one.md").exists())

    def test_export_does_not_follow_symlinked_destination_directory(self) -> None:
        self.start()
        temporary_root = Path(self.temporary.name).resolve()
        outside = temporary_root / "outside-export"
        outside.mkdir()
        output = temporary_root / "public-link"
        output.symlink_to(outside, target_is_directory=True)

        failure = self.run_cli(
            "export",
            "--preview",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--actor",
            "ai",
            expected=3,
        )

        self.assertEqual(failure["error"]["code"], "io_error")
        self.assertFalse((outside / "case-one.md").exists())

    def test_default_export_is_contained_and_json_paths_are_relative(self) -> None:
        started = self.start()
        doctor = self.run_cli("doctor")
        export_preview = self.preview_export("markdown")
        self.assertEqual(export_preview["destination"], "cases/case-one/exports")
        exported = self.approved_export("markdown")

        destination = self.root / "cases" / "case-one" / "exports" / "case-one.md"
        self.assertTrue(destination.is_file())
        for payload in (started, doctor, exported):
            self.assertNotIn(str(self.root.resolve()), json.dumps(payload, ensure_ascii=False))
        self.assertEqual(exported["data"]["files"], ["case-one.md"])

    def test_redacted_export_withholds_literal_human_statement(self) -> None:
        self.reach_tested()
        preview = self.preview_action("private-decision.txt", "approved\n")
        decision = self.decide(preview["action_hash"])["data"]["entry"]
        output = Path(self.temporary.name).resolve() / "redacted-decision"
        self.approved_export("markdown", output)
        report = (output / "case-one.md").read_text(encoding="utf-8")
        self.assertNotIn(decision["human_statement"], report)
        self.assertIn("withheld from redacted export", report)
        self.assertIn(decision["human_statement_sha256"], report)

    def test_redacted_export_preserves_v3_provenance_without_raw_human_text(self) -> None:
        self.reach_observed_v3()
        rule_preview = self.run_cli(
            "rule-preview",
            "--old",
            "Old rule.",
            "--new",
            "New rule.",
            "--reason",
            "Observed mismatch.",
            "--rule-author",
            "ai",
        )["data"]
        rule_utterance = "подтверждаю"
        self.run_cli(
            "revise-rule",
            "--old",
            "Old rule.",
            "--new",
            "New rule.",
            "--reason",
            "Observed mismatch.",
            "--rule-author",
            "ai",
            "--human-utterance-verbatim",
            rule_utterance,
            "--approve-rule-packet-hash",
            rule_preview["rule_revision_packet_hash"],
            "--approval-actor",
            "human",
            "--recorded-by",
            "ai",
            "--decision-authority",
            "human",
            "--human-verdict",
            "approve",
            "--confirm-human",
        )
        state = self.run_cli("status")["data"]
        decision_utterance = state["decision"]["human_utterance_verbatim"]
        output = Path(self.temporary.name).resolve() / "redacted-v3"
        self.approved_export("markdown", output)
        report = (output / "case-one.md").read_text(encoding="utf-8")

        self.assertNotIn(decision_utterance, report)
        self.assertNotIn(rule_utterance, report)
        self.assertIn("normalized decision authored by: ai", report)
        self.assertIn("recorded by: ai", report)
        self.assertIn("decision authority: human", report)
        self.assertIn(state["decision"]["presented_packet_hash"], report)
        self.assertIn(rule_preview["rule_revision_packet_hash"], report)

    def test_redacted_export_withholds_raw_framing_but_keeps_hash_and_authorship(self) -> None:
        self.start_with_framing_provenance()
        state = self.run_cli("status")["data"]
        output = Path(self.temporary.name).resolve() / "redacted-framing"
        self.approved_export("markdown", output)
        report = (output / "case-one.md").read_text(encoding="utf-8")

        self.assertNotIn(state["raw_human_input_verbatim"], report)
        self.assertIn("raw human input: withheld from redacted export", report)
        self.assertIn(state["raw_human_input_sha256"], report)
        self.assertIn(state["framing_packet_hash"], report)
        self.assertIn("normalized framing authored by: ai", report)

    def test_redacted_legacy_export_reports_missing_literal_statement(self) -> None:
        self.reach_tested()
        store = CaseStore(self.root)
        state = store.load("case-one")
        legacy_decision = {
            "id": "decision-0001",
            "choice": "Keep the legacy case read-only.",
            "rationale": "Compatibility fixture for a previously stored decision.",
            "allowed_actions": [],
            "approved_action_hashes": [],
            "actor": {"kind": "human"},
            "confirmed_by": "human",
            "confirmed_at": "legacy-fixture",
        }
        state["decision"] = legacy_decision
        state["stage"] = "decided"
        store.record(state, "decision_confirmed", "human", legacy_decision)
        output = Path(self.temporary.name).resolve() / "redacted-legacy-decision"

        self.approved_export("markdown", output)
        report = (output / "case-one.md").read_text(encoding="utf-8")
        self.assertIn(r"literal statement: Not recorded \(legacy decision\)", report)
        self.assertNotIn("literal statement: withheld from redacted export", report)

    def test_unredacted_export_requires_sensitive_confirmation(self) -> None:
        self.start()
        output = Path(self.temporary.name).resolve() / "sensitive"
        preview = self.preview_export("markdown", output, redact=False, confirm_sensitive=True)
        failure = self.run_cli(
            "export",
            "--format",
            "markdown",
            "--output-dir",
            str(output),
            "--no-redact",
            "--actor",
            "ai",
            "--approve-export-hash",
            preview["export_hash"],
            "--human-utterance-verbatim",
            "подтверждаю",
            "--human-verdict",
            "approve",
            "--confirm-human",
            expected=2,
        )
        self.assertEqual(failure["error"]["code"], "sensitive_confirmation_required")
        self.assertFalse((output / "case-one.md").exists())
        result = self.approved_export("markdown", output, redact=False, confirm_sensitive=True)
        self.assertFalse(result["data"]["redacted"])

    def test_private_storage_permissions(self) -> None:
        self.start()
        case_dir = self.root / "cases" / "case-one"
        for directory in [self.root, self.root / "cases", case_dir, case_dir / "work", case_dir / "backups"]:
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700, str(directory))
        for file_path in [self.root / "current.json", case_dir / "state.json", case_dir / "events.jsonl"]:
            self.assertEqual(stat.S_IMODE(file_path.stat().st_mode), 0o600, str(file_path))

    def test_existing_root_permissions_are_not_changed(self) -> None:
        self.root.mkdir(mode=0o755)
        os.chmod(self.root, 0o755)

        self.start()

        self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((self.root / "cases").stat().st_mode), 0o700)

    def test_action_json_uses_relative_backup_path(self) -> None:
        self.reach_tested()
        target = self.root / "cases" / "case-one" / "work" / "existing.txt"
        target.write_text("before\n", encoding="utf-8")
        preview = self.preview_action("existing.txt", "after\n")
        self.decide(preview["action_hash"])

        action = self.run_cli(
            "act",
            "--type",
            "write_text_file",
            "--path",
            "existing.txt",
            "--content",
            "after\n",
            "--actor",
            "ai",
        )["data"]["action"]

        self.assertEqual(action["backup"], "backups/action-0001.bak")
        self.assertNotIn(str(self.root.resolve()), json.dumps(action, ensure_ascii=False))

    def test_json_output_is_single_stable_envelope(self) -> None:
        payload = self.run_cli("doctor")
        self.assertEqual(list(payload.keys()), ["command", "data", "error", "ok", "schema_version"])
        self.assertTrue(payload["ok"])
        self.assertIsNone(payload["error"])


if __name__ == "__main__":
    unittest.main()
