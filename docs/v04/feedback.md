# Give an agent a project memory with a review step

A maker can challenge an analogy, report a rule that changed, or nominate a move from an approved playtest. Each submission points to one existing evidence key. The reference keeps its original text. The operator chooses whether the observation applies to this project.

A useful distinction is who observed what. A player of a reference game might have reported that an interaction was hard to predict. A browser playing the designer's own game might show that two different clicks produced a loss. Neither account explains why a person got stuck. The designer can investigate whether the remaining choices still matter before adding a tutorial.

## Start a private project

Install the expanded edition first. Choose an opaque lowercase slug for one project and one group of trusted callers. Use a different slug for another team. The server process controls this value. Supplying no project disables the write tools. A project does not create a shared login, an access control service or a public endpoint.

```sh
export FUNATLAS_EDITION=v04
export FUNATLAS_PROJECT=serving-study
uv run --offline --frozen funatlas-mcp
```

In a local MCP client, set these variables on its stdio server command. The same variables enable the queue in `scripts.studio.game_review` with an [explicit game grant](playtest.md). The v0.4 studio uses it when launched with `--sky`. A normal vote in the blind comparison never enters this queue.

Store no credentials or personal details in the observation. The project ledger lives at `~/.local/share/funatlas/projects/<slug>.sqlite3`. It requires an owner-only directory and single-link file. A client cannot set the path. The operator and anyone with access to that OS account can read it. Records are scoped to the installed index edition, including the encoder version. Index changes do not silently carry a suppression forward.

## Nominate one observation

First inspect the source that led to the suggestion. In this example a different game's player said that poorly explained interactions forced them to guess. A maker can question the scope of that analogy by calling `submit_feedback` with the following arguments.

```json
{
  "evidence": "gordian-en11-9",
  "category": "scope",
  "observation": "Our prototype previews both recipients. We have no observation of whether a first-time player notices the swap."
}
```

The response includes an opaque receipt, the evidence key, a step number and a pending state. Repeating an identical request returns its current receipt. Check progress with `feedback_status` and the receipt's `id`. The client does not have an approval tool. A missing source, invalid build, stale decision or full review queue stops the operation.

| Category | Use it when |
| --- | --- |
| `scope` | The recommendation depends on a rule the prototype lacks. |
| `source` | The paraphrase appears to misrepresent the passage. |
| `outdated` | A newer version may have changed the rule. |
| `conflict` | Another source or observation challenges the interpretation. |
| `playtest` | The maker observed an event in an identified build. Supply a build slug. |

For a browser-verified event, use `submit_playtest_step` on the granted server after `playtest_report` returns `complete`. Pass a `selection` object with the reference key as `evidence`, the one-based `move` and the current report's `traceHash` as `trace`. The server checks the approved files, seed, action count, continuous state hashes and terminal state. It constructs the description from the chosen control, observable result and tested branch. It binds the observation to the runtime, trace, step and report hash. A client typing those words or supplying its own report digest cannot create that replay binding. The choice of which source to connect remains a judgment for the reviewer.

After a loss, call `find_recovery` with the granted build. If it reports a win on another path, a second nomination can include that path. Set `move` to the reported `step` and set `include_recovery` to `true`. This ties the alternative to its first different click and to the original run. A different move number, a stale trace or an incomplete search cannot support the nomination. The reviewer can share either observation, both or neither.

## Review locally

In a second shell, choose the same project and edition. Read the observation and original evidence, check the actual build if one is named, and copy the current receipt ID and step. In the following commands replace the example ID with that receipt.

```sh
export FUNATLAS_PROJECT=serving-study
uv run --offline --frozen funatlas-studio --expanded feedback
id=replace-with-receipt-id
uv run --offline --frozen funatlas-studio --expanded feedback \
  --id "$id" --step 1 --decide attach --share
uv run --offline --frozen funatlas-studio --expanded feedback --history
uv run --offline --frozen funatlas-studio --expanded feedback \
  --id "$id" --step 2 --decide withdraw
```

