# Second historical review update

Planned on 2026-12-15 at 22:58 UTC, after the [two-policy comparison](backfill-plan.md). This is a production allocation guided by that comparison. It does not supply an independent estimate of the advantage of either policy. It uses only the previously captured Steam pages and only the five additional groups. The candidate counts, budgets and previous yields are already known. No new passage has been sent to the model.

## Selection

Start with the earlier study's 218 eligible games. Use the distinct Steam review document and mechanic topic counts after the first reviewed supplement. Skip titles that have already reached ten distinct review texts covering at least three topics. Keep games with at least three retained review documents and at least eight previously unused eligible review passages. Retain the original exclusions for source identity, earlier attempts, prior approved spans, edited reviews, release status, title clarity and passage relevance.

For each eligible game request the smaller of its remaining supply, 80 passages and `12 + 10 × max(1, 10 − distinct reviews)`. Ten more passages per missing review approximates the first update's yield. Twelve more allow for variation. The cap limits concentration. The one-review floor gives a game with ten documents but fewer than three topics a chance to add another topic. These choices favor games with existing material. The allocation cannot measure gaps among games with few reviews.

Rebuild the original ordered pool. Skip all previously sampled texts, including rejected attempts. Skip duplicates across packets in ascending AppID order. Do not substitute games or collect more pages. A preliminary count before the cross-game duplicate check suggests 93 titles and at most 4,586 new passages. Freeze exact keys and the parent hash before extraction.

## Review and delivery

Use the earlier extraction and qualification pipeline, with the first supplement as the parent. Use a separate cache and metering prefix. Set an off-peak ceiling of CNY 21 including pending reservations at the local conservative tariff. Stop before peak time. Resume only from consistent receipts. Stop and report incomplete coverage if the ceiling is reached.

An assistant checks every surviving proposal against the underlying text and title using the [precision rubric](precision-plan.md). The review omits coverage progress and game-level targets. Hold any unfaithful, unsupported or too-generic account. Personal details, raw passages and private provider fields stay out of the archive.

Report the number of games, input passages, proposed observations, retained distinct reviews, newly covered game and topic pairs, and games crossing the stated threshold in each group. Include provider requests and costs. Retain each decision and a pointer to the final model check. Verify a two-step opt-in update on the original edition and confirm that it advances no collection clocks. Test the additional records in the search index and roll back. Keep the evaluation edition, earlier optional update, maker trials and prior reports unchanged.
