# One completed example

This directory contains the exact local runtime snapshot of one finished cycle. It contains no private data. The unchanged state retains `privacy.visibility = private`, which is the CLI's cautious local default; that field was not rewritten because manual editing would invalidate the event-chain evidence.

This snapshot was prepared locally. Its publication is a separate externally visible action from the local decision recorded below and is governed by a separate explicit human approval.

The case records one complete cycle:

1. a human-defined outcome and boundaries;
2. an AI-proposed bounded route and counterargument;
3. a non-mutating preview and containment test;
4. the human's literal confirmation, critique review, self-observation, responsibility acknowledgement, and exact approved action hash;
5. one AI-executed local text-file action;
6. an objective filesystem observation;
7. a separately human-confirmed rule revision.

The human statement and rule revision remain in Russian because the event chain preserves the exact words used at the decision gate. Their control meaning is:

- only the shown `demo.txt` action inside `build-week-v2` was approved;
- publication and submission were not approved by that decision;
- an explicit chat confirmation is the human gate only after the exact current action packet has been shown;
- a changed action requires a new packet and a new decision.

The recorded action used action-specification version 2 and targeted a file that did not yet exist. The event chain is intentionally not rewritten after approval. Subsequent audit produced version 3 of the action specification, which also binds the prior POSIX mode of an existing target; the current automated suite contains regression tests for content and mode changes before execution and undo.

Verify the snapshot without network access:

```bash
PYTHONPATH=src python3 -m operator_method \
  --root examples/completed-case/runtime \
  --case build-week-v2 \
  --json doctor

shasum -a 256 \
  examples/completed-case/runtime/cases/build-week-v2/work/demo.txt
```

Expected file checksum:

```text
e553627329e6cd9e96478e0b1b67bad883b4fe175f27b6bc78fd04c7a34553d9
```

The snapshot contains no raw conversations, child data, credentials, account information, financial data, or private biographical archive. Its event-chain integrity proves internal sequence consistency, not truth, identity, ethical correctness, or perfect self-understanding.
