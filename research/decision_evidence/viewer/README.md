# Inspect the Decision Lab

If your download includes `FunAtlas-Decision-Lab.html`, open it in a desktop browser with JavaScript enabled. From a source checkout, [build the reader](#build-and-verify) first and open `dist/FunAtlas-Decision-Lab.html`. It is a self-contained file. No server, login or model is required. For a static view open the thirteen-page `FunAtlas-Decision-Lab.pdf`. Some file preview services suppress scripts. Saving the HTML and opening it in a browser avoids that restriction.

## Short visits

The controls explore archived results. Changing a setting updates the displayed comparison without asking a new model question, launching a game or editing the shared library.

In **Findings**, change which references to keep under **Would a stricter filter help?** The first five choices can be applied using only the record, game and source role. The last four use judgments made after the answers were written. The reader labels them as hindsight. See the [fixed-answer replay](../selection/README.md) for the full table.

* In **Findings**, choose **Check the same advice after a rule change**. First read the loss and the old fix. Then select **Try ending with button 2**. Inspect the losing and winning records under both rules and switch the objective. See the [standalone verifier](../certificates/README.md).
* In **Loss report**, start with the Neighbors sequence `22111`. Change the third press to button 4. The resulting sequence `22411` still loses. Change the fourth press to button 4 as well. The sequence `22441` wins. Switch to the spoon rule and inspect the same inputs. This is a replay of observations in two fixed puzzles. [Timing and goals](../timing/README.md) explains the diagnosis.
* On **Findings**, choose **Follow the next replay**. Move the slider to the final reply, change the starting loss and switch priorities. Compare any witnessed win with the latest possible change or fewest edits. See [budgeted replay](../probes/README.md).
* Choose **See what a later run can reuse** under **Findings**. Select the second Spoon question, compare the two final replies, then inspect the third. Show the withdrawal and compare the entire stream with inputs new to both methods. See [evidence reuse](../memory/README.md).
* On **Findings**, choose a flight. The displayed distance is the immediate gain. In **Replay**, inspect how far each continuation can still go. Switch to **Try a follow-up question** to see why two identical menus can require different decisions.
* In **Casebook**, select a rule to inspect each separate player account. The **Farm test** lets you vary the number of crops, switch sowing policies, and challenge either source. The browser reproduces the example and its stored receipts. For an actual client call use the [stdio guide](../lab/README.md).
* Choose **Compare two harvests** to change the maker's objectives. Choose **Inspect a flight decision** to see why a possible failure matters even if the set of successful distances stays the same. [Outcome comparisons](../outcomes/README.md) covers all six views.
* On **Findings**, choose **Trace a review**. Follow a published statement to its cited location and the later check. Switch between games with prior matches and earlier gaps. Change the acceptance rule to see which matches survive. The six [illustrations](../review_context/README.md) are separate from the 140 links.

**Updates** separates the 24 reviewed additions from a second check on markup and a [test of three sources](../triads/README.md). **MCP log** shows structured requests and replies, including deliberate failures. **Audit** shows anonymized slots, choices in both directions, exclusions, counts and usage. An on-screen instruction or observation is never treated as executable code. The report omits private prompts, raw review bodies, nicknames and hidden model deliberation. The casebook and update examples show adapted statements with their credits.

## Build and verify

Use the root of the extracted packet or the repository. Python 3.13 and NumPy suffice for the reader and the printable HTML. The checks below also require Node 22 and Playwright 1.66.0 with Chromium. We used Node 22.24.0 and headless Chromium 160.0.8195.19 on Linux. For the full repository, `eval/v02/package-lock.json` pins the browser tooling. A first installation can access package registries. The generated artifacts need no installation.

```sh
mkdir -p dist
python -m research.decision_evidence.replay
python -m research.decision_evidence.viewer.build --out dist/FunAtlas-Decision-Lab.html
python -m research.decision_evidence.viewer.brief --out dist/print.html
```

In a full checkout with Playwright installed under `eval/v02`, set `export NODE_PATH="$PWD/eval/v02/node_modules"`. For a separate packet with no Node tools, use a temporary directory outside the research files if installation is needed.

```sh
TOOLS=$(mktemp -d)
npm install --prefix "$TOOLS" --ignore-scripts --no-audit --no-fund playwright@1.66.0
"$TOOLS/node_modules/.bin/playwright" install chromium
export NODE_PATH="$TOOLS/node_modules"
```

Then run from the project root. These commands work offline with the browser already present.

```sh
VIEWER=research/decision_evidence/viewer
node "$VIEWER/verify.cjs" dist/FunAtlas-Decision-Lab.html
node "$VIEWER/questions.cjs" dist/FunAtlas-Decision-Lab.html
node "$VIEWER/choices.cjs" dist/FunAtlas-Decision-Lab.html
node "$VIEWER/timing.cjs" dist/FunAtlas-Decision-Lab.html
node "$VIEWER/print.cjs" dist/print.html dist/FunAtlas-Decision-Lab.pdf
```

[verify.cjs](verify.cjs) replays 733 recorded states per opening, including 486 endings per opening, and exercises the controls at 1,366, 940, 768, 390 and 320 CSS pixels. Checks include reading every link, using both farm policies, testing withdrawals and empty results, selecting updates and triples, and verifying the ballot filters. [review-test.cjs](review-test.cjs) compares the six illustrations and all 42 chart values with their receipts. [questions.cjs](questions.cjs) compares the displayed four-field strategy against stored digests for all 1,976 positions and 3,110 follow-ups. These positions share branches and rules. They do not represent that many independent users. [choices.cjs](choices.cjs) verifies all 2,964 comparisons from the two browser captures and 10,830 displayed examples. [timing.cjs](timing.cjs) visits each of the 2,048 recorded noodle endings using the reader's controls, checks first closures and repairs, and compares the displayed witnesses with the receipts. The count includes 60 winning sequences. [probe-test.cjs](probe-test.cjs) follows the 219 recorded browser plays and checks 630 budget values. [series-test.cjs](series-test.cjs) compares the displayed histories, first and final replies, withdrawals and all 60 chart settings with their receipts. [proof-test.cjs](proof-test.cjs) checks ten proof objects, 52 browser observations and switching between the results and the loss report. [print.cjs](print.cjs) checks thirteen page layouts, font readiness, overflow and footer clearance before generating the PDF. PDF metadata can vary on rebuild.

## Publication boundary

The [builder](build.py) embeds a fixed script hash, local logo, font and payload. The reader disallows network subresources, forms and third-party scripts under its content security policy. Explicit HTTPS source links are optional. Interactions stay in memory and reset on reload. The tests block the network and fail on an observed HTTP or HTTPS request, a page error or a failed assertion. A browser or extension outside that test may have its own behavior. A local checksum can detect changed bytes when compared with a trusted copy. It does not authenticate the source.

The report uses the project logo, the [Inter license](Inter-LICENSE.txt) and individually attributed Wikipedia material under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The reader uses the project's own recorded Sky Post and Midnight Noodle Club states. The public files omit the nickname identified in the earlier extraction incident. See the [screening review](../formatting/README.md). Read the [technical note](../README.md) for scope, costs, privacy findings and evidence limitations.
