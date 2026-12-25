"""The Operator Method state machine and guarded action executor."""

from __future__ import annotations

import errno
import os
import secrets
import stat
from pathlib import Path
from typing import Any, Dict, List, Optional

from .exporters import build_export_files, export_case
from .storage import CaseStore, OperatorError, SCHEMA_VERSION
from .utils import (
    atomic_write_bytes,
    canonical_json,
    read_bounded_regular_bytes,
    read_regular_bytes,
    read_regular_entry,
    sha256_bytes,
    sha256_text,
    slugify,
    unlink_regular_file,
    utc_now,
    validate_directory_path_without_symlinks,
)


ACTORS = {"human", "ai", "external"}
EVIDENCE_TYPES = {"fact", "interpretation", "hypothesis", "unknown"}
CAUSAL_STATUSES = {
    "not_applicable",
    "observed_coincidence",
    "causal_hypothesis",
    "causal_claim",
    "unknown_causality",
}
ACTION_TYPES = {"write_text_file"}
CRITIQUE_VERDICTS = {"accepted", "partly_accepted", "rejected", "unresolved"}
EXACT_HUMAN_APPROVAL_UTTERANCE = "подтверждаю"
MAX_TEXT_ACTION_BYTES = 64 * 1024
STAGES = ["framed", "evidence", "routed", "challenged", "test_planned", "tested", "decided", "acted", "observed", "revised"]


def actor_value(kind: str) -> Dict[str, str]:
    if kind not in ACTORS:
        raise OperatorError("invalid_actor", f"Actor must be one of: {', '.join(sorted(ACTORS))}.")
    return {"kind": kind}


