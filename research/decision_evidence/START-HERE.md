# FunAtlas Decision Lab

Read the [study](README.md) and [local MCP guide](lab/README.md). Run commands from the directory containing `pyproject.toml`. The standalone HTML runs locally without a server. Source links are optional. The PDF is a thirteen-page, static summary. For a two-minute visit, start with pages 10–11. In the HTML, choose **Loss report**, change button 1 on move 3 to button 4, then choose button 4 on move 4 as well. Switch rules to see what changes. In **Findings**, try **Follow the next replay** or **See what a later run can reuse**.

For a concrete example of an expired recommendation, choose **Check the same advice after a rule change** in **Findings**. Change the final button and inspect both results. [Check the supporting records](certificates/QUICKSTART.md) with Python alone, without installing the SDK.

```sh
C=research/decision_evidence/certificates
python3 -I -S "$C/verify.py" "$C/examples/neighbors-latest.json"
python3 -I -S "$C/verify.py" "$C/examples/spoon-latest.json"
```

To see the limits of filtering, go to **Findings** and change the options under **Would a stricter filter help?** Compare the total number of direct selections with their share among retained references. [See how the fixed proposals and votes were handled](selection/README.md).

## Reproduce the public tables

Use Python 3.13 with NumPy, or install the locked environment once with `uv sync --frozen`. The first installation may need network access to package registries. No model key, database, game source, remote service, private evaluation archive or raw player comments are required.

```sh
sha256sum -c SHA256SUMS --quiet
python -m research.decision_evidence.replay
```

If using uv, substitute `uv run --offline --frozen python` for `python`. On macOS the checksum command is `shasum -a 256 -c SHA256SUMS`. The file lists identify accidental changes, with no signature or external trust root.

## Try the agent interface

```sh
uv run --offline --frozen python -m research.decision_evidence.timing.walkthrough
uv run --offline --frozen python -m research.decision_evidence.timing.walkthrough --game spoon --path 22111
uv run --offline --frozen python -m research.decision_evidence.probes.walkthrough --game neighbors --path 11211 --priority fewest
uv run --offline --frozen python -m research.decision_evidence.memory.walkthrough
uv run --offline --frozen python -m research.decision_evidence.probes.acceptance
uv run --offline --frozen python -m research.decision_evidence.lab --linked --app 2666510
uv run --offline --frozen python -m research.decision_evidence.outcomes.acceptance
uv run --offline --frozen python -m research.decision_evidence.timing.acceptance
uv run --offline --frozen python -m research.decision_evidence.questions.acceptance
uv run --offline --frozen python -m research.decision_evidence.lab.linked_acceptance
```

The first two examples start their own MCP server, submit previously observed states and check a proposed recovery. The following two examples start with one run and reuse a history respectively. See [one more replay](probes/README.md), [replay history](memory/README.md), [loss timing](timing/README.md) and [outcome comparisons](outcomes/README.md). The acceptance clients also exercise deliberate refusals.

Use `python -m research.decision_evidence.lab --linked --series` for the complete local MCP stdio process after activating the environment. It waits for an MCP client. These commands run locally without listening on a port. Avoid the optional paid selector when working offline. The package includes research programs for historical methods. Private-stage reconstruction needs original receipts. Use the public replay above.

For many new local sessions, see [faster first lookup](lab/startup.md). A one-time optional build projects the public statements into a local file. Use `--prepared` for subsequent lexical calls in the same checkout. The client still opens a new, private project session each time.

## Scope

This packet adds a research profile to [FunAtlas at 1cdeca1](https://github.com/santisy/project_FunAtlas/tree/1cdeca1301c337be0721382be0194eb655cef9a7). It contains the tracked runtime, the dependency lock, four public chart tables and the inherited Python dependencies of the included studies. Use the pinned repository for the remaining documentation, browser tooling, historical workflows and packaged-game build. No new license is granted here. See [Wikipedia attribution and share-alike terms](../../docs/v04/wiki-notice.md), individual source records and the [Inter license](viewer/Inter-LICENSE.txt). The project has not selected an overall license.
