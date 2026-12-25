# Security model for Operator Method

This file defines repository-specific guidance for human reviewers, Codex Security, and other security tools. It is a threat model and reporting policy, not a claim that the software is free of vulnerabilities.

## Product boundary

Operator Method is a local Python reference implementation for one narrow workflow: record declared decision provenance, preview an exact text-file action, require a human decision that binds the action hash, execute that approved action once inside a case workspace, observe the result, and record a revised rule.

The reference implementation must not publish, send messages, spend money, handle credentials, contact external services, delete arbitrary user data, or interact directly with a child. The `boundary-check` command classifies synthetic requests only; it does not execute them or grant authority.

## Assets to protect

- files outside the selected case workspace;
- pre-existing user-file content and POSIX mode bits for supported writes;
- the exact action specification approved by the human;
- event order and the link between events and the resulting state;
- private case content and literal human statements;
- the difference between AI proposals, human decisions, tool actions, and observations.

## Trust boundaries and attacker-controlled input

Treat all CLI arguments, relative paths, file content, importable JSON policy/request data, case identifiers, export destinations, and existing filesystem state as untrusted. Tested symbolic-link substitutions must fail instead of crossing the selected workspace boundary. A hard-linked action target already present at validation is rejected; a link substituted later is replaced only at the local directory entry, without mutating its peer. Internal state and log entries use the same replacement rule. Version 0.1 does not provide mutual exclusion against an arbitrary same-account process continuously replacing ordinary files during a command. Concurrent mutation may produce refusal or a later integrity failure, but a mutation after the final precondition check can still be replaced; complete concurrent-writer protection remains outside the current guarantee. The implementation may rely on operating-system permissions, but it must not silently broaden them or treat a declared actor label as authenticated identity.

Protected file operations require descriptor-relative POSIX primitives including `O_DIRECTORY`, `O_NOFOLLOW`, and `dir_fd`. macOS is verified; compatible Linux systems are expected but not yet tested. Windows is not supported by the protected write layer in version 0.1.

The local source tree and Python interpreter are trusted for this prototype. An attacker who can replace the program or rewrite both state and the complete event history is outside the version 0.1 integrity guarantee and must be stated as such.

For an existing action target, the executor preserves `stat.S_IMODE` POSIX mode bits. Version 0.1 does not promise preservation of ownership, access-control lists, extended attributes, file flags, or other filesystem metadata.

## Security invariants

Report a violation when any supported path can:

- read, write, overwrite, delete, link to, or change permissions on a path outside its explicitly bounded workspace;
- read `--content-file` from outside the selected case work directory, through a symlink or hard link, from a non-regular entry, or beyond the 64 KiB limit;
- execute an action whose case id, stable workspace id, type, path, content, prior existence, prior content hash, or prior POSIX mode differs from the approved specification;
- reuse a version-2 action authorization;
- bypass the human decision transition or convert an AI proposal into a recorded human decision;
- silently attribute a provenance-sensitive input to `human` when no actor was supplied;
- interpret a free-form utterance, including a phrase containing approval words, as the structured human verdict;
- convert an observed coincidence into a causal hypothesis or causal claim, or record a causal claim without an explicit source;
- create an export without a separate preview hash binding its exact destination, formats, and redaction setting, follow a symlink parent, or overwrite an existing report;
- export bytes or state that differ from the exact state and rendered files bound by the preview hash;
- expose absolute home paths, credentials, direct identifiers, raw private conversations, child data, or a literal human statement through a default redacted or public output;
- default a child-facing boundary request to allow, publish, or external free-form chat;
- report a valid event chain when sequence, event links, or state binding do not match.

## High-priority vulnerability classes

Prioritize path traversal, symlink or hard-link boundary bypass, arbitrary file read/write/overwrite, unsafe permission changes, authorization/hash reuse or substitution, time-of-check/time-of-use changes, unsafe undo, unredacted export, command injection, unsafe deserialization, and race or crash behavior that can create a misleading authorization state.

## Review and remediation workflow

1. Scan the exact repository snapshot or a declared scoped path without private archives, credentials, raw conversations, or child data.
2. Preserve threat-model, coverage, validation, and attack-path evidence.
3. Treat every finding and patch as external evidence or AI critique, not as an automatic decision.
4. Require the human to accept, partly accept, reject, or defer the remediation.
5. Apply only the exact approved change, then rerun targeted tests, the full suite, and the relevant security scan.
6. Record remaining unknowns and deferred coverage explicitly.

Codex Security complements deterministic scanners and human review. A completed scan does not prove security, privacy, ethical alignment, suitability for children, or preservation of human meaning.

## Reporting

Do not place real secrets, private case data, or child data in an issue or proof of concept. Use a minimal synthetic reproducer. For public disclosure, report the affected version or commit, exact root cause, reachable attack path, impact, reproduction steps, and evidence that the proposed fix blocks the original path without breaking the intended boundary.
