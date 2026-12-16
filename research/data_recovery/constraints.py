"""Present complete JSON examples for the literal constraint writer and verify each field."""

from funatlas.flash import payload

from . import atomic, blind_index, clauses, precision, reread
from .cards import Card
from .reading import Item
from .receipts import canonical

PILOT_EXAMPLES = """
Required format. A non-skip object has EXACTLY FIVE keys: operation, consequence, one of rule/played/opinion/wish, mechanic, topic. The clause starts AFTER the supplied opening. Do not include 'One player' or any opening yourself. No 'type' field. Use a different sentence structure from the original English. Examples with invented facts unrelated to this input:
{"operation":"lend out the caravan","consequence":"only during the fair","rule":"the fair is the only time a caravan can be lent out","mechanic":"caravan loan window","topic":"economy"}
{"operation":"open the map","consequence":"route gets covered","opinion":"it difficult to see the route when the map is open","mechanic":"map route visibility","topic":"clarity"}
{"operation":"lost my stamp","consequence":"redid the round","played":"losing a stamp after repeating the round","mechanic":"stamp loss","topic":"loss"}
{"operation":"allow us","consequence":"undo that last move","wish":"an option to undo the most recent move","mechanic":"single move undo","topic":"recovery"}
If the review supplies no concrete interaction with a linked detail, reply {"skip":true}.
Only the actual passage supplies evidence. Return the complete JSON object.
"""


def pilot_request(item: Item):
    item.public_safe()
    if item.statement:
        raise ValueError("An editor cannot read a prior claim")
    return payload(
        precision.WRITER + PILOT_EXAMPLES,
        canonical({"passage": item.passage}).decode(),
        limit=360,
        output="json_object",
    )


SPECIFICITY = (
    "Choose one named object or action and a concrete limitation, result or evaluation "
    "explicitly connected to it. Reject generic complaints about variety, pacing or teaching "
    "unless a designer can tell exactly which feature is at issue. Never turn a goal into an "
    "obligation, co-occurring events into a cause, an individual event into a general requirement "
    "or an uncertain description into an exact benefit. Preserve which object, when, whose "
    "choice, how often and under what conditions. Skip ambiguous references. "
)


def writer_request(item: Item):
    item.public_safe()
    if item.statement:
        raise ValueError("Do not pass an old interpretation to the editor")
    return payload(
        SPECIFICITY + clauses.PROMPT,
        canonical({"passage": item.passage}).decode(),
        limit=360,
        output="json_object",
    )


def draft(cache, item):
    reply = cache.get("literal-claim", writer_request(item))
    card, why, proof = (
        clauses.parse_clause(item, reply.content)
        if reply.finish == "stop"
        else (None, "truncated", [])
    )
    result = dict(key=item.key, request=reply.input_sha256, draft=why)
    if card:
        result.update(proposal=card.model_dump(), proof=proof)
    return result


def verify(cache, item):
    result = draft(cache, item)
    if "proposal" not in result:
        return dict(result, outcome=result["draft"])
    card = Card.model_validate(result["proposal"])
    reply = cache.get("clause-review", clauses.verify_request(item, card))
    verdict = atomic.verdict(reply.content) if reply.finish == "stop" else "truncated"
    return dict(
        result, final_request=reply.input_sha256, outcome="review" if verdict == "ok" else verdict
    )


def finish(ledger, client, cache, item, verified):
    result = dict(verified)
    if result["outcome"] != "review":
        return result
    card = Card.model_validate(result["proposal"])
    evidence = blind_index.read(ledger, client, item, card)
    result.update(independent=evidence, outcome=precision.classification(evidence["scores"], card))
    if result["outcome"] != "review":
        return result
    second = reread.read(cache, item, card)
    result["reread"] = second
    if second["decision"] == "ok":
        result.update(outcome="supported", checked=card.model_dump())
    else:
        result.update(outcome="reread-" + second["decision"])
    return result


def inspect(ledger, client, cache, item):
    return finish(ledger, client, cache, item, verify(cache, item))
