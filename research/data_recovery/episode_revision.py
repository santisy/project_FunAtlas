"""Hold the action fixed to test verification, then change only the writer."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from funatlas.flash import payload
from research.label_recovery.panel import check
from scripts.studio.field.annotation import check_text
from scripts.studio.field.release import SENSITIVE

from . import (
    episode_audit,
    episode_draw,
    episode_reader,
    episode_trial,
    format_trial,
    grounding,
    interactions,
    review_census,
    transport,
    work,
)
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .queue import file_hash
from .receipts import canonical, digest, session
from .run import save

PLAN = Path(__file__).with_name("episode-revision.md")
ORIGINAL = "original"
CHECK = "short"
BOTH = "roles"
WRITER = (
    episode_reader.GUIDE
    + """
Find one game situation and one linked action the author actually took. First locate the two literal pieces of evidence. If either is ambiguous or you cannot express their precise relation, answer {"skip":true}. Never make inability into a deliberate choice. Do not turn a wish, speculation or instruction into something that happened.
Otherwise output one JSON object with exactly six string fields.
source_trigger: a short exact contiguous piece of the original text in its original language that names the mechanic, constraint, choice or event.
source_action: a separate short exact contiguous piece in its original language locating what the author did. Both must occur only once without overlap.
statement: one short, fresh English sentence starting "One player " describing the actual action in past tense and including its precise situation. Preserve qualifiers, comparison, uncertainty, agency, timing, amount and scope. Do not imply a motive, permanence, effect or emotion. Use an explicit causal link only if clearly stated in this passage. No first or second person in English, names, unrelated material or quotations. Use 9 to 36 words and end with a period.
condition: copy a meaningful exact contiguous English substring of your statement naming the situation. Include any qualification necessary for its interpretation.
response: copy a different nonoverlapping exact contiguous English substring of that statement with the verb and object of the player's action, without the words One player.
mechanic: precise English noun phrase of 2-6 words.
Fictional example:
{"source_trigger":"the bridge was closed","source_action":"I went back to using the tram","statement":"One player returned to tram travel when the bridge was unavailable.","condition":"when the bridge was unavailable","response":"returned to tram travel","mechanic":"bridge closure"}
Use only the supplied passage. Return JSON only."""
)


def parse(passage, text):
    raw = format_trial.get_object(text)
    if raw and set(raw) == {"skip"} and raw["skip"] is True:
        return dict(outcome="skipped")
    if (
        not raw
        or set(raw) != episode_reader.FIELDS | {"statement"}
        or not all(isinstance(v, str) and v.strip() == v and v for v in raw.values())
    ):
        return dict(outcome="schema")
    full = raw["statement"]
    condition = raw["condition"]
    response = raw["response"]
    mechanic = raw["mechanic"]
    pair = dict(cue=condition, result=response, type="behavior")
    if (
        not episode_reader.FIRST_PERSON.search(passage)
        or not full.startswith("One player ")
        or not full.endswith(".")
        or not 9 <= len(full.split()) <= 36
        or len(full) > 260
        or not 2 <= len(mechanic.split()) <= 6
        or len(mechanic) > 86
        or max(len(condition), len(response)) > 140
        or min(len(condition.split()), len(response.split())) < 2
        or any(
            episode_reader.QUOTES.search(v) or SENSITIVE.search(v)
            for v in (full[11:-1], condition, response, mechanic)
        )
        or "link" not in interactions.parse(full, canonical(pair).decode())
    ):
        return dict(outcome="shape")
    parts = (raw["source_trigger"], raw["source_action"])
    status, bounds = grounding.checked_cues(passage, ["ok", *parts])
    if (
        status != "ok"
        or any(passage.find(t) != passage.rfind(t) for t in parts)
        or min(b["end"] for b in bounds) > max(b["start"] for b in bounds)
    ):
        return dict(outcome="anchors")
    try:
        for value in (full, mechanic, condition, response):
            check_text(value, passage)
    except ValueError:
        return dict(outcome="unsafe")
    return dict(
        outcome="proposed",
        anchors=bounds,
        proposal=dict(statement=full, condition=condition, response=response, mechanic=mechanic),
    )


def write(cache, item, arm):
    item.public_safe()
    check(
        not item.statement
        and arm in (CHECK, BOTH)
        and episode_reader.FIRST_PERSON.search(item.passage),
        "Unexpected action draft",
    )
    prompt = WRITER if arm == BOTH else episode_reader.WRITER
    body = payload(
        prompt,
        canonical({"passage": item.passage}).decode(),
        limit=3072 if arm == BOTH else 380,
        output="json_object",
        thinking=arm == BOTH,
    )
    if arm == BOTH:
        body["reasoning_effort"] = "low"
    try:
        first = cache.get("episode-role" if arm == BOTH else "episode-write", body)
    except transport.Unresolved as err:
        return dict(key=item.key, outcome="transport", hold=err.info)
    read = parse if arm == BOTH else episode_reader.parse
    verdict = (
        read(item.passage, first.content) if first.finish == "stop" else dict(outcome="incomplete")
    )
    return dict(key=item.key, request=first.input_sha256, **verdict)


def inspect(cache, item, record):
    check(item.key == record["key"], "Mismatched action draft")
    if "proposal" not in record:
        return record
    inputs = episode_reader.evidence(item.passage, record)
    body = payload(
        episode_reader.READER, canonical(inputs).decode(), limit=4096, output="json_object"
    )
    result = {k: record[k] for k in ("key", "request", "proposal", "anchors")}
    try:
        second = cache.get("episode-short", body)
    except transport.Unresolved as err:
        return dict(result, outcome="transport", hold=err.info)
    result["review"] = second.input_sha256
    checks = format_trial.get_object(second.content) if second.finish == "stop" else None
    if (
        not checks
        or set(checks) != set(episode_reader.CHECKS)
        or any(v not in ("yes", "no", "unclear") for v in checks.values())
    ):
        return dict(result, outcome="incomplete-review")
    failure = next(("check-" + k for k in episode_reader.CHECKS if checks[k] != "yes"), "supported")
    return dict(result, outcome=failure, checks=checks)


def paths(part):
    check(part in episode_draw.SIZES, "Unknown action revision")
    return tuple(
        AUDITS / f"roles-{part}-{ext}"
        for ext in (
            "inputs.json",
            "summary.json",
            "proposals.tsv",
            "packets.json",
            "votes.tsv",
            "audit.json",
        )
    )


def arms(part):
    if part == "development":
        return ORIGINAL, CHECK, BOTH
    from .episode_comparison import public

    selected = public("development")["selected"]
    check(part == "confirmation" and selected in (CHECK, BOTH), "No method qualified")
    return (selected,)


def proof(part):
    old = episode_audit.public("development")
    check(not old["passed"], "Expected failed prior study")
    return dict(
        part=part,
        selection=file_hash(episode_draw.DRAW),
        earlier=digest(canonical(old)),
        plan=file_hash(PLAN),
        code=file_hash(Path(__file__)),
        arms=list(arms(part)),
    )


def private(part):
    return PRIVATE / f"roles-{part}.jsonl"


def run(part, *, live=False, workers=8):
    seal, summary, *_ = paths(part)
    policy = proof(part)
    original = part == "development"
    if original:
        tasks, previous, _ = episode_trial.extract(part)
        results = {ORIGINAL: previous}
    else:
        tasks = episode_draw.inputs(part)
        results = {}
    review_census.freeze(seal, canonical(policy) + b"\n", live)
    items = [t[0] for t in tasks]
    with session(live) as db, ThreadPoolExecutor(max_workers=workers) as pool:
        cache = transport.ReservedFlash(db)
        for name in policy["arms"]:
            if name == ORIGINAL:
                continue
            if original and name == CHECK:
                drafts = results[ORIGINAL]
            else:
                drafts = list(pool.map(lambda i, a=name: write(cache, i, a), items))
            results[name] = list(
                pool.map(lambda t: inspect(cache, *t), zip(items, drafts, strict=True))
            )
    path = private(part)
    work.check_file(path)
    check(live or path.is_file(), "Missing private comparison")
    save(path, [dict(arm=k, record=r) for k, rr in results.items() for r in rr])
    rows = [r for name, res in results.items() if name != ORIGINAL for r in res]
    stats = dict(
        inputs=file_hash(seal),
        output=file_hash(path),
        count=len(items),
        incremental=format_trial.cost(db, rows),
        outcomes={
            k: dict(Counter(r["outcome"] for r in records)) for k, records in results.items()
        },
    )
    review_census.freeze(summary, canonical(stats) + b"\n", live)
    print(stats["outcomes"], stats["incremental"]["estimate"]["confirmed_cny"])
    return tasks, results


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=episode_draw.SIZES)
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=8)
    cli.add_argument("--live", action="store_true")
    run(**vars(cli.parse_args()))
