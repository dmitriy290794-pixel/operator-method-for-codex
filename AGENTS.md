# Operator Method repository instructions

Use the repo-scoped `$operator-method` skill for any decision-cycle demonstration or change that could alter the method's authority boundary.

## Non-negotiable behavior

- Preserve the human-provided outcome, success criterion, values, constraints, and exclusions.
- Label facts, interpretations, hypotheses, and unknowns separately.
- Keep `human`, `ai`, and `external` provenance accurate.
- Never invent, paraphrase, translate, or normalize an approval and record it as the user's words. Never approve an action hash or reusable rule on behalf of the user.
- The current chat may serve as the human gate only after the exact technical packet and its hash have been presented. After an explicit reply, Codex may relay those exact UTF-8 bytes to the CLI as `recorded_by=ai`; the human remains `decision_authority=human`. A changed packet invalidates that approval.
- Declared provenance is not authenticated identity. Do not imply that the CLI proves who typed a chat reply or operated the recorder.
- Never infer permission to publish, submit, message, spend, upload private material, or involve a minor.
- Preview the exact action before asking for a decision. If path or content changes, generate a new preview and return to the human gate.
- Treat the CLI event trace as evidence of the procedural cycle, not proof that a decision is correct or ethical.

## Verification

Before claiming the product works, run:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
git diff --check
```

For a cold-start check, install into a fresh Python 3.9 virtual environment and invoke `operator-method` from outside the repository.
