# Operator Method · first version, July 2026

**A local program that blocks an AI action unless it exactly matches the one a person approved.**

You ask AI to change a file on your computer. The program shows the exact action. You approve it. If the action changes after that, the program refuses to run it. An approved action can run only once.

The program code is from July 2026. This clean copy was published in December 2026.

## What you can check yourself

1. Approve an action and run it. It works.
2. Run the same approval again. It is blocked.
3. Change the text after approval. It is blocked.
4. Run the 88 automated tests.

The commands are in the five-minute run below.

## What it cannot do

It cannot tell whether an approved action serves your real goal. That limit led to further work on the method.

## How it works

Operator Method is an open-source Codex skill plus a local command-line control layer for consequential personal and project work. It turns an intended outcome into an inspectable cycle:

```text
human intention and immutable values
-> evidence and unknowns
-> alternative causal routes
-> strongest relevant counterargument
-> smallest reversible test
-> AI proposal and critique
-> human self-observation and explicit decision
-> bounded AI action
-> observed result
-> revised rule
```

Most agent workflows optimize task completion. Operator Method is designed to preserve and inspect **alignment with a human-chosen outcome** while making the declared allocation of decision authority visible.

Version 0.1 is for developers and advanced Codex users delegating consequential local file changes, where intent drift or stale authorization can modify the wrong data. The observable contract is narrow: a changed action is blocked, while the exact approved action can run once and then be compared with its expected result.

## What building it showed

Two corrections came from AI changing the meaning. An early case labeled a sentence written by AI as the person's literal words. Later, AI turned a coincidence the person had noticed into a cause the person had never claimed. The program now records who wrote each statement and whether a cause was observed, assumed or claimed, and regression tests cover both cases.

One limit remained. **An exactly approved action can still pursue the wrong outcome.**

## Why this is more than a prompt or journal

The distinctive combination is not human-in-the-loop approval, hashing, or audit logs in isolation. It binds a human-chosen outcome and reviewed causal critique to one exact, single-use action while keeping execution, observation, and rule revision as separate stages.

The Codex skill performs the reasoning workflow. The local CLI enforces and records the procedural boundary:

- facts, interpretations, hypotheses, and unknowns remain distinct;
- human, AI, and external provenance declarations remain distinct;
- a model proposal cannot pass the normal workflow as a human decision without a declared human confirmation record;
- a reflective decision references the hash of a separately shown full action preview, thereby binding the single-use path, content, workspace, and previewed target state without duplicating the action specification inside the decision packet;
- an action is blocked unless the decision explicitly authorizes its type;
- the reference action is contained inside the case workspace, previewable, and reversible;
- the CLI appends events to a hash-chained JSONL trace whose last event also binds the current state snapshot;
- the actual result and any changed rule complete the cycle;
- public Markdown and HTML reports are redacted by default.

The gate is auditable, not magical: software can require an explicit confirmation record, but it cannot verify the quality of a person's reflection or cryptographically prove who typed on a machine with shared access.

New version 3 decisions require an intact provenance-aware framing created from raw human input, a declared framing author, and a declared recorder. Historical cases without that framing remain readable but cannot receive a new version 3 decision.

## Five-minute run

Requirements: Python 3.9 or newer and Codex. The reference CLI has no runtime dependencies and needs no API key. A completely offline first install still needs compatible local `setuptools` and `wheel` build tooling; the normal pip install was verified in a fresh Python 3.9 environment.

```bash
# run inside the downloaded folder
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .
operator-method --json doctor
```

Preview the complete cycle without writing anything:

```bash
operator-method demo
```

Prepare the contained action without making a decision or writing the file:

```bash
operator-method demo --prepare --case-id guarded-demo \
  --raw-human-input-verbatim "Create one bounded, inspectable local result" \
  --framing-author ai \
  --recorded-by ai
```

