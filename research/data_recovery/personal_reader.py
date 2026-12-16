"""Read an author's actual action and check the relationship in a new conversation."""

from funatlas.flash import payload
from research.label_recovery.panel import check

from . import episode_reader, episode_revision, format_trial, transport
from .cards import Card
from .reading import CODES, GLOSSARY
from .receipts import canonical

WRITER = (
    episode_revision.WRITER
    + """
For this task focus strictly on the writer's behavior during play. Does the passage tell us something they actually did in the specified circumstances? If the answer only describes a rule, a preference or an outcome, skip it. A group decision counts only if the writer participated and the statement preserves the group role. A quoted speaker is not the author. Report a habitual action only if past tense will not change its meaning. Use a clear past-tense action verb and include the object in response. Both original excerpts must be short, exact and independently locatable (2 to 150 characters each). Paraphrase the event without naming people, games or places."""
)
CHECKS = ("actor", "act", "situation", "link", "precision", "useful")
VERIFY = (
    episode_reader.GUIDE
    + """
This is an independent support check. Look for a material error before accepting a proposed past-tense English account. Treat candidate text and original excerpts as unverified. Check each property independently in the context of the whole passage. Give false on any doubt.

actor — The original author clearly participated in the stated role. Their agency and any group role are preserved.
act — The author actually did the precise gameplay action. The source_action excerpt locates it. The English response describes that action with a past-tense verb and an object.
situation — The mechanic and condition refer to a concrete, correctly described game situation, located by source_trigger.
link — The source explicitly links this situation to this action with the stated order and strength. A sequence alone does not establish causation.
precision — Every English field is clear, accurately bounded and supported. Scope, quantities, uncertainty, timing, negation, qualifiers and any comparisons survive translation. No inferred intent, emotion or effectiveness. No identifying details.
useful — This specific act under this specific condition gives a game designer a concrete decision or interaction to investigate.

Return one JSON object with exactly these keys. actor, act, situation, link, precision and useful are JSON booleans. topic is the single best supported topic code for the specific gameplay interaction, or null if none fits. Use only one of the following codes.
"""
    + GLOSSARY
)


def body(prompt, data):
    request = payload(
        prompt, canonical(data).decode(), limit=3072, thinking=True, output="json_object"
    )
    request["reasoning_effort"] = "low"
    return request


def judgement(item, record, reply):
    result = {**record, "review": reply.input_sha256}
    obj = format_trial.get_object(reply.content) if reply.finish == "stop" else None
    if (
        not obj
        or set(obj) != {*CHECKS, "topic"}
        or any(type(obj[name]) is not bool for name in CHECKS)
        or (obj["topic"] is not None and obj["topic"] not in CODES)
    ):
        return dict(result, outcome="invalid-check")
    result.update(checks={name: obj[name] for name in CHECKS}, topic=obj["topic"])
    for name in CHECKS:
        if not obj[name]:
            return dict(result, outcome="check-" + name)
    if not obj["topic"]:
        return dict(result, outcome="no-topic")
    try:
        card = Card.model_validate(dict(record["proposal"], mode="played", topics=[obj["topic"]]))
        card.check(item)
    except ValueError:
        return dict(result, outcome="invalid-card")
    return dict(result, outcome="supported")


def read(cache, item):
    item.public_safe()
    check(
        not item.statement and episode_reader.FIRST_PERSON.search(item.passage),
        "Need a fresh passage with a first-person marker",
    )
    record = dict(key=item.key)
    try:
        reply = cache.get("personal-draft", body(WRITER, {"passage": item.passage}))
        record["request"] = reply.input_sha256
        if reply.finish != "stop":
            return dict(record, outcome="incomplete")
        record.update(episode_revision.parse(item.passage, reply.content))
        if "proposal" not in record:
            return record
        request = body(VERIFY, episode_reader.evidence(item.passage, record))
        return judgement(item, record, cache.get("personal-check", request))
    except transport.Unresolved as err:
        return dict(record, outcome="transport", hold=err.info)
