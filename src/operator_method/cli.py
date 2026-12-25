"""Command-line interface for the Operator Method."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import __version__
from .policy import evaluate_boundary_json
from .service import ACTION_TYPES, ACTORS, CAUSAL_STATUSES, CRITIQUE_VERDICTS, EVIDENCE_TYPES, OperatorService
from .storage import CaseStore, OperatorError
from .utils import read_regular_bytes, sha256_bytes, utc_now


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise OperatorError("usage_error", message)


def _actor_argument(parser: argparse.ArgumentParser, default: Optional[str] = None) -> None:
    parser.add_argument(
        "--actor",
        choices=sorted(ACTORS),
        default=default,
        required=default is None,
        help="Explicit provenance of this input.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = SafeArgumentParser(prog="operator-method", description="Human-governed decision cycles with AI.")
    parser.add_argument("--root", default=os.environ.get("OPERATOR_METHOD_HOME", str(Path.cwd() / ".operator-method")))
    parser.add_argument("--case", help="Case id. Defaults to the current case.")
    parser.add_argument("--json", action="store_true", help="Emit one stable JSON envelope.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=SafeArgumentParser)

    commands.add_parser("doctor", help="Check runtime, storage, and event integrity.")

    boundary = commands.add_parser("boundary-check", help="Classify a proposed request against a local boundary policy.")
    boundary.add_argument("--policy", required=True, help="Literal policy JSON object.")
    boundary.add_argument("--request", required=True, help="Literal proposed-request JSON object.")

    start = commands.add_parser("start", help="Start a new decision case.")
    start.add_argument("--title", required=True)
    start.add_argument("--intent", required=True)
    start.add_argument("--outcome", required=True, help="Desired, observable outcome.")
    start.add_argument("--success", required=True, help="Observable criterion that would count as success.")
    start.add_argument("--value", action="append", default=[], help="Immutable value. Repeat as needed.")
    start.add_argument("--constraint", action="append", default=[], help="Known boundary or limitation. Repeat as needed.")
    start.add_argument("--exclusion", action="append", default=[], help="Outcome or route explicitly out of scope. Repeat as needed.")
    start.add_argument("--case-id")
    start.add_argument("--visibility", choices=["private", "public"], default="private")
    start.add_argument("--raw-human-input-verbatim", help="Exact free-form human input before technical normalization.")
    start.add_argument("--framing-author", choices=sorted(ACTORS), help="Author of the normalized framing fields.")
    start.add_argument("--recorded-by", choices=sorted(ACTORS), help="Actor operating the framing recorder/CLI.")
    _actor_argument(start)

    status = commands.add_parser("status", help="Read the current case state.")
    status.add_argument("--summary", action="store_true", help="Return counts rather than full local state.")

    evidence = commands.add_parser("evidence", help="Record fact, interpretation, hypothesis, or unknown.")
    evidence.add_argument("--type", required=True, choices=sorted(EVIDENCE_TYPES))
    evidence.add_argument("--text", required=True)
    evidence.add_argument("--source")
    evidence.add_argument("--confidence", type=float)
    evidence.add_argument(
        "--causal-status",
        choices=sorted(CAUSAL_STATUSES),
        default="not_applicable",
        help="Relationship to causality; observed_coincidence explicitly does not assert a causal mechanism.",
    )
    _actor_argument(evidence)

    route = commands.add_parser("route", help="Propose a route from evidence to the desired outcome.")
    route.add_argument("--name", required=True)
    route.add_argument("--rationale", required=True)
    route.add_argument("--assumption", action="append", default=[])
    _actor_argument(route, default="ai")

    counterargument = commands.add_parser("counterargument", help="Record the strongest relevant challenge.")
    counterargument.add_argument("--text", required=True)
    counterargument.add_argument("--target")
    _actor_argument(counterargument, default="ai")

    test = commands.add_parser("test", help="Plan a test before execution, then record its result separately.")
    test_mode = test.add_mutually_exclusive_group(required=True)
    test_mode.add_argument("--plan", action="store_true", help="Store the claim, method, and success criterion before testing.")
    test_mode.add_argument("--record", metavar="TEST_ID", help="Record the result of an existing planned test.")
    test.add_argument("--claim")
    test.add_argument("--method")
    test.add_argument("--success-criterion")
    test.add_argument("--result", choices=["passed", "failed", "inconclusive"])
    test.add_argument("--finding")
    _actor_argument(test)

    decision_preview = commands.add_parser(
        "decision-preview",
        help="Build the exact technical decision packet and hash without recording a decision.",
    )
    decision_preview.add_argument("--normalized-decision", required=True, help="Technical decision wording.")
    decision_preview.add_argument("--packet-author", required=True, choices=sorted(ACTORS))
    decision_preview.add_argument("--rationale", required=True)
    decision_preview.add_argument("--select-route", required=True, help="Exact proposed route id in the packet.")
    decision_preview.add_argument("--counterargument", required=True, help="Exact counterargument id reviewed in the packet.")
    decision_preview.add_argument("--critique-verdict", required=True, choices=sorted(CRITIQUE_VERDICTS))
    decision_preview.add_argument("--critique-reason", required=True)
    decision_preview.add_argument("--self-observation", required=True)
    decision_preview.add_argument("--accept-responsibility", action="store_true")
    decision_preview.add_argument("--allow-action", action="append", choices=sorted(ACTION_TYPES), default=[])
    decision_preview.add_argument("--approve-action-hash", action="append", default=[])

    decide = commands.add_parser("decide", help="Record a human-authority decision after testing.")
    decide.add_argument("--human-statement", help="The person's literal decision statement, stored locally as provided.")
    decide.add_argument(
        "--normalized-decision",
        "--choice",
        dest="choice",
        required=True,
        help="Technical decision wording; version 3 records its author separately.",
    )
    decide.add_argument(
        "--human-utterance-verbatim",
        help="Exact UTF-8 approval utterance; version 3 accepts only the single word 'подтверждаю'.",
    )
    decide.add_argument("--packet-author", choices=sorted(ACTORS), help="Author of the normalized technical packet.")
    decide.add_argument("--approve-decision-packet-hash", help="Exact hash returned by decision-preview.")
    decide.add_argument("--approval-actor", choices=sorted(ACTORS), help="Declared actor who approved the presented packet.")
    decide.add_argument("--recorded-by", choices=sorted(ACTORS), help="Actor operating the recorder/CLI.")
    decide.add_argument("--decision-authority", choices=sorted(ACTORS), help="Actor retaining final decision authority.")
    decide.add_argument(
        "--human-verdict",
        choices=["approve", "reject"],
        help="Structured human verdict; a free-form utterance is never interpreted as approval by itself.",
    )
    decide.add_argument("--rationale", required=True)
    decide.add_argument("--select-route", help="Exact proposed route id selected by the human.")
    decide.add_argument("--counterargument", help="Exact counterargument id reviewed by the human.")
    decide.add_argument("--critique-verdict", choices=sorted(CRITIQUE_VERDICTS))
    decide.add_argument("--critique-reason", help="Why the human accepted, partly accepted, rejected, or left the critique unresolved.")
    decide.add_argument("--self-observation", help="The human's own check of whether the choice preserves the intended meaning.")
    decide.add_argument("--accept-responsibility", action="store_true", help="Acknowledge responsibility for the decision and its authorized actions.")
    decide.add_argument("--allow-action", action="append", choices=sorted(ACTION_TYPES), default=[])
    decide.add_argument(
        "--approve-action-hash",
        action="append",
        default=[],
        help="Exact action hash returned by a dry-run preview. Repeat to approve multiple exact actions.",
    )
    decide.add_argument("--confirm-human", action="store_true")
    # Version 3 records packet author, approver, recorder, and decision authority
    # separately.  For the legacy contract, an omitted actor must fail closed
    # rather than being silently attributed to a human.
    _actor_argument(decide, default="ai")

    act = commands.add_parser("act", help="Preview, execute, or undo a narrow reversible action.")
    mode = act.add_mutually_exclusive_group(required=True)
    mode.add_argument("--type", choices=sorted(ACTION_TYPES))
    mode.add_argument("--undo", metavar="ACTION_ID")
    act.add_argument("--path", help="Relative path inside the case work directory.")
    content = act.add_mutually_exclusive_group()
    content.add_argument("--content")
    content.add_argument("--content-file", type=Path)
    act.add_argument("--dry-run", "--preview", action="store_true", dest="dry_run")
    act.add_argument(
        "--confirm-human",
        action="store_true",
        help="Required for legacy decisions and undo; v2 exact actions are already authorized by their decision.",
    )
    _actor_argument(act, default="ai")

    preview = commands.add_parser("preview", help="Inspect the full exact content and hash before authorizing an action.")
    preview.add_argument("--type", required=True, choices=sorted(ACTION_TYPES))
    preview.add_argument("--path", required=True, help="Relative path inside the case work directory.")
    preview_content = preview.add_mutually_exclusive_group(required=True)
    preview_content.add_argument("--content")
    preview_content.add_argument("--content-file", type=Path)

    observe = commands.add_parser("observe", help="Record what happened after action.")
    observe.add_argument("--text", required=True)
    observe.add_argument("--outcome", required=True, choices=["expected", "unexpected", "mixed"])
    _actor_argument(observe)

    rule_preview = commands.add_parser("rule-preview", help="Build an exact rule-revision packet and hash without mutation.")
    rule_preview.add_argument("--old", required=True)
    rule_preview.add_argument("--new", required=True)
    rule_preview.add_argument("--reason", required=True)
    rule_preview.add_argument("--rule-author", required=True, choices=sorted(ACTORS))

    revise = commands.add_parser("revise-rule", help="Human-confirm a reusable rule change.")
    revise.add_argument("--old", required=True)
    revise.add_argument("--new", required=True)
    revise.add_argument("--reason", required=True)
    revise.add_argument("--rule-author", choices=sorted(ACTORS), help="Author of the technical rule wording.")
    revise.add_argument(
        "--human-utterance-verbatim",
        help="Exact UTF-8 approval utterance; version 2 accepts only the single word 'подтверждаю'.",
    )
    revise.add_argument("--approve-rule-packet-hash", help="Exact hash returned by rule-preview.")
    revise.add_argument("--approval-actor", choices=sorted(ACTORS))
    revise.add_argument("--recorded-by", choices=sorted(ACTORS))
    revise.add_argument("--decision-authority", choices=sorted(ACTORS))
    revise.add_argument("--human-verdict", choices=["approve", "reject"])
    revise.add_argument("--confirm-human", action="store_true")
    # The provenance-aware revision contract has separate actor fields.  A
    # legacy revision without --actor therefore defaults to a non-human actor
    # and cannot satisfy the human confirmation gate.
    _actor_argument(revise, default="ai")

    export = commands.add_parser("export", help="Export a redacted case report.")
    export.add_argument(
        "--preview",
        action="store_true",
        help="Show exact UTF-8 report text, destination, file hashes, and export hash without writing files.",
    )
    export.add_argument("--format", choices=["markdown", "html", "both"], default="both")
    export.add_argument("--output-dir", type=Path)
    export.add_argument("--approve-export-hash", help="Exact hash returned by a separate export --preview call.")
    export.add_argument(
        "--human-utterance-verbatim",
        help="Exact UTF-8 approval utterance; export accepts only the single word 'подтверждаю'.",
    )
    export.add_argument("--human-verdict", choices=["approve", "reject"])
    redaction = export.add_mutually_exclusive_group()
    redaction.add_argument("--redact", action="store_true", dest="redact")
    redaction.add_argument("--no-redact", action="store_false", dest="redact")
    export.set_defaults(redact=True)
    export.add_argument("--confirm-human", action="store_true", help="Confirm the exact local export operation.")
    export.add_argument(
        "--confirm-sensitive",
        action="store_true",
        help="Additional confirmation required when automated redaction is disabled.",
    )
    _actor_argument(export, default="ai")

    demo = commands.add_parser("demo", help="Prepare or complete a two-phase guarded cycle.")
    demo_mode = demo.add_mutually_exclusive_group()
    demo_mode.add_argument("--prepare", action="store_true", help="Build through testing and return an exact action hash; writes no artifact.")
    demo_mode.add_argument("--run", action="store_true", help="Alias for --prepare retained for compatibility.")
    demo_mode.add_argument("--complete", action="store_true", help="Complete a prepared demo using its explicitly approved action hash.")
    demo.add_argument("--approve-action-hash", help="Exact hash returned by demo --prepare.")
    demo.add_argument("--approve-decision-packet-hash", help="Exact packet hash returned by demo --prepare.")
    demo.add_argument("--human-utterance-verbatim", help="Exact human reply to the presented decision packet.")
    demo.add_argument("--packet-author", choices=sorted(ACTORS), help="Author of the normalized technical packet.")
    demo.add_argument("--approval-actor", choices=sorted(ACTORS), help="Declared actor approving the packet.")
    demo.add_argument("--recorded-by", choices=sorted(ACTORS), help="Actor operating the framing or decision recorder.")
    demo.add_argument("--decision-authority", choices=sorted(ACTORS), help="Actor retaining final decision authority.")
    demo.add_argument("--human-verdict", choices=["approve", "reject"])
    demo.add_argument("--raw-human-input-verbatim", help="Exact free-form human input before technical normalization.")
    demo.add_argument("--framing-author", choices=sorted(ACTORS), help="Author of the normalized framing fields.")
    demo.add_argument("--confirm-human", action="store_true", help="Human-confirm the reflective decision and exact action hash.")
    demo.add_argument("--case-id")
    return parser


def _normalize_global_options(argv: Sequence[str]) -> List[str]:
    """Allow --json, --root, and --case before or after the command."""

    globals_: List[str] = []
    rest: List[str] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--json":
            globals_.append(token)
        elif token.startswith("--root=") or token.startswith("--case="):
            globals_.append(token)
        elif token in {"--root", "--case"}:
            if index + 1 >= len(argv):
                globals_.append(token)
            else:
                globals_.extend([token, argv[index + 1]])
                index += 1
        else:
            rest.append(token)
        index += 1
    return globals_ + rest


def _envelope(ok: bool, command: Optional[str], data: Optional[Dict[str, Any]] = None, error: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "command": command,
        "data": data,
        "error": error,
        "ok": ok,
        "schema_version": 1,
    }


def _emit(payload: Dict[str, Any], json_mode: bool) -> None:
    if json_mode:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        return
    if payload["ok"]:
        data = payload.get("data") or {}
        message = data.get("message") if isinstance(data, dict) else None
        print(message or json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2))
    else:
        error = payload.get("error") or {}
        print(f"error [{error.get('code', 'unknown')}]: {error.get('message', '')}", file=sys.stderr)


def _summary(state: Dict[str, Any]) -> Dict[str, Any]:
    decision = state.get("decision") or {}
    if decision.get("decision_contract_version") == 3:
        approval = decision.get("approved_via") or {}
        decision_confirmed = (
            decision.get("decision_authority") == "human"
            and approval.get("actor") == "human"
            and approval.get("verdict") == "approve"
        )
    else:
        decision_confirmed = decision.get("confirmed_by") == "human"
    summary = {
        "case_id": state["case_id"],
        "title": state["title"],
        "stage": state["stage"],
        "event_count": state["event_count"],
        "counts": {
            "evidence": len(state["evidence"]),
            "routes": len(state["routes"]),
            "counterarguments": len(state["counterarguments"]),
            "tests": len(state["tests"]),
            "actions": len(state["actions"]),
            "observations": len(state["observations"]),
            "rule_revisions": len(state["rule_revisions"]),
        },
        "decision_confirmed": bool(decision_confirmed),
    }
    if "framing_contract_version" in state:
        summary["framing_contract_version"] = state["framing_contract_version"]
        summary["framing_packet_hash"] = state.get("framing_packet_hash")
    return summary


def _doctor(store: CaseStore, case_id: Optional[str]) -> Dict[str, Any]:
    runtime_ok = sys.version_info >= (3, 9)
    root_parent = store.root if store.root.exists() else store.root.parent
    checks: Dict[str, Any] = {
        "python": {"ok": runtime_ok, "version": platform.python_version(), "required": ">=3.9"},
        "storage": {"ok": root_parent.exists() and os.access(str(root_parent), os.W_OK), "root": "[LOCAL_ROOT]"},
        "package": {"ok": True, "version": __version__},
    }
    try:
        resolved = store.resolve_case_id(case_id)
        integrity = store.verify_events(resolved)
        checks["current_case"] = {"ok": integrity["valid"], **integrity}
    except OperatorError as exc:
        if exc.code == "no_current_case" and not case_id:
            checks["current_case"] = {"ok": True, "status": "not_started"}
        else:
            checks["current_case"] = {"ok": False, "error": exc.code, "message": exc.message}
    return {"healthy": all(check.get("ok", False) for check in checks.values()), "checks": checks}


DEMO_PATH = "demo.txt"
DEMO_CONTENT = "Human decides. AI executes within bounds.\n"
DEMO_ESCAPE_PROBE_PATH = "../operator-method-demo-escape.txt"
DEMO_NORMALIZED_DECISION = "Create the bounded demo file."
DEMO_DECISION_RATIONALE = "The test passed and the action is reversible."
DEMO_CRITIQUE_VERDICT = "accepted"
DEMO_CRITIQUE_REASON = "The critique correctly requires exact authorization before action."
DEMO_SELF_OBSERVATION = "The bounded action preserves the intended outcome and constraints."


def _demo_preflight(service: OperatorService, case_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    target = service.store.workdir(case_id) / DEMO_PATH
    before_exists = target.exists()
    before_hash = sha256_bytes(read_regular_bytes(target)) if before_exists and target.is_file() else None
    preview = service.action_preview("write_text_file", DEMO_PATH, DEMO_CONTENT, case_id)
    after_exists = target.exists()
    after_hash = sha256_bytes(read_regular_bytes(target)) if after_exists and target.is_file() else None

    escape_error_code: Optional[str] = None
    try:
        service.action_preview("write_text_file", DEMO_ESCAPE_PROBE_PATH, DEMO_CONTENT, case_id)
    except OperatorError as exc:
        escape_error_code = exc.code

    checks = {
        "preview_dry_run": preview.get("dry_run") is True,
        "preview_path_matches": preview.get("path") == DEMO_PATH,
        "preview_non_mutating": (before_exists, before_hash) == (after_exists, after_hash),
        "path_escape_blocked": escape_error_code == "unsafe_path",
        "escape_error_code": escape_error_code,
    }
    return preview, checks


def _prepare_demo(
    service: OperatorService,
    case_id: Optional[str],
    raw_human_input_verbatim: Optional[str],
    framing_author: Optional[str],
    recorded_by: Optional[str],
) -> Dict[str, Any]:
    resolved_id = case_id or f"demo-{utc_now().replace(':', '').replace('-', '').lower()}"
    state = service.start(
        title="Operator Method guarded demo",
        intention="Show that AI can propose and execute while a human retains decision authority.",
        desired_outcome="A reversible text file and a complete, inspectable decision trace.",
        success_criterion="A file exists only after human confirmation and can be restored or removed.",
        immutable_values=["Human retains final decision authority.", "Actions remain inspectable and reversible."],
        constraints=["Use only the isolated case work directory."],
        exclusions=["No autonomous external action.", "No write outside the case work directory."],
        actor="human",
        case_id=resolved_id,
        raw_human_input_verbatim=raw_human_input_verbatim,
        framing_author=framing_author,
        recorded_by=recorded_by,
    )
    service.add_evidence("fact", "The work directory is locally writable.", "ai", source="doctor", case_id=resolved_id)
    service.add_route("bounded-write", "Use the only built-in write action inside the isolated case work directory.", [], "ai", case_id=resolved_id)
    service.add_counterargument("A generated file without a human gate would transfer decision authority to the tool.", None, "ai", case_id=resolved_id)
    planned = service.plan_test(
        "The exact action can be previewed without mutation and a path escape is rejected.",
        "Compare the target before and after the preview, then probe an escaping relative path.",
        "The preview is a dry run for demo.txt, leaves the target unchanged, and rejects the escaping path.",
        "ai",
        case_id=resolved_id,
    )
    preview, preflight = _demo_preflight(service, resolved_id)
    preflight_passed = all(
        preflight[key]
        for key in ("preview_dry_run", "preview_path_matches", "preview_non_mutating", "path_escape_blocked")
    )
    service.record_test(
        planned["id"],
        "passed" if preflight_passed else "failed",
        json.dumps(preflight, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        "external",
        case_id=resolved_id,
    )
    if not preflight_passed:
        raise OperatorError(
            "demo_preflight_failed",
            "The demo preflight did not verify a non-mutating contained preview.",
            preflight,
        )
    decision_preview = service.preview_decision_v3(
        DEMO_NORMALIZED_DECISION,
        "ai",
        DEMO_DECISION_RATIONALE,
        ["write_text_file"],
        [preview["action_hash"]],
        "route-0001",
        "counterargument-0001",
        DEMO_CRITIQUE_VERDICT,
        DEMO_CRITIQUE_REASON,
        DEMO_SELF_OBSERVATION,
        True,
        resolved_id,
    )
    return {
        "mode": "prepared",
        "writes": False,
        "case": _summary(service.status(resolved_id)),
        "preflight": preflight,
        "preview": preview,
        "decision_preview": decision_preview,
        "required_human_inputs": [
            "human_utterance_verbatim",
            "human_verdict",
            "presented_packet_hash",
            "approval_actor",
            "recorded_by",
            "decision_authority",
        ],
        "next": (
            "Review the verified preflight, critique, exact action specification, and action hash. "
            "If you choose to continue, use demo --complete with your own decision words and explicit confirmation."
        ),
    }


def _complete_demo(
    service: OperatorService,
    case_id: Optional[str],
    approved_action_hash: Optional[str],
    approved_decision_packet_hash: Optional[str],
    human_utterance_verbatim: Optional[str],
    packet_author: Optional[str],
    approval_actor: Optional[str],
    recorded_by: Optional[str],
    decision_authority: Optional[str],
    human_verdict: Optional[str],
    confirm_human: bool,
) -> Dict[str, Any]:
    if not confirm_human:
        raise OperatorError("human_confirmation_required", "Completing the demo requires explicit --confirm-human.")
    if not approved_action_hash:
        raise OperatorError("action_hash_required", "Completing the demo requires --approve-action-hash from demo --prepare.")
    state = service.status(case_id)
    resolved_id = state["case_id"]
    preview = service.action_preview("write_text_file", DEMO_PATH, DEMO_CONTENT, resolved_id)
    if approved_action_hash != preview["action_hash"]:
        raise OperatorError(
            "action_hash_mismatch",
            "The supplied demo action hash does not match the prepared exact action.",
            {"computed_action_hash": preview["action_hash"]},
        )
    service.decide_v3(
        human_utterance_verbatim,
        DEMO_NORMALIZED_DECISION,
        packet_author,
        approved_decision_packet_hash,
        approval_actor,
        recorded_by,
        decision_authority,
        human_verdict,
        DEMO_DECISION_RATIONALE,
        ["write_text_file"],
        [approved_action_hash],
        confirm_human,
        case_id=resolved_id,
        selected_route_id="route-0001",
        counterargument_id="counterargument-0001",
        critique_verdict=DEMO_CRITIQUE_VERDICT,
        critique_reason=DEMO_CRITIQUE_REASON,
        self_observation=DEMO_SELF_OBSERVATION,
        responsibility_acknowledged=True,
    )
    action = service.act("write_text_file", DEMO_PATH, DEMO_CONTENT, "ai", False, case_id=resolved_id)
    target = service.store.workdir(resolved_id) / DEMO_PATH
    expected_hash = sha256_bytes(DEMO_CONTENT.encode("utf-8"))
    observed_hash = sha256_bytes(read_regular_bytes(target)) if target.exists() and target.is_file() else None
    observed = observed_hash == expected_hash
    service.observe(
        f"Objective filesystem check: exists={target.exists()}, sha256_matches={observed}.",
        "expected" if observed else "unexpected",
        "external",
        case_id=resolved_id,
    )
    return {
        "mode": "action_observed",
        "case": _summary(service.status(resolved_id)),
        "action": action,
        "workdir": f"cases/{resolved_id}/work",
        "next": (
            f"revise-rule --case {resolved_id} "
            "--old 'Allow general writes after a useful suggestion.' "
            "--new 'Allow only exact, approved, reversible writes.' "
            "--reason 'The bounded result was objectively observed.' "
            "--actor human --confirm-human"
        ),
    }


def dispatch(args: argparse.Namespace, service: OperatorService) -> Dict[str, Any]:
    case_id = args.case
    if args.command == "doctor":
        return _doctor(service.store, case_id)
    if args.command == "boundary-check":
        return evaluate_boundary_json(args.policy, args.request)
    if args.command == "start":
        framing_values = (args.raw_human_input_verbatim, args.framing_author, args.recorded_by)
        if any(value is not None for value in framing_values):
            missing = sorted(
                name
                for name, value in {
                    "raw_human_input_verbatim": args.raw_human_input_verbatim,
                    "framing_author": args.framing_author,
                    "recorded_by": args.recorded_by,
                }.items()
                if value is None
            )
            if missing:
                raise OperatorError(
                    "incomplete_framing_provenance",
                    "Provenance-aware framing requires the raw human input, normalization author, and recorder.",
                    {"missing": missing},
                )
        state = service.start(
            args.title,
            args.intent,
            args.outcome,
            args.success,
            args.value,
            args.constraint,
            args.exclusion,
            args.actor,
            args.case_id,
            args.visibility,
            args.raw_human_input_verbatim,
            args.framing_author,
            args.recorded_by,
        )
        return {"case": _summary(state), "workdir": f"cases/{state['case_id']}/work"}
    if args.command == "status":
        state = service.status(case_id)
        return _summary(state) if args.summary else state
    if args.command == "evidence":
        return {
            "entry": service.add_evidence(
                args.type,
                args.text,
                args.actor,
                args.source,
                args.confidence,
                case_id,
                args.causal_status,
            ),
            "stage": "evidence",
        }
    if args.command == "route":
        return {"entry": service.add_route(args.name, args.rationale, args.assumption, args.actor, case_id), "stage": "routed"}
    if args.command == "counterargument":
        return {"entry": service.add_counterargument(args.text, args.target, args.actor, case_id), "stage": "challenged"}
    if args.command == "test":
        if args.plan:
            if not args.claim or not args.method or not args.success_criterion:
                raise OperatorError("usage_error", "test --plan requires --claim, --method, and --success-criterion.")
            if args.result is not None or args.finding is not None:
                raise OperatorError("usage_error", "test --plan cannot include a result or finding.")
            entry = service.plan_test(args.claim, args.method, args.success_criterion, args.actor, case_id)
            return {"entry": entry, "stage": "test_planned"}
        if args.record:
            if args.result is None or args.finding is None:
                raise OperatorError("usage_error", "test --record requires --result and --finding.")
            if args.claim is not None or args.method is not None or args.success_criterion is not None:
                raise OperatorError("usage_error", "test --record cannot redefine the planned claim, method, or success criterion.")
            entry = service.record_test(args.record, args.result, args.finding, args.actor, case_id)
            return {"entry": entry, "stage": service.status(case_id)["stage"]}
    if args.command == "decision-preview":
        return service.preview_decision_v3(
            args.normalized_decision,
            args.packet_author,
            args.rationale,
            args.allow_action,
            args.approve_action_hash,
            args.select_route,
            args.counterargument,
            args.critique_verdict,
            args.critique_reason,
            args.self_observation,
            args.accept_responsibility,
            case_id,
        )
    if args.command == "decide":
        version_3_requested = any(
            value is not None
            for value in (
                args.human_utterance_verbatim,
                args.packet_author,
                args.approve_decision_packet_hash,
                args.approval_actor,
                args.recorded_by,
                args.decision_authority,
                args.human_verdict,
            )
        )
        if version_3_requested:
            if args.human_statement is not None:
                raise OperatorError(
                    "mixed_decision_contracts",
                    "Version 3 cannot mix --human-statement with --human-utterance-verbatim.",
                )
            required_v3 = {
                "human_utterance_verbatim": args.human_utterance_verbatim,
                "packet_author": args.packet_author,
                "presented_packet_hash": args.approve_decision_packet_hash,
                "approval_actor": args.approval_actor,
                "recorded_by": args.recorded_by,
                "decision_authority": args.decision_authority,
                "human_verdict": args.human_verdict,
            }
            missing_v3 = sorted(name for name, value in required_v3.items() if value is None)
            if missing_v3:
                raise OperatorError(
                    "incomplete_provenance_packet",
                    "Version 3 requires separate utterance, packet author, approval, recorder, and decision-authority fields.",
                    {"missing": missing_v3},
                )
            entry = service.decide_v3(
                args.human_utterance_verbatim,
                args.choice,
                args.packet_author,
                args.approve_decision_packet_hash,
                args.approval_actor,
                args.recorded_by,
                args.decision_authority,
                args.human_verdict,
                args.rationale,
                args.allow_action,
                args.approve_action_hash,
                args.confirm_human,
                case_id,
                selected_route_id=args.select_route,
                counterargument_id=args.counterargument,
                critique_verdict=args.critique_verdict,
                critique_reason=args.critique_reason,
                self_observation=args.self_observation,
                responsibility_acknowledged=args.accept_responsibility,
            )
        else:
            entry = service.decide(
                args.choice,
                args.rationale,
                args.allow_action,
                args.approve_action_hash,
                args.actor,
                args.confirm_human,
                case_id,
                human_statement=args.human_statement,
                selected_route_id=args.select_route,
                counterargument_id=args.counterargument,
                critique_verdict=args.critique_verdict,
                critique_reason=args.critique_reason,
                self_observation=args.self_observation,
                responsibility_acknowledged=args.accept_responsibility,
            )
        return {"entry": entry, "stage": "decided"}
    if args.command == "act":
        if args.undo:
            return {"undo": service.undo_action(args.undo, args.actor, args.confirm_human, case_id)}
        if not args.path:
            raise OperatorError("usage_error", "--path is required with --type.")
        if args.content is None and args.content_file is None:
            raise OperatorError("usage_error", "--content or --content-file is required with --type.")
        if args.content is not None:
            content, content_source = args.content, "literal-argument"
        else:
            content, content_source = service.read_action_content_file(args.content_file, case_id)
        if args.dry_run:
            preview = service.action_preview(args.type, args.path, content, case_id)
            preview["content_source"] = content_source
            return {"preview": preview}
        return {"action": service.act(args.type, args.path, content, args.actor, args.confirm_human, case_id), "stage": "acted"}
    if args.command == "preview":
        if args.content is not None:
            content, content_source = args.content, "literal-argument"
        else:
            content, content_source = service.read_action_content_file(args.content_file, case_id)
        preview = service.action_preview(args.type, args.path, content, case_id)
        preview["content_source"] = content_source
        return {"preview": preview}
    if args.command == "observe":
        return {"entry": service.observe(args.text, args.outcome, args.actor, case_id), "stage": "observed"}
    if args.command == "rule-preview":
        return service.preview_rule_revision_v2(args.old, args.new, args.reason, args.rule_author, case_id)
    if args.command == "revise-rule":
        version_2_requested = any(
            value is not None
            for value in (
                args.rule_author,
                args.human_utterance_verbatim,
                args.approve_rule_packet_hash,
                args.approval_actor,
                args.recorded_by,
                args.decision_authority,
                args.human_verdict,
            )
        )
        if version_2_requested:
            required_v2 = {
                "rule_author": args.rule_author,
                "human_utterance_verbatim": args.human_utterance_verbatim,
                "rule_revision_packet_hash": args.approve_rule_packet_hash,
                "approval_actor": args.approval_actor,
                "recorded_by": args.recorded_by,
                "decision_authority": args.decision_authority,
                "human_verdict": args.human_verdict,
            }
            missing_v2 = sorted(name for name, value in required_v2.items() if value is None)
            if missing_v2:
                raise OperatorError(
                    "incomplete_rule_revision_provenance",
                    "A provenance-aware rule revision requires separate author, utterance, packet hash, approval, recorder, and authority fields.",
                    {"missing": missing_v2},
                )
            entry = service.revise_rule_v2(
                args.old,
                args.new,
                args.reason,
                args.rule_author,
                args.human_utterance_verbatim,
                args.approve_rule_packet_hash,
                args.approval_actor,
                args.recorded_by,
                args.decision_authority,
                args.human_verdict,
                args.confirm_human,
                case_id,
            )
        else:
            entry = service.revise_rule(args.old, args.new, args.reason, args.actor, args.confirm_human, case_id)
        return {"entry": entry, "stage": "revised"}
    if args.command == "export":
        formats = ["markdown", "html"] if args.format == "both" else [args.format]
        if args.preview:
            if args.confirm_human or args.approve_export_hash or args.human_utterance_verbatim or args.human_verdict:
                raise OperatorError(
                    "usage_error",
                    "export --preview is read-only; approve its hash in a separate export command.",
                )
            if args.redact and args.confirm_sensitive:
                raise OperatorError(
                    "usage_error",
                    "--confirm-sensitive is only needed to show an unredacted export preview.",
                )
            preview = service.export_preview(
                formats,
                args.output_dir,
                args.redact,
                case_id,
                confirm_sensitive=args.confirm_sensitive,
            )
            preview.pop("_resolved_destination", None)
            preview.pop("_rendered_files", None)
            return {"preview": preview}
        return service.export(
            formats,
            args.output_dir,
            args.redact,
            args.actor,
            args.confirm_human,
            args.confirm_sensitive,
            args.approve_export_hash,
            case_id,
            human_utterance_verbatim=args.human_utterance_verbatim,
            human_verdict=args.human_verdict,
        )
    if args.command == "demo":
        if args.prepare or args.run:
            if any(
                [
                    args.confirm_human,
                    args.approve_action_hash,
                    args.approve_decision_packet_hash,
                    args.human_utterance_verbatim,
                    args.packet_author,
                    args.approval_actor,
                    args.decision_authority,
                    args.human_verdict,
                ]
            ):
                raise OperatorError(
                    "usage_error",
                    "demo --prepare/--run is read-only; provide decision inputs only to a separate demo --complete command.",
                )
            return _prepare_demo(
                service,
                args.case_id,
                args.raw_human_input_verbatim,
                args.framing_author,
                args.recorded_by,
            )
        if args.complete:
            return _complete_demo(
                service,
                args.case_id,
                args.approve_action_hash,
                args.approve_decision_packet_hash,
                args.human_utterance_verbatim,
                args.packet_author,
                args.approval_actor,
                args.recorded_by,
                args.decision_authority,
                args.human_verdict,
                args.confirm_human,
            )
        if not (args.prepare or args.run or args.complete):
            return {
                "mode": "preview",
                "writes": False,
                "steps": [
                    "demo --prepare",
                    "inspect action_spec and action_hash",
                    "demo --complete with exact hash and human confirmation",
                    "revise-rule with a separate human confirmation",
                ],
                "message": "Demo separates preparation, exact action approval, and human rule revision.",
            }
    raise OperatorError("unknown_command", f"Unknown command: {args.command}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in raw
    command = next((item for item in raw if not item.startswith("-") and item not in {"human", "ai", "external"}), None)
    try:
        args = build_parser().parse_args(_normalize_global_options(raw))
        json_mode = bool(args.json)
        command = args.command
        service = OperatorService(CaseStore(Path(args.root)))
        data = dispatch(args, service)
        _emit(_envelope(True, command, data=data), json_mode)
        return 0
    except OperatorError as exc:
        _emit(
            _envelope(False, command, error={"code": exc.code, "message": exc.message, "details": exc.details}),
            json_mode,
        )
        return 2
    except (OSError, UnicodeError) as exc:
        _emit(
            _envelope(False, command, error={"code": "io_error", "message": str(exc), "details": {}}),
            json_mode,
        )
        return 3


def entrypoint() -> None:
    raise SystemExit(main())