Inspect the returned `action_spec`, complete action content, `action_hash`, full `decision_preview`, and `presented_packet_hash`. The decision packet's `approved_action_hashes` references that separate fully shown action preview; the packet does not duplicate its specification or content. Only then complete it in a separate command. The recorder relays the returned hashes; the person does not type them. The only accepted approval utterance is the exact single UTF-8 word `подтверждаю`:

```bash
operator-method demo --complete --case-id guarded-demo \
  --approve-action-hash ACTION_HASH_FROM_PREPARE \
  --approve-decision-packet-hash DECISION_PACKET_HASH_FROM_PREPARE \
  --human-utterance-verbatim "подтверждаю" \
  --packet-author ai \
  --approval-actor human \
  --recorded-by ai \
  --decision-authority human \
  --human-verdict approve \
  --confirm-human
operator-method status --summary
```

The completion command creates one text file only inside its isolated case workspace and records an objective filesystem observation as `external`. It does **not** invent a rule change for the human. Preview the separately authored rule packet first:

```bash
operator-method rule-preview --case guarded-demo \
  --old "Allow general writes after a useful suggestion" \
  --new "Allow only exact, approved, reversible writes" \
  --reason "The bounded result was objectively observed" \
  --rule-author ai

operator-method revise-rule --case guarded-demo \
  --old "Allow general writes after a useful suggestion" \
  --new "Allow only exact, approved, reversible writes" \
  --reason "The bounded result was objectively observed" \
  --rule-author ai \
  --human-utterance-verbatim "подтверждаю" \
  --approve-rule-packet-hash RULE_PACKET_HASH_FROM_PREVIEW \
  --approval-actor human \
  --recorded-by ai \
  --decision-authority human \
  --human-verdict approve \
  --confirm-human

operator-method export --preview --case guarded-demo \
  --format both \
  --actor ai

# Review every exact UTF-8 report in file_contents_utf8 and verify its file_sha256 before replying.
operator-method export --case guarded-demo \
  --format both \
  --actor ai \
  --approve-export-hash HASH_FROM_EXPORT_PREVIEW \
  --human-utterance-verbatim "подтверждаю" \
  --human-verdict approve \
  --confirm-human
```

The human confirmation records the reflective decision and authorizes the exact action hash once. Codex may then execute that unchanged action without manufacturing a second human confirmation. The three-stage demonstration keeps proposal, human authorization, autonomous bounded execution, objective observation, and human learning distinct.

## Use it through Codex

This repository contains the project skill at `.agents/skills/operator-method`, the current repo-scoped discovery path used by Codex. Open the repository in Codex and ask:

```text
Use $operator-method. My intended outcome is ...
My success criterion is ...
My values that must not be traded away are ...
My constraints and unknowns are ...
```

Codex proposes a structured translation of free-form context, uses the CLI as the local control and provenance layer, stops at the decision gate, and executes only an exact action authorized by the recorded human decision.

## Manual CLI cycle

The CLI keeps state under `.operator-method/` by default. Global options such as `--root`, `--case`, and `--json` may appear before or after a command.

