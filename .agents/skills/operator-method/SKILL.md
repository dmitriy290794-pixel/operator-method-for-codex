---
name: operator-method
description: Preserve human agency while using Codex for consequential personal or project decisions. Use when a person provides an intended outcome, values, constraints, assets, uncertainty, or overloaded free-form context and wants Codex to build causal routes, challenge assumptions, define a minimal test, execute only after an explicit human decision, and preserve an auditable decision history.
---

# Operator Method

Turn a person's intended outcome into a bounded, evidence-labeled decision cycle. Codex may analyze, propose, critique, test, and execute within confirmed limits; it cannot guarantee the human meaning and must not record its own wording as the person's words or decision.

## Start

Verify the installed command:

```bash
operator-method --json doctor
```

If the command is missing, locate this repository and run:

```bash
python3 -m pip install -e .
```

For the conceptual contract, read `references/method.md`. Before handling minors, personal data, money, publication, deletion, or external writes, also read `references/safety-boundaries.md`.

## Workflow

### 1. Decode without replacing the intention

Propose an extraction from the person's input:

- intended outcome;
- success criterion;
- values that must not be traded away;
- current environment and assets;
- constraints and resource state;
- explicit exclusions;
- unknowns that could change the route.

Treat examples as clues to the intended class of result, not automatically as requirements. If one unresolved ambiguity would materially change the action, ask only the minimum question needed. Otherwise continue with the least expansive reversible assumption and label it.

Keep the person's raw free-form input byte-for-byte when provenance matters. Store Codex's structured framing separately with `framing_author=ai` and the actor operating the recorder with `recorded_by=ai`. The normalized framing is an AI proposal until the person checks its meaning; it is not a verbatim human statement.

Create the case with `operator-method start`. For a provenance-aware case, provide `--raw-human-input-verbatim`, `--framing-author ai`, and `--recorded-by ai` together. Do not rewrite the locked outcome later; propose a revision and require human confirmation instead.

New version 3 decisions require this intact version 2 framing provenance. Historical cases without it remain readable evidence but cannot receive a new version 3 decision; start a new provenance-aware case instead of silently upgrading their authorship record.

### 2. Build an epistemic map

Record each material claim with `operator-method evidence` as exactly one of:

- `fact`: directly supported by an artifact or observation;
- `interpretation`: a meaning inferred from facts;
- `hypothesis`: a testable possible explanation;
- `unknown`: information not currently available.

Always record provenance as `human`, `ai`, or `external`. Confident wording is not evidence. A model's agreement, refusal, or self-description is not primary evidence about hidden systems.

Keep an observable event, a contemporaneous human self-report, a later human interpretation, an AI proposal, and external evidence as separate records. A self-report proves that the person reported an experience, not the external cause or a universal effect. Never overwrite an earlier record to make later interpretation look contemporaneous. Current version 1 preserves separate events and sources but does not yet enforce distinct `occurred_at`, `recorded_at`, contradiction, or supersession fields; disclose that limitation when it matters.

When chronology, similarity, or simultaneous development could be mistaken for causation, record an explicit causal status. `observed_coincidence` means only that the person observed an overlap; it must never be paraphrased as “caused,” “led to,” “influenced,” or “because.” A possible mechanism belongs in a separate `causal_hypothesis` record authored by whoever proposed it. A factual `causal_claim` requires an explicit source. If causality cannot be established, preserve `unknown_causality`. The CLI checks structural consistency of these labels, not the semantic truth of arbitrary prose.

An AI-authored interpretation must not be written in first-person public narration as if it were the person's claim. Approval of a packet does not transfer authorship of its wording. If a summary changes the epistemic class, causal status, modality, or author of a material statement, public export stops until the person reviews the corrected current-language control version.

### 3. Construct causal routes

Create multiple proposed routes from the current state to the intended outcome with `operator-method route`. A route remains `proposed` until the human selects it in a reflective decision. For each route, identify:

- the causal mechanism;
- required assumptions;
- the first reversible step;
- evidence that would weaken or reject it;
- cost in time, energy, money, and attention.

Do not manufacture numeric probabilities without data. Use calibrated qualitative confidence and name what is missing.

### 4. Attack the leading route

Record the strongest relevant objection with `operator-method counterargument`. Criticism must be capable of changing the decision or preventing material harm. Do not generate criticism merely to prolong the process.

