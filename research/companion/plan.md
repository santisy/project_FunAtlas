# What does a game maker gain from a reference library?

Prospective plan · 19 December 2026 UTC · Public snapshot c7bce2f3. This plan precedes the new prompts, draws, model runs, application code and outcomes. Existing counts, the player topic inventory, earlier studies and development examples were known. Keep the 15–17 December studies separate.

## Claims and controls

A model may already know a standard design principle. Compare the same deployed DeepSeek Flash model with the same brief, allowed response length, output schema, sampling configuration and no web access. Vary the reference block. Give plain search the same explicit game scope and the same maximum of four records as the companion. Count wrong answers, losses, unknowns, invalid output, tokens, cache usage and time. Do not score a missing internal key against the unassisted model. Use cold independent requests, not a conversation between arms. Keep mistakes and empty searches.

[Qian et al.](https://arxiv.org/abs/2607.24010) motivate paired benefit and harm accounting. [Ghosh et al.](https://arxiv.org/abs/2608.26379) motivate distinct retrieval and downstream measures. [CounterMem](https://aclanthology.org/2026.findings-emnlp.1054/) motivates the intervention that withholds a document. These are adaptations to this project. They do not validate this implementation.

### A. A specific fact, independent of eloquence

Select up to 20 different titles per catalog group from screened developer notes with a standalone, nonnegative numeric value. Include changes with multiple amounts. Mask the last eligible amount. Drop version strings, years, ordinals and passages with the answer repeated. Use the first eligible record per game in ascending SHA-256 order with salt `funatlas-19-facts`. Freeze the inputs before model calls. Report counts and balance. Exclude the two demo games and developer notes used as worked examples in the new code. Do not tune on the drawn cases.

Ask for the missing value from the dated note given the game, date and remaining wording. Compare no evidence, scoped BM25, companion and companion with the matching source document removed. Remove the entire document before retrieval, including any links to its statements. References contain no answer label. The fourth condition is diagnostic. Report exposure, exact numeric accuracy, confident errors, unknowns, invalid forms, changes from right to wrong and from wrong to right. Score against the published note. A value alone earns the same credit in each condition. An exact cue makes this an intentionally easy lookup test. This cannot estimate real design performance or whether the model independently remembers a game. It also cannot establish accuracy against every historical game build.

### B. A new design question with no required citations

Request 120 briefs, twenty per group, in 24 independent batches of five. The author receives a genre, a general design situation and output requirements. No source, dataset, tool name, development example, judge prompt or candidate answers. Each brief should specify a fixed rule, an observed problem, a goal and a request for a concrete change. No existing title is required. Freeze all slots before evaluating. Invalid or duplicate slots remain unresolved. Keep the sealed prompts away from implementation work until candidate code is committed.

Compare a general model alone, the same model with top four plain BM25 notes and the same model with up to four companion references. Use the text-only, key-free release configuration. No hidden game facts or test outcomes. Require a concrete edit, rationale, competing explanation, observable test and rejection criterion. Instruct all arms to keep rules fixed. No reward for using or naming examples. Hide condition labels, source lists and keys from the judge. Use the same rubric twice in opposite order, with fresh calls. Require both orders to prefer the same proposal. Ties, failed answers and disagreements are unresolved. Track repeated fixed-rule violations separately. The two votes are a position check by one model family. They do not provide independent human validation. Use three pairwise comparisons including the plain search control.

### Scoring and interpretation

Primary comparisons are companion vs unaided numeric accuracy, and companion vs each control on design preference. Include all assigned slots. Numeric accuracy differences use paired cases. For preference use (wins minus losses) divided by assignments. Compute percentile intervals with 10,000 deterministic resamples by title for A and by author batch for B. Use exact two-sided sign tests on nonzero title or batch differences, Holm correction across the three primary comparisons. A positive result requires a net advantage of at least ten percentage points, a positive lower 95% bound and adjusted p below .05. Report raw counts even on a miss. Only claim an advantage over simple retrieval when that direct contrast passes. Report regressions and equivocal results. No preference test measures human enjoyment. Budget failures, timeouts and malformed completions are accounted for without choosing favorable retries. No upgrade on the basis of a single successful demo.

### C. An independent maker and a real build

Use fresh Codex CLI contexts on the same original single-round browser game task, matching seed, code, art, controls, starting instructions, model, tool and time limits and review opportunity. Only the treatment may use FunAtlas. Give both the same local game tests and documentation. Keep the reference library and evaluation code outside both workspaces. Keep the public adapter small. Allow one draft and a revision in each arm, then replay each using the same initial state and settings. Verify the actual tool exchanges, failures, accessibility of controls, legality, determinism and outcomes. Report what each agent changed. A single pair demonstrates integration and cannot establish a general improvement in game design.

### D. Checks on the data, updates and playtester

Reconcile the packaged catalog, notes, role counts, independent source identities, links, missing fields, duplicates and offsets. Sample included and withheld material with deterministic ordering. Keep source checks and human verification distinct. Test retrieval at fixed scope, conflicting players, operator review, hostile input, session and project isolation, surviving a restart, invalidating dependent advice, rejecting stale writes, versioned additions, rollback and budget behavior. Compare the browser report with exhaustive outcomes for known small games. Test incomplete exploration, nonreplayable controls, a changed build and an independent build. Keep actual measurements separate from hypotheses and user reports.

### Records

Keep the public artifacts in English. Preserve inputs, source keys, generator settings, blinded assignment, results, per-call hashes and usage for replay. No raw Steam review text, personal identifiers, CLI credentials, hidden deliberation or private project history. A study-wide ceiling of 12 CNY at the project's conservative peak estimate applies to the new hosted evaluation, including unknown reservations. This is a local estimate, not a provider invoice. Use the existing Flash deployment, no new capture or model training. Document any deviations with their timing.
