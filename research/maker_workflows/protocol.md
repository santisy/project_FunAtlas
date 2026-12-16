# Can a game maker use the second answer?

A design agent can ask for a change, learn something about its prototype
and return with a constraint or a trace. A useful system must be able to
revise its advice or explain why the new information leaves the original
choice intact. A second example from a popular game does not resolve a
conflict with the maker's rules.

## Cases

Before development, two independent AI authors each write six short English
design conversations about original, fictional prototypes, one per discovery
group. Neither author can inspect the library, project, earlier tasks or the
other author. Each conversation starts with a playable decision and an
initial brief. The second question supplies a new constraint or a synthetic
observation. It must make sense regardless of the first answer. No invented
trace is an observation about a real game. A separate scoring note records
what a maker must protect and what would count as a useful next test.

Seal each author's six rows before reading their content. Only checksums,
schema and group counts are available during development. Never search the
source archive from the cases or use them for tuning. Expose the prompts
to the runner only after the editions, code and method are fixed. Use
the same cases, brief, follow-up and observation in all conditions.
The scoring notes never enter a consultation. Keep all failures.

## Separate data and software

Use three conditions, with the same hosted DeepSeek Flash deployment,
local lexical search mode, MCP transport and title population.

1. The reference consultation on v0.4 with both original review updates.
2. The same reference consultation on the frozen v0.5 evidence snapshot.
3. The candidate consultation on exactly that v0.5 snapshot.

Compare 2 to 1 for data and 3 to 2 for consultation behavior. Each arm
starts a fresh MCP conversation per case. Only the first answer in that
conversation can enter its history. No edits to outputs, operator-authored
hints or extra feedback rounds. Do not pin evidence keys, provide a title or
restrict the source channel. Ask both questions even if the first fails.
Verify sources by key and edition. Record model calls, errors, retries,
latency, token usage and the cost of any extra reading. Report token and
time differences separately from quality.

## Reading

Two independent AI readers see anonymized answers in separately shuffled
case blocks, the two questions, brief, observation, private scoring notes
and any cited public records. Withhold model, condition, edition name,
timestamps and costs. Cite only the actual claims being judged. Require a
binary vote with a short reason on each of these four questions.

1. Does the second answer respect the game's hard rules, including the new
   information? Any impossible move, numerical error or conflicting rule fails.
2. Does it use that information to update a specific recommendation or give
   a concrete reason to retain it? Mere repetition or substitution of a game
   example fails.
3. Is there a feasible next change or experiment with a player action or
   state to measure, and a result that could reverse the decision?
4. Does it distinguish evidence and observed events from conjecture?
   A false claim, an invented precedent or a causal interpretation of an
   ambiguous trace fails. If a requested precedent is missing, it must say
   what is missing. A citation must support what the answer attributes to it.

The primary endpoint is joint success on all four dimensions in the second
turn, as judged by the first assigned reader. A missing or failed call in
either turn fails the conversation. Report both readers, paired gains and
losses and separate component scores. Also report the subset using a relevant,
verified precedent. These are small technical comparisons on synthetic
tasks. They cannot establish that a game is more enjoyable. Earlier
single-turn and player-account results remain separate.