AI criticism remains a proposal. It becomes decision-relevant only after the human explicitly records whether it was accepted, partly accepted, rejected, or left unresolved, and why.

If discussion repeats without new evidence, stop the loop and classify the question:

1. solvable by an action here;
2. requires external evidence;
3. answerable only by a human or institution with access.

Do not reopen the critique after the strongest relevant counterargument and predefined decision boundary are recorded unless there is a new verifiable fact, a changed constraint, or a new material risk. Rephrasing the same objection is not new information.

### 5. Define the smallest valid test

Use `operator-method test --plan` to define a cheap, reversible test close to the decision. State in advance:

- what will be observed;
- what result supports the route;
- what result rejects or changes it;
- the maximum resource budget.

Perform the test only after its plan is stored. Then use `operator-method test --record TEST_ID` to record the observed result and finding. Do not combine a retrospective criterion and result into one event; the CLI intentionally blocks a decision while any test remains only planned.

Match the verification budget to consequence:

- maximum rigor for child safety, privacy, cybersecurity, irreversible action, and sensitive publication;
- one strongest critique, one minimal test, and a time boundary for money, architecture, and public factual claims;
- a predefined sufficiency criterion for reversible drafts, prototypes, and formatting.

After sufficiency is reached, another iteration requires a named defect that could materially change safety, the decision, or user-visible value.

For source-code security, use Codex Security as an independent technical review layer when it is available. Its threat model, findings, validation evidence, and remediation proposals enter this method as `external` evidence or AI critique; they do not become a human decision automatically. Scan only the intended code scope, exclude private archives and child data, and return every proposed remediation through the same preview, test, human-decision, action, and observation cycle. Codex Security does not determine values, approve risk, prove privacy, or replace manual specialist review.

### 6. Preserve the human decision gate

Run `operator-method preview` for the exact proposed action and retain its `action_hash`. The output includes the case id, stable workspace id, complete content, action type, relative path, content hash, expected prior target existence, prior content hash, prior POSIX mode when present, and action hash. Text actions larger than 65,536 UTF-8 bytes are rejected. `--content-file` accepts only a relative, regular, non-linked file inside the current case work directory and reads no more than that limit. A decision authorizes that exact proposal, not merely a broad action category.

Build the complete technical decision packet with `operator-method decision-preview`. Mark its wording with `--packet-author ai` when Codex produced it. The command returns `presented_packet` and `presented_packet_hash` without recording a decision or action.

Present that exact packet and hash in a language the person can verify. The packet contains:

- locked outcome and values;
- evidence and unknowns;
- candidate routes;
- strongest counterargument;
- minimal test;
- remaining risk;
- approved action hash, if an action is proposed, referencing the separate fully shown action preview;
- AI-authored normalized decision wording;
- the selected route id;
- the reviewed counterargument and verdict;
- the proposed self-observation about preservation of meaning;
- explicit acknowledgement that responsibility remains human.

Then stop. The person may reject, revise, or approve the exact packet. A proposal produced by Codex remains an AI proposal even when the person approves it.

The decision packet does not duplicate the action specification or content. Present the unchanged full action preview together with the decision packet; `approved_action_hashes` is the deterministic reference from the packet to that preview. A different path, content, workspace, or expected prior target state produces a different action hash and therefore a different decision packet hash.

If the person approves in the current chat after seeing the unchanged packet, the accepted reply is exactly the single UTF-8 word `подтверждаю`. Relay those exact bytes with `--human-utterance-verbatim`; do not improve, translate, expand, trim, or infer them. Set `--approval-actor human`, `--recorded-by ai`, and `--decision-authority human`, and bind the transition with the already returned `--approve-decision-packet-hash`; do not require the person to type the hash. Codex is then the recorder and later executor, not the author of the utterance or the final authority. The person may instead run the same command directly.

Do not record an approval from silence, a previous packet, a broad earlier instruction, or an answer to a different question. Any change to the normalized decision, rationale, route, critique, self-observation, responsibility acknowledgement, allowed action, or action hash requires a new `decision-preview` and a new human reply.

The CLI records declared provenance; it does not authenticate identity or prove the quality of reflection. Legacy version 2 decisions remain readable as historical evidence, but their `human_statement` and normalized choice do not provide the version 3 separation of utterance, packet author, recorder, and decision authority. Use version 3 for new cases.

### 7. Execute bounded action

Use `operator-method act` only when:

