"""Public Markdown and HTML case exports."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .utils import create_new_bytes, ensure_private_directory, escape_markdown_text, redact_value, utc_now


Section = Tuple[str, List[str]]


def _text(value: Any) -> str:
    if value is None or value == "":
        return "Not recorded"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(_text(item) for item in value) or "Not recorded"
    return str(value)


def _actor(item: Dict[str, Any]) -> str:
    actor = item.get("actor", {})
    if isinstance(actor, dict):
        return _text(actor.get("kind"))
    return _text(actor)


def build_sections(
    state: Dict[str, Any],
    redact: bool = True,
    exported_at: Optional[str] = None,
) -> Tuple[Dict[str, str], List[Section]]:
    source = redact_value(state) if redact else state
    header = {
        "title": _text(source.get("title")),
        "case_id": _text(source.get("case_id")),
        "stage": _text(source.get("stage")),
        "exported_at": exported_at or utc_now(),
        "redacted": "yes" if redact else "no",
    }
    sections: List[Section] = [
        ("Intention", [_text(source.get("intention"))]),
        ("Desired outcome", [_text(source.get("desired_outcome"))]),
        ("Success criterion", [_text(source.get("success_criterion"))]),
        ("Immutable values", [_text(source.get("immutable_values"))]),
        ("Constraints", [_text(source.get("constraints"))]),
        ("Exclusions", [_text(source.get("exclusions"))]),
    ]

    if source.get("framing_contract_version") == 2:
        framing_packet = source.get("framing_packet") or {}
        normalized_framing = framing_packet.get("normalized_framing") or {}
        raw_framing = "withheld from redacted export" if redact else _text(source.get("raw_human_input_verbatim"))
        sections.append(
            (
                "Framing provenance",
                [
                    f"raw human input: {raw_framing} "
                    f"| raw input sha256: {_text(source.get('raw_human_input_sha256'))} "
                    f"| normalized framing authored by: {_text(normalized_framing.get('authored_by'))} "
                    f"| framing packet hash: {_text(source.get('framing_packet_hash'))} "
                    f"| recorded by: {_text(source.get('framing_recorded_by'))}"
                ],
            )
        )

    evidence = [
        f"[{_text(item.get('type'))}] {_text(item.get('text'))} "
        f"| causal status: {_text(item.get('causal_status') or 'not_applicable')} "
        f"| source: {_text(item.get('source'))} | actor: {_actor(item)}"
        for item in source.get("evidence", [])
    ]
    routes = [
        f"{_text(item.get('name'))}: {_text(item.get('rationale'))} | status: {_text(item.get('status'))} | assumptions: {_text(item.get('assumptions'))} | actor: {_actor(item)}"
        for item in source.get("routes", [])
    ]
    counterarguments = [
        f"{_text(item.get('text'))} | target: {_text(item.get('target'))} | status: {_text(item.get('status'))} | actor: {_actor(item)}"
        for item in source.get("counterarguments", [])
    ]
    tests = [
        f"Claim: {_text(item.get('claim'))} | method: {_text(item.get('method'))} | criterion: {_text(item.get('success_criterion'))} | status: {_text(item.get('status'))} | result: {_text(item.get('result'))} | finding: {_text(item.get('finding'))} | planned by: {_actor(item)} | recorded by: {_text((item.get('recorded_by') or {}).get('kind'))}"
        for item in source.get("tests", [])
    ]
    decision = source.get("decision")
    decisions: List[str] = []
    if decision:
        if decision.get("decision_contract_version") == 3:
            packet = decision.get("presented_packet") or {}
            normalized = decision.get("normalized_decision") or packet.get("normalized_decision") or {}
            critique = packet.get("critique_review") or {}
            utterance = "withheld from redacted export" if redact else _text(decision.get("human_utterance_verbatim"))
            approval = decision.get("approved_via") or {}
            decisions.append(
                f"normalized decision: {_text(normalized.get('text'))} "
                f"| normalized decision authored by: {_text(normalized.get('authored_by'))} "
                f"| verbatim human utterance: {utterance} "
                f"| utterance sha256: {_text(decision.get('human_utterance_sha256'))} "
                f"| presented packet hash: {_text(decision.get('presented_packet_hash'))} "
                f"| selected route: {_text(packet.get('selected_route_id'))} "
                f"| critique: {_text(critique.get('counterargument_id'))} / {_text(critique.get('verdict'))} / {_text(critique.get('reason'))} "
                f"| self-observation: {_text(packet.get('self_observation'))} "
                f"| self-observation authored by: {_text(packet.get('self_observation_authored_by'))} "
                f"| responsibility acknowledged: {_text(packet.get('responsibility_acknowledged'))} "
                f"| rationale: {_text(packet.get('rationale'))} "
                f"| rationale authored by: {_text(packet.get('rationale_authored_by'))} "
                f"| allowed actions: {_text(packet.get('allowed_actions'))} "
                f"| approved action hashes: {_text(packet.get('approved_action_hashes'))} "
                f"| approved by: {_text(approval.get('actor'))} "
                f"| structured verdict: {_text(approval.get('verdict'))} "
                f"| recorded by: {_text(decision.get('recorded_by'))} "
                f"| decision authority: {_text(decision.get('decision_authority'))}"
            )
        else:
            critique = decision.get("critique_review") or {}
            if "human_statement" not in decision:
                literal_statement = "Not recorded (legacy decision)"
            elif redact:
                literal_statement = "withheld from redacted export"
            else:
                literal_statement = _text(decision.get("human_statement"))
            decisions.append(
                f"normalized choice: {_text(decision.get('normalized_choice') or decision.get('choice'))} "
                f"| literal statement: {literal_statement} "
                f"| statement sha256: {_text(decision.get('human_statement_sha256'))} "
                f"| selected route: {_text(decision.get('selected_route_id'))} "
                f"| critique: {_text(critique.get('counterargument_id'))} / {_text(critique.get('verdict'))} / {_text(critique.get('reason'))} "
                f"| self-observation: {_text(decision.get('self_observation'))} "
                f"| responsibility acknowledged: {_text(decision.get('responsibility_acknowledged'))} "
                f"| rationale: {_text(decision.get('rationale'))} "
                f"| allowed actions: {_text(decision.get('allowed_actions'))} "
                f"| approved action hashes: {_text(decision.get('approved_action_hashes'))} "
                f"| confirmed by: {_text(decision.get('confirmed_by'))}"
            )
    actions = [
        f"{_text(item.get('type'))} {_text(item.get('path'))} | status: {_text(item.get('status'))} | reversible: {_text(item.get('reversible'))} | authorized by decision: {_text(item.get('authorized_by_decision_id') or item.get('decision_id'))} | executed by: {_text((item.get('executed_by') or item.get('actor') or {}).get('kind'))}"
        for item in source.get("actions", [])
    ]
    observations = [
        f"[{_text(item.get('outcome'))}] {_text(item.get('text'))} | actor: {_actor(item)}"
        for item in source.get("observations", [])
    ]
    rules = []
    for item in source.get("rule_revisions", []):
        if item.get("rule_revision_contract_version") == 2:
            utterance = "withheld from redacted export" if redact else _text(item.get("human_utterance_verbatim"))
            approval = item.get("approved_via") or {}
            rules.append(
                f"{_text(item.get('old'))} -> {_text(item.get('new'))} "
                f"| reason: {_text(item.get('reason'))} "
                f"| authored by: {_text(item.get('authored_by'))} "
                f"| verbatim human utterance: {utterance} "
                f"| utterance sha256: {_text(item.get('human_utterance_sha256'))} "
                f"| rule packet hash: {_text(item.get('rule_revision_packet_hash'))} "
                f"| approved by: {_text(approval.get('actor'))} "
                f"| structured verdict: {_text(approval.get('verdict'))} "
                f"| recorded by: {_text(item.get('recorded_by'))} "
                f"| decision authority: {_text(item.get('decision_authority'))}"
            )
        else:
            rules.append(
                f"{_text(item.get('old'))} -> {_text(item.get('new'))} "
                f"| reason: {_text(item.get('reason'))} "
                f"| confirmed by: {_text(item.get('confirmed_by'))}"
            )
    sections.extend([
        ("Evidence", evidence or ["Not recorded"]),
        ("Routes", routes or ["Not recorded"]),
        ("Counterarguments", counterarguments or ["Not recorded"]),
        ("Tests", tests or ["Not recorded"]),
        ("Human-confirmed decision", decisions or ["Not recorded"]),
        ("Actions", actions or ["Not recorded"]),
        ("Observations", observations or ["Not recorded"]),
        ("Rule revisions", rules or ["Not recorded"]),
    ])
    return header, sections


def render_markdown(header: Dict[str, str], sections: Iterable[Section]) -> str:
    lines = [
        f"# {escape_markdown_text(header['title'])}",
        "",
        f"- Case: `{header['case_id']}`",
        f"- Stage: `{header['stage']}`",
        f"- Exported: `{header['exported_at']}`",
        f"- Automated redaction: `{header['redacted']}`",
        "",
        "> Redaction is a safety net, not a guarantee of anonymity. Review before publication.",
        "> Actor provenance is declared by the caller; it is not cryptographic proof of human identity.",
    ]
    for title, items in sections:
        lines.extend(["", f"## {title}", ""])
        lines.extend(f"- {escape_markdown_text(item)}" for item in items)
    lines.append("")
    return "\n".join(lines)


def render_html(header: Dict[str, str], sections: Iterable[Section]) -> str:
    metadata = (
        f"<li>Case: <code>{html.escape(header['case_id'])}</code></li>"
        f"<li>Stage: <code>{html.escape(header['stage'])}</code></li>"
        f"<li>Exported: <code>{html.escape(header['exported_at'])}</code></li>"
        f"<li>Automated redaction: <code>{html.escape(header['redacted'])}</code></li>"
    )
    body = [
        "<!doctype html>",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>{html.escape(header['title'])}</title>",
        "<style>body{font:16px/1.5 system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 20px}code{background:#eee;padding:2px 4px}aside{border-left:4px solid #c70;padding:8px 12px;background:#fff8e8}</style>",
        "</head><body>",
        f"<h1>{html.escape(header['title'])}</h1><ul>{metadata}</ul>",
        "<aside>Redaction is a safety net, not a guarantee of anonymity. Review before publication. Actor provenance is declared by the caller; it is not cryptographic proof of human identity.</aside>",
    ]
    for title, items in sections:
        body.append(f"<h2>{html.escape(title)}</h2><ul>")
        body.extend(f"<li>{html.escape(item)}</li>" for item in items)
        body.append("</ul>")
    body.append("</body></html>\n")
    return "\n".join(body)


def build_export_files(
    state: Dict[str, Any],
    formats: List[str],
    redact: bool,
    exported_at: str,
) -> Dict[str, bytes]:
    header, sections = build_sections(state, redact=redact, exported_at=exported_at)
    rendered: Dict[str, bytes] = {}
    if "markdown" in formats:
        rendered[f"{state['case_id']}.md"] = render_markdown(header, sections).encode("utf-8")
    if "html" in formats:
        rendered[f"{state['case_id']}.html"] = render_html(header, sections).encode("utf-8")
    return rendered


def export_case(
    state: Dict[str, Any],
    output_dir: Path,
    formats: List[str],
    redact: bool,
    *,
    exported_at: Optional[str] = None,
    prepared_files: Optional[Dict[str, bytes]] = None,
) -> Dict[str, Any]:
    ensure_private_directory(output_dir)
    rendered = prepared_files or build_export_files(
        state,
        formats,
        redact,
        exported_at or state.get("updated_at") or utc_now(),
    )
    written: List[str] = []
    for filename, content in rendered.items():
        destination = output_dir / filename
        create_new_bytes(destination, content)
        written.append(destination.name)
    return {"case_id": state["case_id"], "redacted": redact, "files": written}
