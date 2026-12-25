"""Durable JSON state and append-only, hash-chained JSONL events."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .utils import (
    append_line_bytes,
    atomic_write_json,
    canonical_json,
    create_private_directory,
    ensure_private_directory,
    read_json,
    read_regular_bytes,
    sha256_text,
    utc_now,
)


SCHEMA_VERSION = 1


class OperatorError(Exception):
    def __init__(self, code: str, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class CaseStore:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        self.cases_dir = self.root / "cases"
        self.current_path = self.root / "current.json"

    def case_dir(self, case_id: str) -> Path:
        self._validate_case_id(case_id)
        return self.cases_dir / case_id

    def state_path(self, case_id: str) -> Path:
        return self.case_dir(case_id) / "state.json"

    def events_path(self, case_id: str) -> Path:
        return self.case_dir(case_id) / "events.jsonl"

    def workdir(self, case_id: str) -> Path:
        return self.case_dir(case_id) / "work"

    def backups_dir(self, case_id: str) -> Path:
        return self.case_dir(case_id) / "backups"

    def _validate_case_id(self, case_id: str) -> None:
        if not case_id or case_id in {".", ".."} or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for char in case_id):
            raise OperatorError(
                "invalid_case_id",
                "Case id may contain only lowercase letters, digits, hyphens, and underscores.",
                {"case_id": case_id},
            )

    def resolve_case_id(self, case_id: Optional[str]) -> str:
        if case_id:
            self._validate_case_id(case_id)
            return case_id
        if not self.current_path.exists():
            raise OperatorError("no_current_case", "No current case. Run 'start' first or pass --case.")
        current = read_json(self.current_path)
        resolved = str(current.get("case_id", ""))
        self._validate_case_id(resolved)
        return resolved

    def load(self, case_id: Optional[str] = None) -> Dict[str, Any]:
        resolved = self.resolve_case_id(case_id)
        state = self._load_raw(resolved)
        integrity = self.verify_events(resolved)
        if not integrity["valid"]:
            raise OperatorError(
                "state_integrity_error",
                "State does not match its authoritative event history.",
                integrity,
            )
        return state

    def _load_raw(self, resolved: str) -> Dict[str, Any]:
        path = self.state_path(resolved)
        if not path.exists():
            raise OperatorError("case_not_found", f"Case '{resolved}' does not exist.", {"case_id": resolved})
        try:
            state = read_json(path)
        except (json.JSONDecodeError, OSError, UnicodeError) as exc:
            raise OperatorError("invalid_state", "Case state is unreadable or invalid JSON.", {"case_id": resolved}) from exc
        if state.get("schema_version") != SCHEMA_VERSION:
            raise OperatorError("unsupported_schema", "Unsupported state schema version.")
        return state

    @staticmethod
    def _state_hash(state: Dict[str, Any]) -> str:
        material = {key: value for key, value in state.items() if key != "last_event_hash"}
        return sha256_text(canonical_json(material))

    def create(self, state: Dict[str, Any], actor: str) -> Dict[str, Any]:
        case_id = state["case_id"]
        destination = self.case_dir(case_id)
        if destination.exists():
            raise OperatorError("case_exists", f"Case '{case_id}' already exists.", {"case_id": case_id})
        ensure_private_directory(self.root)
        ensure_private_directory(self.cases_dir)
        try:
            create_private_directory(destination)
        except FileExistsError as exc:
            raise OperatorError("case_exists", f"Case '{case_id}' already exists.", {"case_id": case_id}) from exc
        ensure_private_directory(self.workdir(case_id))
        ensure_private_directory(self.backups_dir(case_id))
        state["event_count"] = 0
        state["last_event_hash"] = None
        payload = {
            "workspace_id": state["workspace_id"],
            "title": state["title"],
            "intention": state["intention"],
            "desired_outcome": state["desired_outcome"],
            "success_criterion": state["success_criterion"],
            "immutable_values": state["immutable_values"],
            "constraints": state["constraints"],
            "exclusions": state["exclusions"],
        }
        if state.get("framing_contract_version") == 2:
            payload.update(
                {
                    "framing_contract_version": state["framing_contract_version"],
                    "raw_human_input_verbatim": state["raw_human_input_verbatim"],
                    "raw_human_input_sha256": state["raw_human_input_sha256"],
                    "framing_packet": state["framing_packet"],
                    "framing_packet_hash": state["framing_packet_hash"],
                    "framing_recorded_by": state["framing_recorded_by"],
                }
            )
        self.record(state, "case_started", actor, payload)
        atomic_write_json(self.current_path, {"case_id": case_id})
        return state

    def save(self, state: Dict[str, Any]) -> None:
        atomic_write_json(self.state_path(state["case_id"]), state)

    def record(self, state: Dict[str, Any], event_type: str, actor: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        path = self.events_path(state["case_id"])
        if path.exists():
            _, current_count, current_hash = self._read_verified_events(state["case_id"])
            if current_count != state.get("event_count") or current_hash != state.get("last_event_hash"):
                raise OperatorError(
                    "concurrent_state_change",
                    "Event history changed after the case was loaded; retry the command.",
                )
        elif state.get("event_count", 0) != 0 or state.get("last_event_hash") is not None:
            raise OperatorError("events_missing", "The event log is missing for a non-empty state.")
        sequence = int(state.get("event_count", 0)) + 1
        timestamp = utc_now()
        previous_event_hash = state.get("last_event_hash")
        state["event_count"] = sequence
        state["updated_at"] = timestamp
        state_hash_after = self._state_hash(state)
        base = {
            "schema_version": SCHEMA_VERSION,
            "event_id": f"event-{sequence:04d}",
            "sequence": sequence,
            "timestamp": timestamp,
            "case_id": state["case_id"],
            "type": event_type,
            "actor": {"kind": actor},
            "payload": payload,
            "previous_event_hash": previous_event_hash,
            "state_hash_after": state_hash_after,
        }
        event_hash = sha256_text(canonical_json(base))
        event = dict(base)
        event["event_hash"] = event_hash
        ensure_private_directory(path.parent)
        append_line_bytes(path, (canonical_json(event) + "\n").encode("utf-8"))
        state["last_event_hash"] = event_hash
        self.save(state)
        return event

    def _read_verified_events(self, case_id: str) -> Tuple[List[Dict[str, Any]], int, Optional[str]]:
        path = self.events_path(case_id)
        if not path.exists():
            raise OperatorError("events_missing", "The case event log is missing.", {"case_id": case_id})
        events: List[Dict[str, Any]] = []
        previous: Optional[str] = None
        try:
            text = read_regular_bytes(path).decode("utf-8")
        except UnicodeError as exc:
            raise OperatorError("invalid_event_log", "Event log is not valid UTF-8.") from exc
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise OperatorError("invalid_event_log", "Event log contains invalid JSON.", {"line": line_number}) from exc
            expected_sequence = len(events) + 1
            if event.get("sequence") != expected_sequence:
                raise OperatorError(
                    "invalid_event_log",
                    "Event sequence is not contiguous.",
                    {"line": line_number, "expected": expected_sequence, "actual": event.get("sequence")},
                )
            if event.get("previous_event_hash") != previous:
                raise OperatorError("invalid_event_log", "Event hash chain is broken.", {"line": line_number})
            recorded_hash = event.get("event_hash")
            base = dict(event)
            base.pop("event_hash", None)
            expected_hash = sha256_text(canonical_json(base))
            if recorded_hash != expected_hash:
                raise OperatorError("invalid_event_log", "Event content hash does not match.", {"line": line_number})
            events.append(event)
            previous = recorded_hash
        return events, len(events), previous

    def verify_events(self, case_id: str) -> Dict[str, Any]:
        """Verify event order and the append-only hash chain."""

        self._validate_case_id(case_id)
        events, count, previous = self._read_verified_events(case_id)
        state = self._load_raw(case_id)
        expected_state_hash = events[-1].get("state_hash_after") if events else None
        actual_state_hash = self._state_hash(state)
        valid = (
            count == state.get("event_count")
            and previous == state.get("last_event_hash")
            and expected_state_hash == actual_state_hash
        )
        return {
            "case_id": case_id,
            "valid": valid,
            "event_count": count,
            "last_event_hash": previous,
            "state_hash_valid": expected_state_hash == actual_state_hash,
        }