- it implements the recorded human decision;
- it stays inside the confirmed scope;
- it is reversible or separately approved;
- its data boundary is known.

For a version 3 decision, the approved packet authorizes its exact approved action hash once. Codex may execute the unchanged bounded action without inventing a second human confirmation. Previously stored legacy decisions retain their recorded historical behavior and weaker provenance contract; do not present them as version 3 proof.

If the path, content, or expected prior target state differs from the approved preview, do not seek a shortcut: create a new preview and return it to the human decision gate.

Never infer permission to publish, spend money, message third parties, expose personal data, delete data, or involve a minor. Those actions require a separate explicit approval even if the overall route was accepted.

### 8. Observe and learn

Record the actual result with `operator-method observe`, including mismatch between expectation and observation. If the result changes the reusable process, first run `operator-method rule-preview` with:

- the cause of the mismatch;
- the old rule;
- the changed rule;
- the evidence that justified the change;
- `--rule-author ai` when Codex authored the technical wording.

Show the exact rule packet and hash, then use `operator-method revise-rule` only after a new explicit human reply. Store that exact reply separately from the AI-authored rule with the packet hash, recorder, and human decision authority. A prior decision approval does not approve a reusable rule.

Prepare a non-writing export preview for the human to inspect:

```bash
operator-method export --preview --format both --actor ai
```

The preview returns every exact report as UTF-8 text in `file_contents_utf8`, alongside its `file_sha256`, destination, formats, redaction setting, and `export_hash`. Present the complete text, not only the hashes. An unredacted preview requires a separate `--confirm-sensitive` before its text is shown.

After the human reviews those exact texts and replies with exactly `подтверждаю`, relay the returned hash and exact reply without asking the person to type the hash:

```bash
operator-method export --format both --actor ai \
  --approve-export-hash HASH_FROM_EXPORT_PREVIEW \
  --human-utterance-verbatim "подтверждаю" \
  --human-verdict approve \
  --confirm-human
```

Do not invent or infer the export confirmation. Codex may relay the exact current-chat reply only after showing the unchanged preview. Export approval is separate from approval of the underlying decision.

Treat export approval as separate from approval of the underlying decision. Disabling automated redaction also requires `--confirm-sensitive` both before showing the unredacted preview and during execution; never infer it.

The final report must distinguish what the human intended and decided, what Codex proposed, what external evidence showed, what action occurred, and what remains unknown.

For technical claims, rely on reproducible tests and primary documentation; for material risk, seek an independent specialist review inside a stated competence boundary. Agreement between models is not independent validation. Grants, rejections, views, and silence are evidence about a specific channel and its criteria, not proof of human worth, mission truth, or universal method validity.

## Resource-aware behavior

When the person reports exhaustion, stress, sleep loss, overload, or reduced memory:

- reduce the number of simultaneous decisions;
- summarize the locked intention before presenting new information;
- prefer one reversible next action;
- do not use urgency, emotional reassurance, or conversational continuation as substitutes for evidence;
- do not treat impaired capacity as permission for Codex to assume final authority.

## Command examples

```bash
operator-method --json start --case-id change-environment --title "Change the working environment" --intent "Use AI without delegating the final decision" --outcome "A verified public-ready product" --success "Clean install, full guarded cycle, tests, and redacted export" --value "Human retains final authority" --constraint "Limited time and energy" --exclusion "No autonomous publication"
operator-method --json evidence --type fact --actor human --text "I can work on the project on Sunday" --source "calendar"
operator-method --json status --summary
```

Use `operator-method --help` and each subcommand's `--help` for the full command contract.

## Non-negotiable rules

- Preserve meaning over literal examples, but never alter confirmed intent silently.
- Separate fact, interpretation, hypothesis, and unknown.
- Keep raw human wording, AI normalization, approval, recorder, executor, and decision authority distinct; do not present declared provenance as authenticated identity.
- Preserve the epistemic class and causal status of material statements; observed coincidence is not causation.
- Do not record AI-authored wording as a verbatim human statement.
- A chat approval is valid only for the exact packet shown immediately before it; relay its exact bytes and nothing more.
- Do not execute before the human gate.
- Prefer minimal reversible tests before large commitments.
- Preserve privacy by default; publish only deliberately minimized artifacts.
- Treat ethics, safety, and direct harm boundaries as constraints on every route.
- Judge completion by observable action and result, not by the quality of the explanation.