| Decision | Effect on the next request |
| --- | --- |
| `attach` | Keeps a local annotation for the operator. No observation text goes to the hosted model. |
| `attach --share` | Allows the two latest shared attachments per offered evidence key to reach the answer writer. Shared notes on cited keys are disclosed to the maker in `grounding.project`. |
| `exclude` | Filters the key out of recommendations and comparison tools, including attempts to pin it. Direct source inspection stays available for auditing. |
| `dismiss` | Closes a pending report with no active change. |
| `withdraw` | Deactivates an attachment or exclusion for future requests. Preserves its history. |

Only the current step may change. On a revision, the next consultation drops the previous generated suggestion and summary while retaining relevant designer lines. Resetting the conversation leaves the project in place. Withdrawing consent cannot undo a previous transmission or remove text the designer supplied themselves. Use a fresh thread when comparing the effect of one review decision.

## Verify what reached the model

The [round-trip study](../../scripts/studio/v4_feedback.py) uses a temporary project, an archived five-choice browser game and a separate control project. An MCP client requests a playthrough, nominates the same click twice to check deduplication and starts a fresh conversation for each condition. In the recorded loss it asks the same question four times. Should the maker preview the last serving or teach the swap again?

| Condition | What the writer can see about this run |
| --- | --- |
| Pending | No project observation. The receipt awaits review. |
| Shared | A loss on the last serving and the result of trying a different final click. |
| Recovery | Both the last-serving observation and an approved winning continuation that diverges at move three. |
| Withdrawn | Both permissions have been withdrawn. The writer input must match the pending condition. |

Only the recovery conversation gets a follow-up. The maker specifies that a player must still have a chance to change the result and invites a challenge to both options. Evaluate that reply separately. The change in wording and history makes it a different question. A new live game without a recovered path skips this condition and its follow-up.

The [development record](../../eval/v04/feedback/pilot.json) illustrates the risk of a narrow question. At the fifth click the run was already lost. The tested path and the 15 other continuations after the observed third click all lost. A different third click followed by two more choices could win. A preview can explain the last loss, but it comes too late to save this run. The winning path does not establish that a player would find it or enjoy it.

The script also checks that excluding a pinned key stops a request before any model call, that withdrawing the exclusion restores access and that the other project remains unaffected. Exact repeated requests reuse saved responses. These checks cover data flow and provenance. They do not measure player preference or establish the effect of advice on a finished game.

```sh
uv run --offline --frozen python -m scripts.studio.v4_feedback
```

The offline check recomputes the artifact and writer-input hashes, validates the game grant and trace, checks citations against the installed dataset files and reconciles the event sequence. It needs no database, browser or API key. With the sandbox and browser installed, add `--replay` to repeat the observed path and the last alternative, search the earlier continuations again and click through the recovered win. This uses no hosted inference.

## Reproduce the historical writer

The [feedback script](../../scripts/studio/v4_feedback.py) selects the original dialogue procedure with `registered_dialogue=True`, including for a new live collection. This preserves the conditions of the [recorded study](../../eval/v04/feedback/study.json). Its follow-up incorrectly said that a preview before the fifth click could still save the run. The current service checks that claim separately.

To collect a separate example under the historical procedure, install the full index and browser first. Set the DeepSeek key in a private environment, then run the command below. The explicit live flag permits hosted processing of the public game's UI text and the questions. The output folder contains local model receipts. Do not publish that folder.

```sh
work=$(mktemp -d)
uv run --offline --frozen python -m scripts.studio.v4_feedback --private "$work" --live
```

## How the current service handles that follow-up

When a verified recovery is shared and offered to the writer, the [timing check](timing.md) can block a suggestion that arrives too late. Replaying this follow-up through the current guard returns a clarification about move three. It asks what information the maker can show before that choice. The earlier answer remains available in the historical record.

A source-level correction requires a separate audit and a reviewed edition. See [updating the dataset](updates.md) for adding fresh Steam observations. No project action rewrites shared data, retrains the model or turns an opinion into a fact.
