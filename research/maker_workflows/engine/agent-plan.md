# Should a game-making agent read the cases itself?

The hosted studies exposed an error after retrieval. In one case an answer
accepted a condition about the second shop when the player mentioned the
next one. Also, a direct-answer score does not evaluate how well the same
records help another agent. This is an offline client experiment without a
new hosted planner, writer call, review or title.

## Fixed client comparison

Use the 24 free questions of the first hosted confirmation, 12 free
questions from the next round, and all 30 from the third. They are known
development prompts for the investigator, unseen by each simulated client.
Retain 42 free questions separately from 12 paired targets and 12 edits.
The task asks for one supported player experience. The method may not infer
that an altered request is unanswerable in the rest of the collection.

* Open the installed vector snapshot through actual read-only MCP.
  Send the same question, player channel and genre to each search.
  Compare **anchored** find_examples with a local **hybrid** pool.
  Use eight results at most in either arm. No aliases or rewrites. Every
  displayed record must survive inspect_evidence before it can be relayed.
* For hybrid use three independent searches. PostgreSQL text and exact E5
  cosine each return up to 40 results. The third is BM25 over the player
  statements, with the same cap. Merge with unweighted reciprocal rank
  fusion, offset 60. The agent can ask for more pages in practice. Score
  only its first eight. Each position and contribution can be inspected.
  No optimization of that constant, cohort weights or cutoffs on these
  results. The architecture is a candidate for a separate no-key tool,
  not an authorization to replace the main factual writer.
* Serialize the exact same fields from inspection in both arms. Hide
  method names, scores, keys, thresholds and labels. Collapse identical
  packets by question. Randomize opaque task IDs and mix directions. Use
  fresh, isolated Codex clients with the same instructions, grammar and
  maximum length. Never give a client both answers to one question, or a
  target question and its own edit. They can use only marks in their offered
  statements. Their text is a client interpretation. It must retain its
  quoted record when reported as evidence. No access to the rubric,
  stored consultations or other clients.
* Blind two other AI assessors to assignment and provider for each
  candidate answer. Include the actual original Flash consultation
  as a contextual third arm. It has a different model, a paid planner,
  query rewrites and different candidate budgets. **The paired comparison
  of interest is the two same-family client workflows.** This is not a
  model ranking. Randomize ordering. Same prompt, same fields, same
  criterion, joint positive marks, union of unsupported flags. Use exact
  paired discordance counts. Keep all ties, failures and unanswerable cases.
* Report exposure, citation, complete and useful counts, unsupported
  answers, latency and limitations. Report the scope of any first page.
  Recommend the new discovery route only if it improves joint direct
  or (for a tie) useful answers, with no loss in useful coverage on the
  free questions, no aggregate increase in unsupported answers or in the
  edited stratum. No automatic replacement of the hosted route. The
  deeper diagnostic search can still serve for explicitly requested
  provenance or reproducing ranks. No new data buys or human claims.

## Independently check the final response boundary

Use all preserved hosted source outputs. If the answer includes a factual
player report but has no citation, the service must drop the generated
prose. Prefer a bounded and inspectable response. Verify that the rule
never changes a cited answer, never assumes the entire database is empty,
keeps revision, permissions, session and billing intact, preserves valid
non-source decisions and never admits a source outside the delivered
record set. Report this check separately. A valid citation does not
establish semantic support.
