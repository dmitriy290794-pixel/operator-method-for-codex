# Safety and privacy boundaries

Read this reference before a cycle involves minors, personal data, public communication, money, deletion, credentials, health, legal status, or other consequential external actions.

## Approval classes

### Local and reversible

Codex may execute after the case contains an explicit human-authority decision and the approved decision packet still matches the exact action preview. The human may approve in the current chat with exactly `подтверждаю`; Codex may record only those exact reply bytes and must identify itself as the recorder. Examples: creating a new file inside the case workspace, producing a draft, or running tests.

### External or consequential

Require a separate explicit approval immediately before execution:

- publishing or submitting materials;
- sending messages or forms;
- spending or transferring money;
- changing account access or permissions;
- deleting or overwriting data;
- uploading private files;
- accepting legal terms;
- actions involving a minor.

For every approval class, show the exact technical packet before asking. For version 3 decisions and version 2 rule revisions, only the exact single-word reply `подтверждаю` can accompany the structured `approve` verdict. AI-authored wording, literal human reply, recorder, executor, and decision authority remain separate. Silence, contradictory or additional wording, an approval for an earlier packet, or a broad instruction is not approval for a changed external action.

### Prohibited within the reference implementation

- handling credentials or API keys;
- autonomous financial transactions;
- autonomous publication;
- deleting files outside a generated case workspace;
- collecting direct identifiers of children;
- presenting an AI as a child's friend, person, emotional authority, or replacement for a caregiver.

## Data minimization

Store only what is necessary for the decision cycle. Prefer generalized descriptions over names, locations, account details, medical facts, or raw private conversations.

Before export:

1. enumerate every field leaving the local case;
2. remove direct identifiers and unrelated context;
3. replace private source material with a minimal verifiable description when possible;
4. flag any remaining sensitive field;
5. require the human to approve the exact export separately from the underlying decision.

Use `export --preview` first and inspect every exact report in `file_contents_utf8`; each text must match its `file_sha256`. The executing command must repeat the same destination, formats, and redaction setting with the returned `--approve-export-hash`, exact `подтверждаю`, and structured `approve`; a changed state, path, format, redaction setting, rendered byte, or a symlink in any existing parent invalidates the approval. An unredacted preview and execution each require `--confirm-sensitive`.

## Minors

The reference implementation is for an adult operator. A child must not be used as an experimental subject to validate the method.

If the method later informs a child-facing product:

- the caregiver defines the boundary;
- the child's observed interest is distinguished from the caregiver's inference;
- the AI supports creation without choosing identity, values, or goals for the child;
- no open-ended emotional relationship with the model is assumed;
- privacy and age-appropriate safety require a separate product review.

## Cognitive load

When impaired sleep, exhaustion, acute stress, or overload is reported, the system must surface that condition as a decision constraint. It should narrow the next step and recommend delaying irreversible decisions when delay is possible. It must not infer incapacity, diagnose the person, or take authority by default.

## Public evidence

Publish the minimum causal trace needed to verify the method. Do not publish raw personal archives merely because they strengthen a story. A public case should preserve chronology, decision provenance, evidence class, and boundaries while removing private life details that do not affect the causal claim.

Before publishing a first-person claim, verify that its authorship, epistemic class, causal status, and degree of certainty match the source. An observed coincidence must remain non-causal. An AI interpretation cannot be converted into the person's voice through summarization, translation, or approval of a larger packet. Any material mismatch invalidates the current control package and requires a corrected review.

## Codex Security boundary

Codex Security is a separate technical reviewer for source code. Use it after a runnable implementation exists, before public release, and again after material changes to security-sensitive code. The normal sequence is:

1. define the exact repository or scoped path and exclude private archives, credentials, raw conversations, and child data;
2. run a read-only scan and review its threat model, coverage, findings, validation evidence, and remaining unknowns;
3. record a supported finding as external evidence or AI critique, not as an automatic decision;
4. let the human accept, partly accept, reject, or defer the proposed remediation;
5. apply an accepted change through the normal exact-action boundary;
6. rerun relevant tests and the security scan, then record the observed result.

Codex Security does not authorize publication, data transfer, account access, or involvement of a minor. It does not prove anonymity, ethical alignment, preserved human meaning, or complete absence of vulnerabilities. A proposed patch remains a proposal until reviewed and approved.