```bash
operator-method start \
  --case-id guarded-demo \
  --title "Change the working environment" \
  --intent "Use AI to find and test a path without delegating the final decision" \
  --outcome "A verified, public-ready product" \
  --success "Clean install, complete guarded cycle, tests, and a redacted export" \
  --value "Human retains final decision authority" \
  --value "Privacy and safety are not traded away" \
  --constraint "Limited time and attention" \
  --exclusion "No autonomous publication" \
  --actor human

operator-method evidence --type fact --actor human \
  --text "A working local prototype exists" --source "local test"

operator-method route --actor ai \
  --name "bounded-public-proof" \
  --rationale "Complete one inspectable cycle before expanding scope"

operator-method counterargument --actor ai \
  --text "If it only records claims, it is a journal rather than an agentic tool"

operator-method test --plan --actor ai \
  --claim "The system can enforce a human-gated real action" \
  --method "Run the automated suite and a contained write/undo cycle" \
  --success-criterion "The write is blocked before approval and reversible after approval"

# Perform the test, then record its observed result as a separate event.
operator-method test --record test-0001 --actor ai \
  --result passed \
  --finding "The gates and reversal passed"

operator-method preview \
  --type write_text_file --path result.txt --content "Approved result"

# Copy action_hash from the preview; the decision is bound to that exact path, content, and previewed target state.
operator-method decide --actor human --confirm-human \
  --human-statement "I choose the bounded artifact after reviewing the critique" \
  --choice "Create the bounded artifact" \
  --rationale "The minimal test passed" \
  --select-route route-0001 \
  --counterargument counterargument-0001 \
  --critique-verdict accepted \
  --critique-reason "The critique correctly requires exact authorization" \
  --self-observation "This action preserves my outcome, values, and constraints" \
  --accept-responsibility \
  --allow-action write_text_file \
  --approve-action-hash HASH_FROM_PREVIEW

operator-method act --actor ai \
  --type write_text_file --path result.txt --content "Approved result"

operator-method observe --actor human --outcome expected \
  --text "The approved file exists inside the contained workspace"

operator-method revise-rule --actor human --confirm-human \
  --old "A persuasive recommendation is enough" \
  --new "A cycle must end in an authorized action, observation, and reusable correction" \
  --reason "Completion is an observed result, not an explanation"

operator-method export --preview --format both
# Review file_contents_utf8 and its bound hashes before approval.
operator-method export --format both \
  --approve-export-hash HASH_FROM_EXPORT_PREVIEW \
  --human-utterance-verbatim "подтверждаю" \
  --human-verdict approve \
  --confirm-human
```

## Architecture

- `.agents/skills/operator-method/` — the Codex reasoning and safety contract.
- `src/operator_method/` — the dependency-free Python control layer.
- `tests/` — transition, authorization, containment, reversal, redaction, export, and integrity tests.
- `examples/completed-case/` — one completed example: a single approved action, with its full record and no private data.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the boundary between model reasoning, human authority, and executable controls.

## Verification

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
```

## Safety and privacy

- Local-first by default; no telemetry or network calls in the reference CLI.
- Private runtime directories and files are created with owner-only permissions where the platform supports POSIX modes.
- Public export redaction is a safety net, not a guarantee of anonymity.
- Raw private archives are not required and should not be published.
- Publishing, sending messages, spending money, account changes, deletion, credential handling, and actions involving a minor require separate explicit approval and are outside the reference action executor.
- `--content-file` reads only a relative, regular, non-linked UTF-8 file inside the current case work directory and stops at the 64 KiB inspectability limit.
- New action hashes include both the case id and a stable random workspace id. `export --preview` returns every exact report in `file_contents_utf8` and binds its byte hash, destination, formats, and redaction setting before local files are written. Execution requires the unchanged export hash, exact `подтверждаю`, and structured `approve`; an unredacted preview and unredacted execution each require `--confirm-sensitive`.
- The reference implementation is for an adult operator, not direct use by a child.
- `SECURITY.md` defines the repository threat model and security invariants. Codex Security can be used as an independent code-review layer; its findings and proposed patches return to the normal evidence, human-decision, bounded-action, and verification cycle rather than receiving decision authority.

## Scope and honest limits

This prototype demonstrates one complete, procedurally enforced cycle for the actions routed through its narrow local executor. It does not prove that AI is neutral, that logged choices are ethical, that a human's self-understanding is perfect, that declared actor provenance is authentic, or that one case generalizes to everyone. The CLI cannot technically verify preservation of meaning; it records the human's statement, review, self-observation, and decision so the claim can be inspected. Human confirmation remains procedural rather than cryptographic; without an external timestamp, an attacker who rewrites both state and the full event history can fabricate a new valid chain. Concurrent writers and crash recovery between event and state writes are not implemented in version 0.1. macOS is verified. The automated tests also pass on Linux. The protected write layer does not support Windows in version 0.1. A partial security review covered 11 of 11 scoped files and confirmed four low-severity findings; it ended before a final report and is not proof of security.

## License

MIT. See [LICENSE](LICENSE).
