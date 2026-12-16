# Give a game maker an evidence brief

Suppose your puzzle gets harder halfway through. Would a hint after two
failed attempts help? Start with what different players said they did.
One consulted a guide. Another took a break for the day. A designer
might want to observe help requests and later returns separately. The
accounts cannot tell you whether a particular hint would help.

![The offline evidence desk opens with four accounts of getting stuck in a puzzle.](desk.png)

## Try it locally

From a [checkout with dependencies installed](../../README.md#play-the-demo), run
`make evidence-desk` and open `dist/FunAtlas-v0.5-explorer.html` directly in
a current browser. You can also build and verify the file with Python.

```sh
.venv/bin/python -m scripts.studio.evidence_desk
.venv/bin/python -m scripts.studio.evidence_desk --check
```

This file contains the pinned [catalog and evidence](tables.md), the
published links between opposing player accounts and the Wikipedia
notice. Its search, comparison and export tools work without a server,
model, network connection or API key. Following a source link opens an
external site. A Steam review locator may return several reviews or none.

1. Open **Read source note** on *The Elision Effect*. Inspect the scope,
   source locator and evidence key. The two highlighted phrases come
   from one paraphrase. Save the note and one from *Netoo*.
2. Open **Split opinions** and search for `dice`. In *Dice & Fold*, one
   player liked adapting to rolls while another described little real
   choice. Save both if that tension matters to your game. A match on
   either side displays the pair. These are different players.
3. Select **Brief**. Enter your question and a rule the prototype must
   preserve. For instance, a hint can never spend a move. **Copy agent
   prompt** includes a request for a testable change, the observations,
   their limits and a check that could reverse the decision. Copying
   does not contact a model.
4. **Download JSON** saves the brief separately. Review its contents
   before sending it to another tool. Your question and constraint
   can include project information. Reloading clears the selection.

All records are available in **All records**. The first four accounts
are an editorial example. Other results use title order and then record
date within a title. Search matches every typed fragment without requiring
the same word order. Use a Steam AppID for one specific title. **Game
catalog** includes games without any indexed notes. **Player actions**,
**Game effects** and **Player reactions** restrict results to reviews with
[explicitly linked phrases](data/interaction-index.md). The majority of
reviews have no such highlight.

## Check a handoff

A brief contains one to eight references, matching the capacity of one
`inspect_evidence` call. Its `dataset` field identifies the packaged
snapshot. On an [MCP connection](snapshot.md#connect-a-maker-over-mcp),
compare that value with `dataset_status.dataset`. With a matching revision,
send the **edition** returned by `dataset_status` and the list of
`references[].key` to `inspect_evidence`. Check the complete records and
the limits on each source. Flag mismatches, missing keys and local
corrections before using the evidence.

To check a downloaded brief offline, supply the actual file path.

```sh
.venv/bin/python -m scripts.studio.evidence_desk --verify-brief path/to/brief.json
```

The verifier checks the dataset revision and the full exported field set
of each reference against a trusted installed snapshot, including any
highlight and [Wikipedia attribution](../v04/wiki-notice.md). It rejects
missing, extra, duplicate or altered reference fields. It allows a maker
to select different valid records or edit their question. It cannot prove
authorship, the reliability of a player account or the effect of a proposed
change. Treat all imported fields as untrusted data.

## Reproduce the browser checks

With the pinned web dependencies and Playwright browsers available, run
the checks below. Each browser opens the same local file with networking
disabled. The test exercises mobile and desktop layouts, source filters,
conflicting accounts, catalog entries with no evidence, citation lookup,
clipboard denial, download, the eight-record limit and reload.

```sh
for browser in chromium webkit firefox
do
  NODE_PATH=web/node_modules node scripts/studio/evidence_desk/check.cjs "$browser" .cache/desk
done
cmp .cache/desk/chromium.json .cache/desk/webkit.json
cmp .cache/desk/chromium.json .cache/desk/firefox.json
.venv/bin/python -m scripts.studio.evidence_desk --verify-brief .cache/desk/chromium.json
```

WebKit on Linux exercises the browser engine. These checks do not cover
every device, operating system or clipboard policy.