class OperatorService:
    def __init__(self, store: CaseStore):
        self.store = store

    def _require_stage(self, state: Dict[str, Any], allowed: List[str], command: str) -> None:
        if state["stage"] not in allowed:
            raise OperatorError(
                "invalid_transition",
                f"Cannot run '{command}' while case is at stage '{state['stage']}'.",
                {"stage": state["stage"], "allowed_stages": allowed, "command": command},
            )

    def _entry_id(self, prefix: str, items: List[Dict[str, Any]]) -> str:
        return f"{prefix}-{len(items) + 1:04d}"

    def _require_exact_human_approval_utterance(self, utterance: Optional[str]) -> None:
        if utterance != EXACT_HUMAN_APPROVAL_UTTERANCE:
            raise OperatorError(
                "human_approval_utterance_mismatch",
                "Approval requires the exact human utterance 'подтверждаю'; no other text is accepted.",
                {"required_utterance": EXACT_HUMAN_APPROVAL_UTTERANCE},
            )

    def _require_v3_framing_provenance(self, state: Dict[str, Any]) -> None:
        invalid_or_missing: List[str] = []
        raw_input = state.get("raw_human_input_verbatim")
        raw_hash = state.get("raw_human_input_sha256")
        framing_packet = state.get("framing_packet")
        framing_packet_hash = state.get("framing_packet_hash")
        framing_recorded_by = state.get("framing_recorded_by")

        if state.get("framing_contract_version") != 2:
            invalid_or_missing.append("framing_contract_version")
        if not isinstance(raw_input, str) or not raw_input.strip():
            invalid_or_missing.append("raw_human_input_verbatim")
        elif raw_hash != sha256_text(raw_input):
            invalid_or_missing.append("raw_human_input_sha256")
        if framing_recorded_by not in ACTORS:
            invalid_or_missing.append("framing_recorded_by")
        if not isinstance(framing_packet, dict):
            invalid_or_missing.append("framing_packet")
        else:
            normalized_framing = framing_packet.get("normalized_framing")
            if framing_packet.get("framing_packet_version") != 1:
                invalid_or_missing.append("framing_packet.framing_packet_version")
            if framing_packet.get("raw_human_input_sha256") != raw_hash:
                invalid_or_missing.append("framing_packet.raw_human_input_sha256")
            if not isinstance(normalized_framing, dict) or normalized_framing.get("authored_by") not in ACTORS:
                invalid_or_missing.append("framing_packet.normalized_framing.authored_by")
            if framing_packet_hash != sha256_text(canonical_json(framing_packet)):
                invalid_or_missing.append("framing_packet_hash")

        if invalid_or_missing:
            raise OperatorError(
                "v3_framing_provenance_required",
                "A version 3 decision requires intact version 2 framing with raw human input, framing author, and recorder provenance.",
                {"invalid_or_missing": sorted(set(invalid_or_missing))},
            )

    def start(
        self,
        title: str,
        intention: str,
        desired_outcome: str,
        success_criterion: str,
        immutable_values: List[str],
        constraints: List[str],
        exclusions: List[str],
        actor: str,
        case_id: Optional[str] = None,
        visibility: str = "private",
        raw_human_input_verbatim: Optional[str] = None,
        framing_author: Optional[str] = None,
        recorded_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        if visibility not in {"private", "public"}:
            raise OperatorError("invalid_visibility", "Visibility must be private or public.")
        resolved_id = case_id or slugify(title)
        created_at = utc_now()
        state: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "case_id": resolved_id,
            "workspace_id": secrets.token_hex(16),
            "title": title.strip(),
            "intention": intention.strip(),
            "desired_outcome": desired_outcome.strip(),
            "success_criterion": success_criterion.strip(),
            "immutable_values": [item.strip() for item in immutable_values if item.strip()],
            "constraints": [item.strip() for item in constraints if item.strip()],
            "exclusions": [item.strip() for item in exclusions if item.strip()],
            "stage": "framed",
            "created_at": created_at,
            "updated_at": created_at,
            "privacy": {
                "visibility": visibility,
                "public_export_redaction_default": True,
                "warning": "Automated redaction does not guarantee anonymity; review every public export.",
            },
            "evidence": [],
            "routes": [],
            "counterarguments": [],
            "tests": [],
            "decision": None,
            "actions": [],
            "observations": [],
            "rule_revisions": [],
        }
        provenance_values = (raw_human_input_verbatim, framing_author, recorded_by)
        if any(value is not None for value in provenance_values):
            missing = sorted(
                name
                for name, value in {
                    "raw_human_input_verbatim": raw_human_input_verbatim,
                    "framing_author": framing_author,
                    "recorded_by": recorded_by,
                }.items()
                if value is None
            )
            if missing:
                raise OperatorError(
                    "incomplete_framing_provenance",
                    "Provenance-aware framing requires the raw human input, normalization author, and recorder.",
                    {"missing": missing},
                )
            actor_value(framing_author)
            actor_value(recorded_by)
            if not raw_human_input_verbatim.strip():
                raise OperatorError("raw_human_input_required", "Raw human input must not be empty.")
            raw_hash = sha256_text(raw_human_input_verbatim)
            normalized_framing = {
                "title": state["title"],
                "intention": state["intention"],
                "desired_outcome": state["desired_outcome"],
                "success_criterion": state["success_criterion"],
                "immutable_values": state["immutable_values"],
                "constraints": state["constraints"],
                "exclusions": state["exclusions"],
                "authored_by": framing_author,
            }
            framing_packet = {
                "framing_packet_version": 1,
                "raw_human_input_sha256": raw_hash,
                "normalized_framing": normalized_framing,
            }
            state.update(
                {
                    "framing_contract_version": 2,
                    "raw_human_input_verbatim": raw_human_input_verbatim,
                    "raw_human_input_sha256": raw_hash,
                    "framing_packet": framing_packet,
                    "framing_packet_hash": sha256_text(canonical_json(framing_packet)),
                    "framing_recorded_by": recorded_by,
                }
            )
        self.store.create(state, recorded_by or actor)
        return state

    def status(self, case_id: Optional[str] = None) -> Dict[str, Any]:
        return self.store.load(case_id)

    def add_evidence(
        self,
        evidence_type: str,
        text: str,
        actor: str,
        source: Optional[str] = None,
        confidence: Optional[float] = None,
        case_id: Optional[str] = None,
        causal_status: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        if evidence_type not in EVIDENCE_TYPES:
            raise OperatorError("invalid_evidence_type", f"Evidence type must be one of: {', '.join(sorted(EVIDENCE_TYPES))}.")
        if confidence is not None and not 0 <= confidence <= 1:
            raise OperatorError("invalid_confidence", "Confidence must be between 0 and 1.")
        resolved_causal_status = causal_status or "not_applicable"
        if resolved_causal_status not in CAUSAL_STATUSES:
            raise OperatorError(
                "invalid_causal_status",
                f"Causal status must be one of: {', '.join(sorted(CAUSAL_STATUSES))}.",
            )
        required_evidence_types = {
            "observed_coincidence": {"fact", "interpretation"},
            "causal_hypothesis": {"hypothesis"},
            "causal_claim": {"fact", "interpretation"},
            "unknown_causality": {"unknown"},
        }
        allowed_types = required_evidence_types.get(resolved_causal_status)
        if allowed_types is not None and evidence_type not in allowed_types:
            raise OperatorError(
                "causal_status_type_mismatch",
                "The causal status conflicts with the selected evidence type.",
                {
                    "causal_status": resolved_causal_status,
                    "evidence_type": evidence_type,
                    "allowed_evidence_types": sorted(allowed_types),
                },
            )
        if resolved_causal_status == "causal_claim" and not (source and source.strip()):
            raise OperatorError(
                "causal_claim_source_required",
                "A causal claim requires an explicit source; confidence or chronology alone is not evidence of causation.",
            )
        state = self.store.load(case_id)
        self._require_stage(state, ["framed", "evidence"], "evidence")
        entry = {
            "id": self._entry_id("evidence", state["evidence"]),
            "type": evidence_type,
            "text": text.strip(),
            "source": source.strip() if source else None,
            "confidence": confidence,
            "causal_status": resolved_causal_status,
            "actor": actor_value(actor),
            "created_at": utc_now(),
        }
        state["evidence"].append(entry)
        state["stage"] = "evidence"
        self.store.record(state, "evidence_added", actor, entry)
        return entry

    def add_route(
        self,
        name: str,
        rationale: str,
        assumptions: List[str],
        actor: str,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        state = self.store.load(case_id)
        self._require_stage(state, ["evidence", "routed"], "route")
        entry = {
            "id": self._entry_id("route", state["routes"]),
            "name": name.strip(),
            "rationale": rationale.strip(),
            "assumptions": [item.strip() for item in assumptions if item.strip()],
            "status": "proposed",
            "actor": actor_value(actor),
            "created_at": utc_now(),
        }
        state["routes"].append(entry)
        state["stage"] = "routed"
        self.store.record(state, "route_proposed", actor, entry)
        return entry

    def add_counterargument(
        self,
        text: str,
        target: Optional[str],
        actor: str,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        state = self.store.load(case_id)
        self._require_stage(state, ["routed", "challenged"], "counterargument")
        entry = {
            "id": self._entry_id("counterargument", state["counterarguments"]),
            "text": text.strip(),
            "target": target.strip() if target else state["routes"][-1]["id"],
            "status": "proposed",
            "actor": actor_value(actor),
            "created_at": utc_now(),
        }
        state["counterarguments"].append(entry)
        state["stage"] = "challenged"
        self.store.record(state, "counterargument_added", actor, entry)
        return entry

    def plan_test(
        self,
        claim: str,
        method: str,
        success_criterion: str,
        actor: str,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        state = self.store.load(case_id)
        self._require_stage(state, ["challenged", "test_planned"], "test --plan")
        entry = {
            "id": self._entry_id("test", state["tests"]),
            "claim": claim.strip(),
            "method": method.strip(),
            "success_criterion": success_criterion.strip(),
            "status": "planned",
            "result": None,
            "finding": None,
            "actor": actor_value(actor),
            "created_at": utc_now(),
            "recorded_by": None,
            "recorded_at": None,
        }
        state["tests"].append(entry)
        state["stage"] = "test_planned"
        self.store.record(state, "test_planned", actor, entry)
        return entry

    def record_test(
        self,
        test_id: str,
        result: str,
        finding: str,
        actor: str,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        if result not in {"passed", "failed", "inconclusive"}:
            raise OperatorError("invalid_test_result", "Test result must be passed, failed, or inconclusive.")
        state = self.store.load(case_id)
        self._require_stage(state, ["test_planned"], "test --record")
        entry = next((item for item in state["tests"] if item.get("id") == test_id), None)
        if entry is None:
            raise OperatorError("test_not_found", f"Planned test '{test_id}' was not found.")
        if entry.get("status") != "planned":
            raise OperatorError("test_already_recorded", f"Test '{test_id}' already has a recorded result.")
        entry["status"] = "recorded"
        entry["result"] = result
        entry["finding"] = finding.strip()
        entry["recorded_by"] = actor_value(actor)
        entry["recorded_at"] = utc_now()
        state["stage"] = "tested" if all(item.get("status") == "recorded" for item in state["tests"]) else "test_planned"
        self.store.record(
            state,
            "test_recorded",
            actor,
            {
                "test_id": test_id,
                "result": result,
                "finding": entry["finding"],
                "recorded_by": entry["recorded_by"],
                "recorded_at": entry["recorded_at"],
            },
        )
        return entry

    def decide(
        self,
        choice: str,
        rationale: str,
        allowed_actions: List[str],
        approved_action_hashes: List[str],
        actor: str,
        confirm_human: bool,
        case_id: Optional[str] = None,
        human_statement: Optional[str] = None,
        selected_route_id: Optional[str] = None,
        counterargument_id: Optional[str] = None,
        critique_verdict: Optional[str] = None,
        critique_reason: Optional[str] = None,
        self_observation: Optional[str] = None,
        responsibility_acknowledged: bool = False,
    ) -> Dict[str, Any]:
        actor_value(actor)
        state = self.store.load(case_id)
        self._require_stage(state, ["tested"], "decide")
        if actor != "human" or not confirm_human:
            raise OperatorError(
                "human_confirmation_required",
                "A decision requires --actor human and explicit --confirm-human.",
            )
        required_text = {
            "human_statement": human_statement,
            "normalized_choice": choice,
            "rationale": rationale,
            "selected_route_id": selected_route_id,
            "counterargument_id": counterargument_id,
            "critique_verdict": critique_verdict,
            "critique_reason": critique_reason,
            "self_observation": self_observation,
        }
        missing = sorted(
            name for name, value in required_text.items() if not isinstance(value, str) or not value.strip()
        )
        if responsibility_acknowledged is not True:
            missing.append("responsibility_acknowledged")
        if missing:
            raise OperatorError(
                "incomplete_decision_packet",
                "A reflective decision requires the literal human statement, selected route, critique review, self-observation, and responsibility acknowledgement.",
                {"missing": sorted(missing)},
            )
        if critique_verdict not in CRITIQUE_VERDICTS:
            raise OperatorError(
                "invalid_critique_verdict",
                f"Critique verdict must be one of: {', '.join(sorted(CRITIQUE_VERDICTS))}.",
            )
        selected_route = next((item for item in state["routes"] if item.get("id") == selected_route_id), None)
        if selected_route is None:
            raise OperatorError("route_not_found", f"Proposed route '{selected_route_id}' was not found.")
        reviewed_counterargument = next(
            (item for item in state["counterarguments"] if item.get("id") == counterargument_id),
            None,
        )
        if reviewed_counterargument is None:
            raise OperatorError("counterargument_not_found", f"Counterargument '{counterargument_id}' was not found.")
        if reviewed_counterargument.get("target") != selected_route_id:
            raise OperatorError(
                "counterargument_route_mismatch",
                "The reviewed counterargument does not target the selected route.",
                {
                    "selected_route_id": selected_route_id,
                    "counterargument_id": counterargument_id,
                    "counterargument_target": reviewed_counterargument.get("target"),
                },
            )
        unknown = sorted(set(allowed_actions) - ACTION_TYPES)
        if unknown:
            raise OperatorError("invalid_action_type", "Decision contains unsupported action types.", {"unsupported": unknown})
        approved_hashes = sorted(set(approved_action_hashes))
        invalid_hashes = [value for value in approved_hashes if len(value) != 64 or any(char not in "0123456789abcdef" for char in value)]
        if invalid_hashes:
            raise OperatorError(
                "invalid_action_hash",
                "Approved action hashes must be lowercase 64-character SHA-256 values.",
                {"invalid": invalid_hashes},
            )
        if "write_text_file" in allowed_actions and not approved_hashes:
            raise OperatorError(
                "action_hash_required",
                "Authorizing write_text_file requires at least one explicit --approve-action-hash from a preview.",
            )
        if approved_hashes and "write_text_file" not in allowed_actions:
            raise OperatorError(
                "orphan_action_hash",
                "An approved action hash requires explicit --allow-action write_text_file.",
            )
        entry = {
            "id": "decision-0001",
            "decision_contract_version": 2,
            "human_statement": human_statement,
            "human_statement_sha256": sha256_text(human_statement),
            "choice": choice.strip(),
            "normalized_choice": choice.strip(),
            "rationale": rationale.strip(),
            "selected_route_id": selected_route_id,
            "critique_review": {
                "counterargument_id": counterargument_id,
                "verdict": critique_verdict,
                "reason": critique_reason.strip(),
            },
            "self_observation": self_observation.strip(),
            "responsibility_acknowledged": True,
            "allowed_actions": sorted(set(allowed_actions)),
            "approved_action_hashes": approved_hashes,
            "actor": actor_value(actor),
            "confirmed_by": "human",
            "confirmed_at": utc_now(),
        }
        state["decision"] = entry
        state["stage"] = "decided"
        self.store.record(state, "decision_confirmed", actor, entry)
        return entry

    def _build_decision_packet_v3(
        self,
        normalized_decision: str,
        packet_author: str,
        rationale: str,
        allowed_actions: List[str],
        approved_action_hashes: List[str],
        selected_route_id: Optional[str],
        counterargument_id: Optional[str],
        critique_verdict: Optional[str],
        critique_reason: Optional[str],
        self_observation: Optional[str],
        responsibility_acknowledged: bool,
        case_id: Optional[str] = None,
    ) -> tuple[Dict[str, Any], Dict[str, Any], str]:
        actor_value(packet_author)
        state = self.store.load(case_id)
        self._require_stage(state, ["tested"], "decision-preview")
        self._require_v3_framing_provenance(state)
        required_text = {
            "normalized_decision": normalized_decision,
            "rationale": rationale,
            "selected_route_id": selected_route_id,
            "counterargument_id": counterargument_id,
            "critique_verdict": critique_verdict,
            "critique_reason": critique_reason,
            "self_observation": self_observation,
        }
        missing = sorted(
            name for name, value in required_text.items() if not isinstance(value, str) or not value.strip()
        )
        if responsibility_acknowledged is not True:
            missing.append("responsibility_acknowledged")
        if missing:
            raise OperatorError(
                "incomplete_decision_packet",
                "A version 3 decision packet requires a normalized decision, route, critique review, self-observation, and responsibility acknowledgement.",
                {"missing": sorted(missing)},
            )
        if critique_verdict not in CRITIQUE_VERDICTS:
            raise OperatorError(
                "invalid_critique_verdict",
                f"Critique verdict must be one of: {', '.join(sorted(CRITIQUE_VERDICTS))}.",
            )
        selected_route = next((item for item in state["routes"] if item.get("id") == selected_route_id), None)
        if selected_route is None:
            raise OperatorError("route_not_found", f"Proposed route '{selected_route_id}' was not found.")
        reviewed_counterargument = next(
            (item for item in state["counterarguments"] if item.get("id") == counterargument_id),
            None,
        )
        if reviewed_counterargument is None:
            raise OperatorError("counterargument_not_found", f"Counterargument '{counterargument_id}' was not found.")
        if reviewed_counterargument.get("target") != selected_route_id:
            raise OperatorError(
                "counterargument_route_mismatch",
                "The reviewed counterargument does not target the selected route.",
                {
                    "selected_route_id": selected_route_id,
                    "counterargument_id": counterargument_id,
                    "counterargument_target": reviewed_counterargument.get("target"),
                },
            )
        unknown = sorted(set(allowed_actions) - ACTION_TYPES)
        if unknown:
            raise OperatorError("invalid_action_type", "Decision contains unsupported action types.", {"unsupported": unknown})
        approved_hashes = sorted(set(approved_action_hashes))
        invalid_hashes = [
            value
            for value in approved_hashes
            if len(value) != 64 or any(char not in "0123456789abcdef" for char in value)
        ]
        if invalid_hashes:
            raise OperatorError(
                "invalid_action_hash",
                "Approved action hashes must be lowercase 64-character SHA-256 values.",
                {"invalid": invalid_hashes},
            )
        if "write_text_file" in allowed_actions and not approved_hashes:
            raise OperatorError(
                "action_hash_required",
                "Authorizing write_text_file requires at least one explicit --approve-action-hash from a preview.",
            )
        if approved_hashes and "write_text_file" not in allowed_actions:
            raise OperatorError(
                "orphan_action_hash",
                "An approved action hash requires explicit --allow-action write_text_file.",
            )
        decision_context = {
            "intention": state.get("intention"),
            "desired_outcome": state.get("desired_outcome"),
            "success_criterion": state.get("success_criterion"),
            "immutable_values": state.get("immutable_values", []),
            "constraints": state.get("constraints", []),
            "exclusions": state.get("exclusions", []),
            "evidence": state.get("evidence", []),
            "routes": state.get("routes", []),
            "counterarguments": state.get("counterarguments", []),
            "tests": state.get("tests", []),
        }
        packet = {
            "decision_packet_version": 1,
            "case_id": state["case_id"],
            "workspace_id": state.get("workspace_id"),
            "framing_packet_hash": state.get("framing_packet_hash"),
            "authored_by": packet_author,
            "decision_context": decision_context,
            "decision_context_sha256": sha256_text(canonical_json(decision_context)),
            "normalized_decision": {
                "text": normalized_decision.strip(),
                "authored_by": packet_author,
            },
            "rationale": rationale.strip(),
            "rationale_authored_by": packet_author,
            "selected_route_id": selected_route_id,
            "critique_review": {
                "counterargument_id": counterargument_id,
                "verdict": critique_verdict,
                "reason": critique_reason.strip(),
            },
            "self_observation": self_observation.strip(),
            "self_observation_authored_by": packet_author,
            "responsibility_acknowledged": True,
            "required_human_verdict": "approve",
            "allowed_actions": sorted(set(allowed_actions)),
            "approved_action_hashes": approved_hashes,
        }
        return state, packet, sha256_text(canonical_json(packet))

    def preview_decision_v3(
        self,
        normalized_decision: str,
        packet_author: str,
        rationale: str,
        allowed_actions: List[str],
        approved_action_hashes: List[str],
        selected_route_id: Optional[str],
        counterargument_id: Optional[str],
        critique_verdict: Optional[str],
        critique_reason: Optional[str],
        self_observation: Optional[str],
        responsibility_acknowledged: bool,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        _, packet, packet_hash = self._build_decision_packet_v3(
            normalized_decision,
            packet_author,
            rationale,
            allowed_actions,
            approved_action_hashes,
            selected_route_id,
            counterargument_id,
            critique_verdict,
            critique_reason,
            self_observation,
            responsibility_acknowledged,
            case_id,
        )
        return {
            "dry_run": True,
            "presented_packet": packet,
            "presented_packet_hash": packet_hash,
            "writes": False,
        }

    def decide_v3(
        self,
        human_utterance_verbatim: Optional[str],
        normalized_decision: str,
        packet_author: str,
        presented_packet_hash: Optional[str],
        approval_actor: str,
        recorded_by: str,
        decision_authority: str,
        human_verdict: Optional[str],
        rationale: str,
        allowed_actions: List[str],
        approved_action_hashes: List[str],
        confirm_human: bool,
        case_id: Optional[str] = None,
        selected_route_id: Optional[str] = None,
        counterargument_id: Optional[str] = None,
        critique_verdict: Optional[str] = None,
        critique_reason: Optional[str] = None,
        self_observation: Optional[str] = None,
        responsibility_acknowledged: bool = False,
    ) -> Dict[str, Any]:
        actor_value(packet_author)
        actor_value(approval_actor)
        actor_value(recorded_by)
        actor_value(decision_authority)
        if approval_actor != "human" or decision_authority != "human" or confirm_human is not True:
            raise OperatorError(
                "human_decision_authority_required",
                "A version 3 decision requires a declared human approval actor, human decision authority, and explicit confirmation.",
            )
        if human_verdict != "approve":
            raise OperatorError(
                "decision_not_approved",
                "A literal utterance is not approval by itself; record the separate structured human verdict 'approve'.",
                {"human_verdict": human_verdict},
            )
        if not isinstance(human_utterance_verbatim, str) or not human_utterance_verbatim.strip():
            raise OperatorError(
                "verbatim_human_utterance_required",
                "Record the person's exact utterance without rewriting it.",
            )
        self._require_exact_human_approval_utterance(human_utterance_verbatim)
        if not isinstance(presented_packet_hash, str) or (
            len(presented_packet_hash) != 64
            or any(char not in "0123456789abcdef" for char in presented_packet_hash)
        ):
            raise OperatorError(
                "invalid_decision_packet_hash",
                "The approved decision packet hash must be a lowercase 64-character SHA-256 value.",
            )
        state, packet, computed_packet_hash = self._build_decision_packet_v3(
            normalized_decision,
            packet_author,
            rationale,
            allowed_actions,
            approved_action_hashes,
            selected_route_id,
            counterargument_id,
            critique_verdict,
            critique_reason,
            self_observation,
            responsibility_acknowledged,
            case_id,
        )
        if presented_packet_hash != computed_packet_hash:
            raise OperatorError(
                "decision_packet_hash_mismatch",
                "The decision packet differs from the exact packet presented for human approval.",
                {
                    "presented_packet_hash": presented_packet_hash,
                    "computed_packet_hash": computed_packet_hash,
                },
            )
        utterance_hash = sha256_text(human_utterance_verbatim)
        confirmed_at = utc_now()
        entry = {
            "id": "decision-0001",
            "decision_contract_version": 3,
            "human_utterance_verbatim": human_utterance_verbatim,
            "human_utterance_sha256": utterance_hash,
            "normalized_decision": packet["normalized_decision"],
            "presented_packet": packet,
            "presented_packet_hash": computed_packet_hash,
            "approved_via": {
                "type": "verbatim_human_utterance",
                "actor": approval_actor,
                "verdict": human_verdict,
                "utterance_sha256": utterance_hash,
                "presented_packet_hash": computed_packet_hash,
            },
            "recorded_by": recorded_by,
            "decision_authority": decision_authority,
            "confirmed_at": confirmed_at,
        }
        state["decision"] = entry
        state["stage"] = "decided"
        self.store.record(state, "decision_confirmed", recorded_by, entry)
        return entry

    def _safe_target(self, state: Dict[str, Any], relative_path: str) -> Path:
        path = Path(relative_path)
        if path.is_absolute():
            raise OperatorError("unsafe_path", "Action path must be relative to the case work directory.")
        workdir = self.store.workdir(state["case_id"]).resolve()
        target = (workdir / path).resolve()
        try:
            target.relative_to(workdir)
        except ValueError:
            raise OperatorError("unsafe_path", "Action path escapes the case work directory.")
        return target

    def _validate_regular_target(self, target: Path) -> None:
        if not target.exists():
            return
        metadata = target.lstat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise OperatorError(
                "unsafe_target",
                "Action target must be one regular, non-hard-linked file.",
            )

    def read_action_content_file(
        self,
        relative_source: Path,
        case_id: Optional[str] = None,
    ) -> tuple[str, str]:
        """Read an inspectable UTF-8 action source only from this case workdir."""

        state = self.store.load(case_id)
        try:
            encoded = read_bounded_regular_bytes(
                self.store.workdir(state["case_id"]),
                relative_source,
                MAX_TEXT_ACTION_BYTES,
            )
        except OSError as exc:
            if exc.errno == errno.EFBIG:
                raise OperatorError(
                    "action_too_large",
                    f"write_text_file is limited to {MAX_TEXT_ACTION_BYTES} UTF-8 bytes so the human can inspect the full content.",
                    {"maximum_bytes": MAX_TEXT_ACTION_BYTES},
                ) from exc
            raise OperatorError(
                "unsafe_content_source",
                "--content-file must name one regular, non-linked file inside the current case work directory.",
            ) from exc
        try:
            content = encoded.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise OperatorError("invalid_content_encoding", "--content-file must contain valid UTF-8 text.") from exc
        normalized = Path(*relative_source.parts).as_posix()
        return content, f"case-workdir:{normalized}"

    def action_preview(
        self,
        action_type: str,
        relative_path: str,
        content: str,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if action_type not in ACTION_TYPES:
            raise OperatorError("invalid_action_type", f"Supported actions: {', '.join(sorted(ACTION_TYPES))}.")
        state = self.store.load(case_id)
        workspace_id = state.get("workspace_id")
        if not isinstance(workspace_id, str) or (
            len(workspace_id) != 32
            or any(character not in "0123456789abcdef" for character in workspace_id)
        ):
            raise OperatorError(
                "legacy_workspace_reapproval_required",
                "This historical case predates workspace-bound action hashes; keep it as evidence and create a new case before authorizing another action.",
                {"case_id": state["case_id"]},
            )
        target = self._safe_target(state, relative_path)
        self._validate_regular_target(target)
        try:
            previous, previous_mode = read_regular_entry(target)
        except FileNotFoundError:
            previous, previous_mode = None, None
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_TEXT_ACTION_BYTES:
            raise OperatorError(
                "action_too_large",
                f"write_text_file is limited to {MAX_TEXT_ACTION_BYTES} UTF-8 bytes so the human can inspect the full content.",
                {"actual_bytes": len(encoded), "maximum_bytes": MAX_TEXT_ACTION_BYTES},
            )
        normalized_path = target.relative_to(self.store.workdir(state["case_id"]).resolve()).as_posix()
        action_spec = {
            "action_spec_version": 4,
            "case_id": state["case_id"],
            "workspace_id": workspace_id,
            "type": action_type,
            "path": normalized_path,
            "content_sha256": sha256_bytes(encoded),
            "expected_before_exists": previous is not None,
            "expected_before_sha256": sha256_bytes(previous) if previous is not None else None,
            "expected_before_mode": previous_mode,
        }
        action_hash = sha256_text(canonical_json(action_spec))
        return {
            "dry_run": True,
            "action_spec_version": action_spec["action_spec_version"],
            "case_id": state["case_id"],
            "workspace_id": workspace_id,
            "action_spec": action_spec,
            "action_hash": action_hash,
            "type": action_type,
            "path": normalized_path,
            "would_overwrite": previous is not None,
            "before_sha256": sha256_bytes(previous) if previous is not None else None,
            "before_mode": previous_mode,
            "after_sha256": sha256_bytes(encoded),
            "bytes": len(encoded),
            "maximum_bytes": MAX_TEXT_ACTION_BYTES,
            "content": content,
            "preview": content,
        }

    def act(
        self,
        action_type: str,
        relative_path: str,
        content: str,
        actor: str,
        confirm_human: bool,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        if action_type not in ACTION_TYPES:
            raise OperatorError("invalid_action_type", f"Supported actions: {', '.join(sorted(ACTION_TYPES))}.")
        state = self.store.load(case_id)
        self._require_stage(state, ["decided", "acted"], "act")
        decision = state.get("decision")
        decision_version = decision.get("decision_contract_version") if decision else None
        if decision_version == 3:
            approval = decision.get("approved_via") or {}
            if decision.get("decision_authority") != "human" or approval.get("actor") != "human":
                raise OperatorError("decision_required", "A human-authority decision is required before action.")
            decision_packet = decision.get("presented_packet") or {}
            if sha256_text(canonical_json(decision_packet)) != decision.get("presented_packet_hash"):
                raise OperatorError("decision_integrity_error", "The stored decision packet hash does not match its content.")
        else:
            if not decision or decision.get("confirmed_by") != "human":
                raise OperatorError("decision_required", "A human-confirmed decision is required before action.")
            decision_packet = decision
        reflective_authorization = decision_version in {2, 3}
        if not reflective_authorization and not confirm_human:
            raise OperatorError(
                "human_confirmation_required",
                "A legacy decision requires explicit --confirm-human again at execution.",
            )
        if action_type not in decision_packet.get("allowed_actions", []):
            raise OperatorError("action_not_authorized", "The confirmed decision did not authorize this action type.")
        preview = self.action_preview(action_type, relative_path, content, state["case_id"])
        approved_action_hashes = decision_packet.get("approved_action_hashes", [])
        if reflective_authorization:
            request_spec = preview["action_spec"]
            already_executed = next(
                (
                    item
                    for item in state["actions"]
                    if item.get("decision_id") == decision.get("id")
                    and (item.get("action_spec") or {}).get("type") == request_spec["type"]
                    and (item.get("action_spec") or {}).get("path") == request_spec["path"]
                    and (item.get("action_spec") or {}).get("content_sha256") == request_spec["content_sha256"]
                ),
                None,
            )
            if already_executed is not None:
                raise OperatorError(
                    "action_already_executed",
                    "A version 2 decision authorizes each exact action only once.",
                    {
                        "action_id": already_executed.get("id"),
                        "approved_action_hash": already_executed.get("action_hash"),
                    },
                )
            authorized_action_spec = preview["action_spec"]
            authorized_action_hash = preview["action_hash"]
        else:
            authorized_action_spec = {
                "type": preview["action_spec"]["type"],
                "path": preview["action_spec"]["path"],
                "content_sha256": preview["action_spec"]["content_sha256"],
            }
            authorized_action_hash = sha256_text(canonical_json(authorized_action_spec))
        if authorized_action_hash not in approved_action_hashes:
            raise OperatorError(
                "action_hash_mismatch",
                "The exact action was not approved by the human-confirmed decision.",
                {"computed_action_hash": authorized_action_hash},
            )
        target = self._safe_target(state, relative_path)
        self._validate_regular_target(target)
        action_id = self._entry_id("action", state["actions"])
        try:
            before, before_mode = read_regular_entry(target)
        except FileNotFoundError:
            before, before_mode = None, None
        backup_path: Optional[Path] = None
        backup_reference: Optional[str] = None
        if before is not None:
            backup_reference = f"backups/{action_id}.bak"
            backup_path = self.store.case_dir(state["case_id"]) / backup_reference
            atomic_write_bytes(backup_path, before)
        encoded = content.encode("utf-8")
        try:
            actual_before, actual_before_mode = atomic_write_bytes(
                target,
                encoded,
                expected_before_exists=authorized_action_spec.get("expected_before_exists"),
                expected_before_sha256=authorized_action_spec.get("expected_before_sha256"),
                expected_before_mode=authorized_action_spec.get("expected_before_mode"),
            )
        except BaseException:
            if backup_path is not None and before is not None:
                try:
                    unlink_regular_file(backup_path, sha256_bytes(before), 0o600)
                except OSError:
                    pass
            raise
        if actual_before is not None:
            if backup_path is None:
                backup_reference = f"backups/{action_id}.bak"
                backup_path = self.store.case_dir(state["case_id"]) / backup_reference
            if actual_before != before:
                atomic_write_bytes(backup_path, actual_before)
        elif backup_path is not None and before is not None:
            unlink_regular_file(backup_path, sha256_bytes(before), 0o600)
            backup_path = None
            backup_reference = None
        after_mode = actual_before_mode if actual_before_mode is not None else 0o600
        entry = {
            "id": action_id,
            "type": action_type,
            "path": str(target.relative_to(self.store.workdir(state["case_id"]))),
            "status": "executed",
            "actor": actor_value(actor),
            "decision_id": decision["id"],
            "authorized_by_decision_id": decision["id"],
            "executed_by": actor_value(actor),
            "action_spec": authorized_action_spec,
            "action_hash": authorized_action_hash,
            "before_existed": actual_before is not None,
            "before_sha256": sha256_bytes(actual_before) if actual_before is not None else None,
            "before_mode": actual_before_mode,
            "after_sha256": sha256_bytes(encoded),
            "after_mode": after_mode,
            "bytes": len(encoded),
            "backup": backup_reference,
            "reversible": True,
            "created_at": utc_now(),
        }
        if not reflective_authorization:
            entry["confirmed_by"] = "human"
        state["actions"].append(entry)
        state["stage"] = "acted"
        self.store.record(state, "action_executed", actor, entry)
        return entry

    def undo_action(
        self,
        action_id: str,
        actor: str,
        confirm_human: bool,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        state = self.store.load(case_id)
        if not confirm_human:
            raise OperatorError("human_confirmation_required", "Undo requires explicit --confirm-human.")
        original = next((item for item in state["actions"] if item["id"] == action_id), None)
        if not original:
            raise OperatorError("action_not_found", f"Action '{action_id}' was not found.")
        if original.get("status") != "executed":
            raise OperatorError("action_not_reversible", "Only an executed, not-yet-undone action can be undone.")
        target = self._safe_target(state, original["path"])
        if not target.exists():
            raise OperatorError("undo_conflict", "Target is missing; undo would overwrite a later change.")
        self._validate_regular_target(target)
        current, current_mode = read_regular_entry(target)
        if sha256_bytes(current) != original.get("after_sha256"):
            raise OperatorError("undo_conflict", "Target changed after the action; refusing destructive undo.")
        if original.get("after_mode") is not None and current_mode != original["after_mode"]:
            raise OperatorError("undo_conflict", "Target mode changed after the action; refusing destructive undo.")
        if original["before_existed"]:
            backup_root = self.store.backups_dir(state["case_id"])
            stored_backup = Path(original["backup"]).expanduser()
            backup = Path(
                os.path.abspath(
                    str(stored_backup if stored_backup.is_absolute() else self.store.case_dir(state["case_id"]) / stored_backup)
                )
            )
            try:
                backup.relative_to(backup_root)
            except ValueError:
                raise OperatorError("backup_integrity_error", "Action backup escapes the case backup directory.")
            if not backup.exists():
                raise OperatorError("backup_missing", "Cannot undo because the action backup is missing.")
            self._validate_regular_target(backup)
            previous = read_regular_bytes(backup)
            if sha256_bytes(previous) != original.get("before_sha256"):
                raise OperatorError("backup_integrity_error", "Action backup checksum does not match the recorded original.")
            atomic_write_bytes(
                target,
                previous,
                expected_before_exists=True,
                expected_before_sha256=original["after_sha256"],
                expected_before_mode=original.get("after_mode"),
            )
        else:
            unlink_regular_file(target, original["after_sha256"], original.get("after_mode"))
        original["status"] = "undone"
        original["undone_at"] = utc_now()
        original["undone_by"] = actor_value(actor)
        payload = {"action_id": action_id, "path": original["path"], "restored_previous": original["before_existed"]}
        self.store.record(state, "action_undone", actor, payload)
        return payload

    def observe(
        self,
        text: str,
        outcome: str,
        actor: str,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        if outcome not in {"expected", "unexpected", "mixed"}:
            raise OperatorError("invalid_outcome", "Outcome must be expected, unexpected, or mixed.")
        state = self.store.load(case_id)
        self._require_stage(state, ["acted", "observed"], "observe")
        entry = {
            "id": self._entry_id("observation", state["observations"]),
            "text": text.strip(),
            "outcome": outcome,
            "actor": actor_value(actor),
            "created_at": utc_now(),
        }
        state["observations"].append(entry)
        state["stage"] = "observed"
        self.store.record(state, "observation_added", actor, entry)
        return entry

    def revise_rule(
        self,
        old: str,
        new: str,
        reason: str,
        actor: str,
        confirm_human: bool,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        state = self.store.load(case_id)
        self._require_stage(state, ["observed", "revised"], "revise-rule")
        if actor != "human" or not confirm_human:
            raise OperatorError(
                "human_confirmation_required",
                "Changing a reusable rule requires --actor human and explicit --confirm-human.",
            )
        entry = {
            "id": self._entry_id("rule-revision", state["rule_revisions"]),
            "old": old.strip(),
            "new": new.strip(),
            "reason": reason.strip(),
            "actor": actor_value(actor),
            "confirmed_by": "human",
            "created_at": utc_now(),
        }
        state["rule_revisions"].append(entry)
        state["stage"] = "revised"
        self.store.record(state, "rule_revised", actor, entry)
        return entry

    def _build_rule_revision_packet_v2(
        self,
        old: str,
        new: str,
        reason: str,
        rule_author: str,
        case_id: Optional[str] = None,
    ) -> tuple[Dict[str, Any], Dict[str, Any], str]:
        actor_value(rule_author)
        state = self.store.load(case_id)
        self._require_stage(state, ["observed", "revised"], "rule-preview")
        required = {"old": old, "new": new, "reason": reason}
        missing = sorted(name for name, value in required.items() if not isinstance(value, str) or not value.strip())
        if missing:
            raise OperatorError(
                "incomplete_rule_revision_packet",
                "A rule revision packet requires the old rule, new rule, and reason.",
                {"missing": missing},
            )
        packet = {
            "rule_revision_packet_version": 1,
            "case_id": state["case_id"],
            "old": old.strip(),
            "new": new.strip(),
            "reason": reason.strip(),
            "authored_by": rule_author,
            "required_human_verdict": "approve",
        }
        return state, packet, sha256_text(canonical_json(packet))

    def preview_rule_revision_v2(
        self,
        old: str,
        new: str,
        reason: str,
        rule_author: str,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        _, packet, packet_hash = self._build_rule_revision_packet_v2(old, new, reason, rule_author, case_id)
        return {
            "dry_run": True,
            "rule_revision_packet": packet,
            "rule_revision_packet_hash": packet_hash,
            "writes": False,
        }

    def revise_rule_v2(
        self,
        old: str,
        new: str,
        reason: str,
        rule_author: str,
        human_utterance_verbatim: Optional[str],
        presented_packet_hash: Optional[str],
        approval_actor: str,
        recorded_by: str,
        decision_authority: str,
        human_verdict: Optional[str],
        confirm_human: bool,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(rule_author)
        actor_value(approval_actor)
        actor_value(recorded_by)
        actor_value(decision_authority)
        if approval_actor != "human" or decision_authority != "human" or confirm_human is not True:
            raise OperatorError(
                "human_decision_authority_required",
                "A provenance-aware rule revision requires a human approval actor, human decision authority, and explicit confirmation.",
            )
        if human_verdict != "approve":
            raise OperatorError(
                "rule_revision_not_approved",
                "A literal utterance is not rule approval by itself; record the separate structured human verdict 'approve'.",
                {"human_verdict": human_verdict},
            )
        if not isinstance(human_utterance_verbatim, str) or not human_utterance_verbatim.strip():
            raise OperatorError(
                "verbatim_human_utterance_required",
                "Record the person's exact rule-approval utterance without rewriting it.",
            )
        self._require_exact_human_approval_utterance(human_utterance_verbatim)
        if not isinstance(presented_packet_hash, str) or (
            len(presented_packet_hash) != 64
            or any(char not in "0123456789abcdef" for char in presented_packet_hash)
        ):
            raise OperatorError(
                "invalid_rule_revision_packet_hash",
                "The approved rule revision packet hash must be a lowercase 64-character SHA-256 value.",
            )
        state, packet, computed_packet_hash = self._build_rule_revision_packet_v2(
            old,
            new,
            reason,
            rule_author,
            case_id,
        )
        if presented_packet_hash != computed_packet_hash:
            raise OperatorError(
                "rule_revision_packet_hash_mismatch",
                "The rule revision differs from the exact packet presented for human approval.",
                {
                    "presented_packet_hash": presented_packet_hash,
                    "computed_packet_hash": computed_packet_hash,
                },
            )
        utterance_hash = sha256_text(human_utterance_verbatim)
        entry = {
            "id": self._entry_id("rule-revision", state["rule_revisions"]),
            "rule_revision_contract_version": 2,
            "old": packet["old"],
            "new": packet["new"],
            "reason": packet["reason"],
            "authored_by": packet["authored_by"],
            "human_utterance_verbatim": human_utterance_verbatim,
            "human_utterance_sha256": utterance_hash,
            "rule_revision_packet": packet,
            "rule_revision_packet_hash": computed_packet_hash,
            "approved_via": {
                "type": "verbatim_human_utterance",
                "actor": approval_actor,
                "verdict": human_verdict,
                "utterance_sha256": utterance_hash,
                "rule_revision_packet_hash": computed_packet_hash,
            },
            "recorded_by": recorded_by,
            "decision_authority": decision_authority,
            "created_at": utc_now(),
        }
        state["rule_revisions"].append(entry)
        state["stage"] = "revised"
        self.store.record(state, "rule_revised", recorded_by, entry)
        return entry

    def export_preview(
        self,
        formats: List[str],
        output_dir: Optional[Path],
        redact: bool,
        case_id: Optional[str] = None,
        confirm_sensitive: bool = False,
    ) -> Dict[str, Any]:
        if not redact and not confirm_sensitive:
            raise OperatorError(
                "sensitive_confirmation_required",
                "Showing an unredacted export preview requires --confirm-sensitive.",
            )
        state = self.store.load(case_id)
        workspace_id = state.get("workspace_id")
        if not isinstance(workspace_id, str):
            raise OperatorError(
                "legacy_workspace_reapproval_required",
                "This historical case predates workspace-bound export hashes; keep it as evidence and create a new case before exporting again.",
                {"case_id": state["case_id"]},
            )
        default_destination = output_dir is None
        requested = output_dir or (self.store.case_dir(state["case_id"]) / "exports")
        resolved = validate_directory_path_without_symlinks(requested)
        extensions = {"markdown": "md", "html": "html"}
        normalized_formats = sorted(set(formats))
        filenames = [f"{state['case_id']}.{extensions[format_name]}" for format_name in normalized_formats]
        existing = [
            filename
            for filename in filenames
            if (resolved / filename).exists()
        ]
        if existing:
            raise OperatorError(
                "export_destination_exists",
                "Export refuses to overwrite an existing report; choose a new directory or remove it explicitly outside this command.",
                {"files": existing},
            )
        destination_text = str(resolved)
        snapshot_at = state.get("updated_at") or state.get("created_at")
        if not isinstance(snapshot_at, str) or not snapshot_at:
            raise OperatorError("invalid_state", "The case has no stable snapshot timestamp for export.")
        rendered_files = build_export_files(state, normalized_formats, bool(redact), snapshot_at)
        rendered_hashes = {
            filename: sha256_bytes(content)
            for filename, content in sorted(rendered_files.items())
        }
        rendered_text = {
            filename: content.decode("utf-8")
            for filename, content in sorted(rendered_files.items())
        }
        export_spec = {
            "export_spec_version": 2,
            "case_id": state["case_id"],
            "workspace_id": workspace_id,
            "state_sha256": sha256_text(canonical_json(state)),
            "last_event_hash": state.get("last_event_hash"),
            "event_count": state.get("event_count"),
            "snapshot_at": snapshot_at,
            "formats": normalized_formats,
            "redacted": bool(redact),
            "destination_kind": "case-default" if default_destination else "custom-local",
            "destination_sha256": sha256_text(destination_text),
            "files": filenames,
            "file_sha256": rendered_hashes,
        }
        return {
            "dry_run": True,
            "writes": False,
            "destination": (
                f"cases/{state['case_id']}/exports"
                if default_destination
                else destination_text
            ),
            "export_spec": export_spec,
            "export_hash": sha256_text(canonical_json(export_spec)),
            "file_contents_utf8": rendered_text,
            "_resolved_destination": resolved,
            "_rendered_files": rendered_files,
        }

    def export(
        self,
        formats: List[str],
        output_dir: Optional[Path],
        redact: bool,
        actor: str,
        confirm_human: bool,
        confirm_sensitive: bool,
        approved_export_hash: Optional[str],
        case_id: Optional[str] = None,
        human_utterance_verbatim: Optional[str] = None,
        human_verdict: Optional[str] = None,
    ) -> Dict[str, Any]:
        actor_value(actor)
        if not confirm_human:
            raise OperatorError("human_confirmation_required", "Export requires explicit --confirm-human.")
        if human_verdict != "approve":
            raise OperatorError(
                "export_not_approved",
                "Export requires the separate structured human verdict 'approve'.",
                {"human_verdict": human_verdict},
            )
        self._require_exact_human_approval_utterance(human_utterance_verbatim)
        if not approved_export_hash:
            raise OperatorError(
                "export_hash_required",
                "Export requires --approve-export-hash from a separate export --preview call.",
            )
        if not redact and not confirm_sensitive:
            raise OperatorError(
                "sensitive_confirmation_required",
                "Disabling automated redaction also requires --confirm-sensitive.",
            )
        preview = self.export_preview(
            formats,
            output_dir,
            redact,
            case_id,
            confirm_sensitive=confirm_sensitive,
        )
        computed_export_hash = preview["export_hash"]
        if approved_export_hash != computed_export_hash:
            raise OperatorError(
                "export_hash_mismatch",
                "The export state, rendered files, destination, formats, or redaction setting differs from the approved preview.",
                {"computed_export_hash": computed_export_hash},
            )
        state = self.store.load(case_id)
        resolved = preview.pop("_resolved_destination")
        rendered_files = preview.pop("_rendered_files")
        try:
            result = export_case(
                state,
                resolved,
                preview["export_spec"]["formats"],
                redact,
                exported_at=preview["export_spec"]["snapshot_at"],
                prepared_files=rendered_files,
            )
        except FileExistsError as exc:
            filename = Path(exc.filename).name if exc.filename else "report"
            raise OperatorError(
                "export_destination_exists",
                "Export destination appeared during creation; no existing report was overwritten.",
                {"files": [filename]},
            ) from exc
        event_files = [Path(file_path).name for file_path in result["files"]]
        utterance_hash = sha256_text(human_utterance_verbatim)
        self.store.record(state, "case_exported", actor, {
            "formats": preview["export_spec"]["formats"],
            "redacted": redact,
            "files": event_files,
            "export_spec": preview["export_spec"],
            "approved_export_hash": approved_export_hash,
            "confirmed_by": "human",
            "approved_via": {
                "type": "verbatim_human_utterance",
                "actor": "human",
                "verdict": human_verdict,
                "utterance_sha256": utterance_hash,
                "export_hash": approved_export_hash,
            },
            "recorded_by": actor,
            "sensitive_export_confirmed": bool(confirm_sensitive),
        })
        result["export_hash"] = approved_export_hash
        return result
