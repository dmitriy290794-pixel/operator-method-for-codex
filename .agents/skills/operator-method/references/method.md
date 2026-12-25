# Operator Method: conceptual contract

## Purpose

Operator Method is a human-governed decision workflow for using an AI coding agent on consequential goals. It is designed for cases where the input may be incomplete, emotional, overloaded, or non-technical, while the desired outcome and values still matter.

The method does not promise correct life decisions. It makes the causal path, evidence, assumptions, authorship, action, and learning inspectable.

## Core cycle

```text
human intention
-> raw free-form input retained with declared provenance
-> AI-authored technical framing reviewed for meaning
-> locked outcome and values
-> current state, assets, constraints, and unknowns
-> causal routes to an entry point
-> strongest relevant counterargument
-> minimal reversible test plan
-> observed test result
-> exact action preview
-> AI-authored decision packet and packet hash
-> literal human approval or rejection
-> bounded action
-> observed result
-> cause of mismatch
-> revised rule
```

## Role contract

### Human

- owns the intended outcome and values;
- decides whether a tradeoff is acceptable;
- accepts or rejects the proposed route;
- accepts, partly accepts, rejects, or leaves the AI critique unresolved;
- checks whether the proposed decision still preserves the intended meaning;
- supplies the literal approval, rejection, or correction after seeing the exact packet;
- remains responsible for the final decision;
- controls public release and sensitive boundaries.

### Codex

- proposes a structured interpretation of the intended outcome for human correction;
- keeps the person's raw input separate from its own normalized framing;
- distinguishes evidence from inference;
- searches for routes and missing information;
- challenges the leading route;
- proposes the smallest useful test;
- may record the exact bytes of a current-chat approval after showing the exact packet, while remaining the recorder rather than the decision authority;
- executes only after a recorded human-authority decision;
- preserves a trace of proposals, decisions, actions, and results.

### External sources

- provide artifacts or observations;
- do not become facts merely because they are authoritative or confidently phrased;
- must be cited or described closely enough to verify.

## Subjective chronology

Keep observable events, contemporaneous human self-reports, later human interpretations, AI proposals, recorder actions, and external evidence distinct. A self-report is evidence that a person reported an experience; it is not automatically evidence of an external cause or a general effect. A technical normalization written by AI remains AI-authored even when a person later approves the packet containing it.

Later clarification adds a linked record rather than rewriting the earlier one. Conflicts stay visible until a stated source, observation, or human decision resolves them; otherwise the status remains unknown. The current version 1 event schema preserves sequence and provenance but does not separately enforce occurrence time, recording time, contradiction, or supersession relations.

### Causal-status integrity

Chronological order or functional similarity does not establish causation. Preserve these classes separately:

- `observed_coincidence`: an overlap was observed; no mechanism is asserted;
- `causal_hypothesis`: a possible mechanism proposed for testing;
- `causal_claim`: a sourced claim that one event affected another;
- `unknown_causality`: the relationship cannot currently be established;
- `not_applicable`: no causal relationship is being discussed.

Changing `observed_coincidence` into causal language is a meaning substitution even if the surrounding summary is otherwise accurate. The CLI enforces consistency between causal status and evidence type and requires a source for a causal claim. It cannot determine whether arbitrary natural-language text is truthful, so human review and external evidence remain necessary.

## External calibration

Trust a verifiable procedure rather than AI confidence or expert status:

- technical claim: reproducible test and primary documentation;
- material technical risk: independent review within a stated competence boundary;
- user benefit: observed completion and outcome;
- commercial value: payment or repeat use;
- external selection or attention: evidence about that channel, not human worth or mission truth.

External results may update a route, implementation, or claim. They do not author the person's values or final responsibility.

## Independent technical security review

Codex Security is the method's independent code-security review layer, not its authority layer. It can build a repository-specific threat model, discover likely vulnerabilities, validate plausible findings, analyze attack paths, and propose remediation. Its outputs are recorded as external evidence or AI critique until their scope, evidence, and practical consequence are reviewed.

The separation of roles is strict:

- Operator Method preserves intention, decision provenance, action authorization, and learning;
- Codex Security examines implementation risk in the selected code snapshot or path;
- the human decides whether a finding changes the route and accepts responsibility for remediation;
- the bounded executor applies only the exact approved patch or action;
- tests and observation determine whether the change worked.

A scan does not prove that the software is secure, private, ethical, suitable for children, or aligned with human meaning. Do not include private archives, credentials, raw conversations, or child data in the scan target. Use synthetic fixtures where a safety boundary can be tested without personal data. Keep deterministic scanners and independent specialist review available for risks beyond the plugin's competence or coverage.

## Critique and precision limits

End critique after the strongest relevant counterargument is tested and the decision boundary is reached. Reopen only for new evidence, a changed constraint, or a new material risk.

Reserve maximum rigor for child safety, privacy, cybersecurity, irreversible actions, and sensitive publication. Reversible prototypes and presentation work require a predefined sufficiency criterion and resource limit. Further refinement requires a concrete defect capable of changing safety, the decision, or observable value.

## What is immutable and what can change

The locked outcome, values, and explicit exclusions cannot be changed by Codex. A human may revise them explicitly.

Routes, assumptions, tests, tactics, and implementation details should change when evidence changes. Protecting a failed route is not loyalty to the intention.

## Epistemic labels

| Label | Meaning | Valid example |
|---|---|---|
| Fact | Direct artifact or observation | A published deadline or a test output |
| Interpretation | Meaning inferred from facts | The deadline makes a large build risky |
| Hypothesis | Testable possible explanation | A smaller product may score better |
| Unknown | Material missing information | Number of submissions in a category |

## Human gate and provenance limitation

For new cases, version 3 keeps five roles or artifacts separate:

1. the person's raw free-form input or literal approval utterance;
2. AI-authored normalized framing or decision wording;
3. the exact presented packet and deterministic packet hash;
4. the actor that recorded or executed the transition;
5. human decision authority.

The current chat may be the human gate: after the exact unchanged packet is shown, the accepted approval reply is exactly the single UTF-8 word `подтверждаю`. Codex may copy only those exact bytes into the CLI as `recorded_by=ai`; it may not compose, expand, translate, trim, or infer the reply. Codex relays the packet hash already produced by the preview, so the person does not type it. If any packet field changes, the old approval is invalid.

The software can require this explicit record and block state transitions without it. It cannot cryptographically prove that a person, rather than an automated agent with the same machine access, typed the confirmation. It also cannot prove that the human reflection is accurate or that meaning was preserved. The public claim is therefore an auditable procedural gate with declared provenance, not proof of human identity or decision quality.

Version 2 remains readable so the historical defect stays inspectable. Its `human_statement` and normalized choice do not separately prove authorship, recorder, and decision authority. Do not use a version 2 case as evidence of the stronger version 3 contract.

## Definition of a completed cycle

A cycle is incomplete if it ends with analysis, a recommendation, or a decision. It is complete only when:

1. an authorized action occurred;
2. its result was observed;
3. the observation was compared with the expected result;
4. any reusable correction was recorded as a revised rule.

A local export is a separate bounded action: first preview every exact UTF-8 report text together with its byte hash, destination, formats, and redaction setting. Execution then requires the unchanged export hash, exact `подтверждаю`, and structured `approve`. The preview must not create directories or reports. Showing an unredacted preview and executing it each require a separate sensitive-data acknowledgement.

## Claims the method does not make

- that AI is neutral or free of influence;
- that human self-knowledge is perfect;
- that the highest-confidence route will succeed;
- that a logged decision is automatically ethical;
- that one personal case proves universal impact;
- that more analysis is always better.
