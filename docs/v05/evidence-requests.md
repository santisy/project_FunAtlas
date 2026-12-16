# Request missing evidence

Use `request_evidence` when there is no citation to challenge. Use
`submit_feedback` for a problem with an existing evidence key. Both live
in the private project database, with independent review histories.

For the v0.4 design MCP server, the operator sets `FUNATLAS_PROJECT` to
a project slug and `FUNATLAS_EVIDENCE_PREVIEW=1` before launch. The client
cannot choose a database, project or edition. The two request tools stay
disabled unless both settings are present.

## Submit and check

At the user's request, call `request_evidence` with two arguments.

```json
{"genre":"management","question":"When do queues hide a customer's next action?"}
```

Choose one of `deckbuilder`, `puzzle`, `management`, `idle`, `arcade` or
`tabletop`. Use 8–500 characters of plain text. Omit secrets, personal
details and private build information. The client sees what you submit.
The server stores the question locally, normalizes Unicode to NFC,
collapses whitespace and preserves case.

Save the opaque `id` for `evidence_request_status`. Both tools return
only `id`, `status` and `step`. Repeating the same normalized question
and genre returns the current receipt, even after rejection or revocation.
Each project and edition can have 200 pending requests.

## Review locally

Only a trusted operator should use the Python interface. Given the same
launch-time `Project` instance or one reopened for that project and edition,
inspect the private entries and choose a pending request by receipt.

```python
from funatlas.studio.evidence_requests import EvidenceRequests

queue = EvidenceRequests(project)
items = queue.entries()
item = next(row for row in items if row.id == receipt_id)
```

After inspecting `item.genre` and `item.question`, record one decision.
Use `"reject"` in place of `"approve"` to close a pending request.

```python
decision = queue.decide(item.id, item.step, "approve")
inquiry = queue.approved(item.id)
```

Only `queue.approved(id)` should supply `genre` and `question` to offline
evidence research. Each call checks the current approval and compares
the stored question and genre with the original submission digest.
Call it again before each use. To withdraw permission,
run `queue.decide(decision.id, decision.step, "revoke")`. Stale decisions
fail. Revocation blocks future reads through `approved` and retains the
local record in `queue.entries(history=True)`. It cannot recall a prior copy.

Treat questions as untrusted text. Keep them out of logs, model prompts
and published results. No submission or decision starts a search, sends
the question to a model, changes a citation or affects retrieval.
