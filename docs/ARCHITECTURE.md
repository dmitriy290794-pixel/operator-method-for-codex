# Architecture and authority boundary

Operator Method separates cognition from control.

```text
Human
  locks outcome, success criterion, values, constraints, exclusions
  reviews AI criticism, checks meaning, confirms the final decision,
  and remains responsible for any reusable rule change
        |
        v
Codex skill
  decodes intent, labels evidence, builds routes, challenges assumptions,
  proposes a minimal test, and prepares bounded execution
        |
        v
Local CLI
  enforces state transitions and explicit authorization, records declared provenance,
  path containment, reversal metadata, and hash-chained events
        |
        v
Observed world
  action result is compared with expectation and changes the next rule

Codex Security (independent review of the selected code snapshot)
  -> threat model, validated findings, and remediation proposals
  -> re-enter above as evidence or critique; never as decision authority
```

The security-review layer should be invoked for the selected code scope after a runnable implementation exists, before public release, and after material security-sensitive changes. Its results re-enter the normal Operator Method cycle as evidence or critique. It does not inspect private archives or child data, approve risk, prove ethical alignment, or replace the human decision gate.

## Functional layers

### Codex skill: semantic alignment

The skill proposes structure for the parts that cannot be reduced to a form:

- interpreting incomplete or overloaded input for human correction;
- keeping examples separate from the intended class of result;
- searching for causal routes;
- generating a counterargument that could actually change the choice;
- reducing scope when time, energy, or attention are constrained.

### Local CLI: procedural enforcement

The CLI does not decide what a person should value. It enforces a narrow public contract:

- the initial outcome and values are stored without a silent mutation command;
- each evidence item has an epistemic class, causal status, and explicit declared actor provenance;
- the test criterion is stored before its observed result in a separate event;
- invalid state transitions fail;
- only `human + --confirm-human` can create the final decision;
- the version 3 decision requires intact provenance-aware framing, accepts only the exact single-word human utterance `подтверждаю`, keeps it separate from the AI-authored technical packet, and binds the complete decision context, selected route, critique verdict, self-observation, responsibility acknowledgement, structured human verdict, and exact approved action hashes;
- each approved action hash references a separate fully shown action preview; the decision packet does not duplicate the action specification or content;
- the decision must explicitly allow an action type;
- the human can inspect the full bounded text action, case id, stable workspace id, and expected prior target state—existence, content hash, and POSIX mode when present—before approving its exact hash;
- `--content-file` is confined to a regular, non-linked file inside that case work directory and is streamed only to the 64 KiB action limit;
- an AI executor may perform that unchanged exact action once without manufacturing a second human confirmation;
- the reference write stays inside the generated case work directory;
- overwritten bytes are backed up for undo;
- every event links to the previous event hash and binds the resulting state snapshot;
- exports distinguish intent, model proposals, decision, action, observation, and correction; a separate dry-run returns every exact rendered UTF-8 text and binds its bytes, current state, final event, destination, formats, and redaction to an export hash;
- export execution requires that unchanged hash, exact `подтверждаю`, structured `approve`, and the existing sensitive-data acknowledgement when redaction is disabled.

## Threat boundary

The reference implementation protects routed actions against accidental transition, path escape, implicit authorization, casual provenance loss, simple state-file authorization edits, hard-link writes outside the case, and destructive undo over later changes. It does not control actions taken outside the reference executor. It does not protect against an attacker who controls the same user account, manual alteration of source code, fabricated evidence, inaccurate self-report, or a person intentionally mislabeling an AI statement as their own. Actor provenance is declared, not authenticated. The state-bound hash chain detects one-sided state or event-log modification; it proves sequence consistency, not truth. An attacker who rewrites both can create a new internally valid history because version 0.1 has no remote timestamp or third-party attestation. Interprocess locking and recovery after a crash between event and state writes are also outside version 0.1.

## Why the first action is deliberately narrow

Arbitrary shell execution would make a more dramatic demo but weaken the safety claim. Version 0.1 implements one reversible `write_text_file` action inside the case workspace. Codex can still create and test software through its normal tools, but the public reference executor demonstrates a procedural authority gate with a bounded action rather than pretending to be a safe general-purpose autonomous agent.

Future action adapters should each define their own preview, authorization class, containment rule, reversal strategy, and observation contract.

## Deterministic boundary adapter

`boundary-check` is a stateless pre-action classifier, not a second authority system. It compares a proposed JSON request with an explicit local JSON policy and returns `allow`, `ask_parent`, or `block`. When several rules match, the fixed precedence is `block > ask_parent > allow`; an unmatched request cannot default to implicit allow. The output includes matched rules, reasons, and canonical hashes of both inputs.

The adapter performs no network call, state mutation, or requested action. A calling system must invoke it before any external transfer and must still apply the normal human decision gate where the action class requires approval. The synthetic parent-boundary example contains no child data and demonstrates a reusable boundary rather than a finished child-facing product.
