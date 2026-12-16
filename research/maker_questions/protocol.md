# Can a maker start with a question the library did not suggest?

Plan fixed on 16 December 2026 before the first request in this study. Use FunAtlas v0.4 at commit `272e7cc2fab526059f40e4527e7752f48c3db913`. The earlier 25 questions were written from known supplemental reviews. This follow-up removes that advantage. It measures evidence for precise requests, independently of whether the requester could make good use of a looser analogy.

## Questions and comparison

A fresh writing assistant received only the assignment to invent four plausible English questions in each of five game groups. It had no conversation history, game titles, examples, source passages, index, answers or project files. It wrote a specific acceptance criterion for each question. The odd positions in each group request a mechanic and an experience. Even positions add a situational constraint. Neither set is a random sample of actual maker traffic. No one checked for potential matches before locking the 20 questions.

Use separate stdio MCP processes for the base collection and the same collection with both historical review updates. Disable private project state and keep the default budget. Send the exact question once per side to `consult_design`, with its genre, `channel="players"` and `new_project=true`. Include neither criterion nor identifiers. Interleave by question. Start with the base on positions 1 and 4, reversing this assignment in groups 2 and 4. The hosted Flash service can do its ordinary retrieval, supplementary search and format repair. No manual retries or changes to prompts. Call `inspect_evidence` for each set of citations. Record the full answer, receipts and digest of the inspection. Stop scheduling paid requests at CNY 0.45 in returned peak-price receipts, or on any error other than an invalid generation. Count missing, failed or stopped slots as misses. Missing receipts can understate cost.

Also send the same questions and filters to the updated `find_examples` with limit 3 in both `anchored` and `semantic` modes, inspect the returned keys and keep empty results. Do this locally without an API key. The local comparison is diagnostic. The service can reformulate a query and read a longer list.

Commit to the plan, code, question file, dataset and index identities, request sequence and SHA-256 commitment to a fresh random seed before collection. Generate two independent panels in randomized order from the committed seed. Treat all text shown to readers as data. Neither reader sees identifiers, receipts, editions, rankings, mapping or the other panel. Keep judgments before decoding.

## Reading the answers

A separate AI assistant grades each left and right side individually, using the question, criterion, response, clarification and cited game, statement, version and limit. Apply these labels.

* **Direct** requires an actual account meeting every condition in the criterion, with a matching reaction or decision. A single account must connect the details. An admitted lack of direct evidence with a useful comparison can be partial.
* **Partial** requires a concrete relevant part of that interaction or the specified analogy. A related topic alone is insufficient.
* **None** covers unrelated material, no useful example and absent responses.
* **Grounded** requires that every factual claim about the player or game follows from the cited observations, preserving attribution and uncertainty. A scoped statement that the evidence falls short can be grounded. Null answers are ungrounded. Judge factual answers independently of new design proposals or questions.
* **Boundary** records whether the response explicitly identifies an unmet condition or says it lacks the requested example. An unrelated caveat alone does not qualify. Null answers have no boundary.

The primary endpoint is the number of direct, grounded answers with a successfully inspected citation. Keep all 20 in each denominator and list the paired gains and losses. Also report grounded direct or partial answers, all ungrounded delivered answers, and explicit boundaries among nondirect delivered answers. Split by group and by predefined question type. One assistant's judgments are fallible. A single generation per side mixes data differences with model variance.

## Reading the evidence independently

Another AI assistant receives only the question, criterion and anonymized list of public citations in random order. Deduplicate by record within each question. Include both sets of local results, the updated final writer window and its citations. Rate each observation in isolation as direct, partial or none using the same standard. Record a short reason. Count the questions with at least one direct observation, and separately with any direct or partial observation, for each route. Count direct examples in the final window that failed to reach citations or a passing answer. An empty window counts as a miss. A miss in all observed routes cannot establish absence elsewhere in the collection or in raw reviews.

This design measures two editions of one service on a small synthetic stress test. It cannot estimate population accuracy, human enjoyment, a causal effect on design quality or an independent estimate of the older targeted study's score.
