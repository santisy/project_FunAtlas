# FunAtlas v0.2 evaluation protocol

Development record, 15 December 2026 UTC. The original working notes have been translated for this release. This was an internal plan. It has no external registration or independent reviewer. The author had already read the first page of store titles, tags, parts of the distribution and the announcement titles for six pilot games.

## Discovery and selection

1. Use the English US Steam search for games carrying Roguelike Deckbuilder tag 1091588 in default search order. Traverse from the first offset up to the initial total, bounded at 32 pages. Deduplicate AppIDs and look up details in batches of 35. Preserve counts for repeated, unavailable, unreleased and unconfirmed games. Store order, age restrictions, region and collection time can affect the slice.
2. Require release by the time of retrieval and the target tag among the top 20 tags. The additional Card Game, Card Battler, Trading Card Game, Solitaire and Poker tags are overlapping indicators. Keep neighboring games visible. Review volume provides sampling strata only. Approval rates supply no evidence of mechanism quality.
3. A scan proposes UTF-8 byte ranges to inspect. Silence means that the scan found nothing. It cannot establish that a mechanic is absent. Sample the middle tier by available signals, additional tags and review counts. A hosted model may receive short public developer statements, original summaries and synthetic public questions. Keep a private receipt ledger. The same model checking itself can repeat a mistake. Keep rejected and failed units.
4. Preserve the six pilot titles in the focus set. Add design contrasts and low-volume titles. Keep acquisition denominators, retrieval dates, source version hashes, exact byte ranges, evidence role and limits. Do not distribute full bodies, player handles, account identifiers or player-submitted links. Deal with player text separately from developer text. Purposeful sampling cannot identify population shares.
5. A research plan needs a rival account, a contrast or boundary case, a minimal change and an observation that would weaken the proposal. Name the assumptions behind exact calculations. Review objections separately, scoped to edition, study and project conditions. Pending objections must have no effect.

## Amendment after the first batch

The first 453 candidates produced 59 schema failures. Preserve all first attempts. Lock at most one second attempt for structurally invalid units only. Require original keys and a scalar topic. Leave skipped, accepted, irrelevant and inferred decisions intact. Score recovery separately because this retry set is selected on failure.

Take the complement of the initial 256 AppIDs within the same released frame. Order by the frozen seed. Extract at most one candidate per remaining game under the same location rules. Exclude repeated normalized full descriptions across games. Do not expand review or news collection. Report samples separately before combining. Use one serialized ledger with a conservative CNY 1.30 peak-rate ceiling across billable calls.

Order by SHA-256 of `funatlas:meaning:1/{id}` within each first-pass stratum. Inspect 40 accepted, 10 inferred and 10 other valid rejections. For this development audit the coder sees the original decisions. Check the actual sentence for support, scope, promotional promises and topic fit. Log known errors separately and retain the original decision.

## Amendment after the development audit

The conservative check accepted 22 of 40 twice-accepted items. Add a stricter third prompt on every twice-accepted item. Keep the deployed model and input material fixed. Omit audit labels. Reject unparsable returns. Keep all marks. Isolate known errors from both audits even if the third check approves them. A supported rejection remains a recall diagnostic.

Before reading the strict check output, remove all development IDs. Sort by SHA-256 of `funatlas:holdout:1/{id}`. Take 80 twice-accepted and 20 valid rejected candidates (inferred, unclear, promotion or mismatch). Interleave via SHA-256 of `funatlas:blind:1/{id}`. Show the sentence, topic, role and proposed paraphrase. Hide all gate decisions until coding is fixed.

Require direct support, a concrete choice, condition or generation rule and reasonable topic fit. Distinguish changes of meaning, unsupported details, marketing and topic errors. Report retained, lost and unsupported units among the 80. Count supported rejections separately among the 20. The same coding agent built the dataset and audited it. Masking reduces cues but cannot create an independent gold standard. This sample excludes missed statements. It cannot estimate corpus-wide recall or the accuracy of later English rewrites.

## Routing exercise

The checksum in `queries.sha256` fixes 19 direct questions, 19 paraphrases and 10 outside requests. One author supplied the questions, plans and targets. All were available to development. Record top one and top three for rankings, top one for the single-choice hosted reader, valid abstentions and invalid responses separately. Preserve raw router results even if a later serving policy adds checks. Record challenge validity separately. Valid format gives no guarantee that a challenge is insightful.

## Game-making agent experiment

1. Give both conditions one clean starter. Use identical user text, original reference image bytes, game code, assets, public tests, filenames, path, mode, timestamp, locale, resource limits, visible baseline instructions, model deployment, reasoning setting, tool shell, runtime versions and budgets. The MCP tool schemas and their replies are the intervention. Do not add hints, answer keys, hidden grader scripts, history or extra skills to an arm.
2. Use a fresh project, home, client configuration, thread, temporary storage and process space for each run. Block personal history, unrelated credentials, the other build, service source, global settings, shared memory and Internet access. Only treatment sees a read-only design service. A future live model run needs a separately validated inference-only path and authorization equal on both sides. Include tool model cost and time in the budget. Disable internal hosted inference for the first comparison.
3. Randomize order within task. Use anonymous build IDs. Retain failures, including limits, environment failures and unlaunchable games. Analyze by assigned arm even when no tool is called. Record requested and reported deployment, tokens, time, tool names, reply sizes, visible materials and actual first-message hash. Never pick the best run or give a failing arm a special hint.
4. Run the same external technical checks on each build, including regressions in unchanged behavior. Add symmetric tests for the new action, persistence and reachable edge cases before admitting a pair to a human trial. A bug blocks the pair. Keep the original run in the record. If repairs are allowed, lock equal repair budgets and report both waves. A clean suite cannot certify an absence of bugs.
5. Have independent blinded reviewers assess constraints, exposure to the change, objective and tradeoff. Allow ties. Avoid grading by FunAtlas's own suggestions, keyword counts or tool use. Group inference by unseen original task. Translations and repeated seeds are dependent. Distinguish information access from interactive reasoning in separate equal-source comparisons. Evaluate additional skills and alternate models as separate factors.
6. Before recruiting humans, obtain consent, freeze the target population, primary endpoint and stopping rule and balance order. Record missed exposure, early exit and nonresponse separately. Keep self-reported experience, observed behavior and intention to replay distinct. Browser and reducer automation serve only to catch technical faults.

## What has actually been exercised

The transport check prepares a candidate first user input and byte-identical local images. It opens two real, ephemeral CLI threads and makes direct MCP protocol calls on the enabled side. Its method allowlist excludes model turns. It cannot establish that either agent received or acted on that input. The A/A game gate uses two copies of the same unmodified starter and a separate broken control. No paired AI game patches, human recruitment or human preference outcomes are included.
