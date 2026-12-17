# Mechanism pages

An optional page groups reviewed player accounts for one mechanic. A maker can
follow a highlight to the full statement, its source limit, the build and any
screening flags. The two highlights are a proposed reading of one paraphrase.
Their order in the statement need not be the order of events. The question
suggests a test in the maker's game. It carries no evidentiary weight.

## Preparing one candidate

Use the pinned `Pack`, a caller-supplied `Call` and receipt list, and the active
`ReviewState`. The compiler accepts up to 24 distinct player account keys.
It drops excluded keys before matching the title. A content word or existing
mechanics facet must match the statement or its reviewed mechanic. A curated
pair remains together if either side or its shared mechanic matches and both
keys are available. Synonyms outside that vocabulary can be missed.

```python
from funatlas.studio.mechanism_pages import Page, compile_page, expand, validate_page

candidate = compile_page(pack, call, receipts, title, keys, reviews=reviews)
validate_page(pack, candidate)
```

An empty window uses no model call. Otherwise the `compile-page` stage uses
the engine's normal retry and receipt handling. The input contains a title,
numbered statements and paired numbers. The model may select up to eight
accounts and propose one open question. It may abstain. The server rejects
unknown or repeated selections, split pairs, ambiguous or overlapping
passages, invented fields and changed wording. The pack supplies topic links
with their supporting keys and curated contrasts. Keep opposing statements
separate even when they share a mechanic or source game.

## Reusing a reviewed revision

The compiler has no storage or publication step. Review the proposed reading
against each full statement, especially negations, missing conditions, actor
changes and hypothetical events. Retain the candidate's revision separately
if the reading is accepted. The digest identifies content. It cannot certify
semantic accuracy or authenticate the reviewer.

```python
page = Page.model_validate_json(saved_json, strict=True)
validate_page(pack, page)
if page.revision != accepted_revision:
    raise ValueError("The selected revision has changed")
keys = expand(pack, [page], scope, reviews, query, limit=12)
```

Expansion validates all supplied pages against the current edition and the
records offered to the model. It filters by current project exclusions, game,
genre and channel before ranking. Unresolved scopes yield no keys. Title
words, cue phrases and reviewed mechanic labels can retrieve an account.
Outcome words refine those matches. The proposed question is never searched.
Resolve returned keys through the normal evidence reader before citation.
An empty result leaves the wider collection unexamined.
