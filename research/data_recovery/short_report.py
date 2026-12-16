"""Compare old-card rechecks and the separate blind short-claim audit offline."""

import json
from collections import Counter

from funatlas.flash import request_digest
from research.label_recovery.panel import check, digest, same_or_new
from research.label_recovery.population import public_json
from scripts.studio.field.decision_screen import probability

from . import atomic, detail_check, relations, short_trial, specific
from . import operational_report as previous
from .calibration_report import sealed
from .cards import Card
from .claim_report import AUDITS, agreement, ratings, records
from .reading import Item
from .receipts import canonical
from .restore import FOLDER, ROOT

AUDIT = "2513b25b522bcd6d7b06a4f31bca8d869b5e913c114a04bb075bf68956c2e38d"
PREVIOUS = "f8aed0e313872a010c1fef44f35a0a282ce4419b8da50af2fd4db0d412fed8ce"
SHORT = "a9b8105eb213c740e9429e1a2fbe3574b1212096c5b1f2644f8f97c0bcae5548"
DETAIL = "4ce49ab7937701c0aaef3f846de5122d9d603d7aaed8596b1c7afc3445b68024"
READERS = {
    "a": "7641d89df908a3e7594e86c31bf47116f993f21ff0c88f385a6a500ee06d0426",
    "b": "0ad7def1e8ed4f32fc0786571d0cbdb542381409ba31d1ce0f2990a8e1335d21",
}
CRITICAL = ("actor", "logic", "strength", "details")


def scores(item, card, row):
    body = detail_check.body(item, card)
    values = row["scores"]
    check(
        digest(body) == row["request"]
        and isinstance(values, dict)
        and values.keys() == json.loads(body)["questions"].keys()
        and all(map(probability, values.values())),
        "Invalid detail check",
    )
    return values


def critique(item, card, method, record):
    request = atomic.verify_request(item, card, method)
    check(
        request_digest(request) == record["request"]
        and record["verdict"] in (*atomic.STATUS, "truncated", "schema"),
        "Critic mismatch",
    )
    return record["verdict"]


def verify_short(item, before, after):
    first = {k: v for k, v in before.items() if k not in ("quick", "paired_quick", "paired_reason")}
    if "original_mode" not in after:
        check(first == after, "Unrepaired trial changed")
    else:
        mode = after["original_mode"]
        check(
            mode in ("feature", "opinion")
            and before["draft"] == before["outcome"] == ("schema" if mode == "feature" else "shape")
            and before["request"] == after["request"]
            and "proposal" not in before,
            "Repair after review",
        )
        text = item.passage.encode()
        a, b = [text[s["start"] : s["end"]].decode() for s in after["proof"]]
        raw = dict(after["proposal"], mode=mode, operation=a, consequence=b)
        card, why, proof, prior = relations.resolve(item, canonical(raw).decode())
        check(
            card
            and why == "proposed"
            and card.model_dump() == after["proposal"]
            and prior == mode
            and proof == after["proof"],
            "Invalid repair",
        )
    if after["route"] != "prioritize":
        check(after["outcome"] == "not-priority" and "draft" not in after, "Unexpected extraction")
        return
    check(request_digest(atomic.draft_request(item)) == after["request"], "Draft request")
    if "proposal" not in after:
        check(after["outcome"] == after["draft"] != "proposed", "Missing proposal")
        return
    card = previous.proposal(item, after)
    check(
        after["draft"] == "proposed"
        and card.statement.startswith(atomic.START[card.mode])
        and len(card.statement.split()) <= 26
        and 2 <= len(card.mechanic.split()) <= 6
        and (card.mode != "played" or atomic.PERSONAL.search(item.passage)),
        "Invalid short card",
    )
    values = scores(item, card, after["independent"])
    gate = short_trial.quality_gate(values)
    check(
        ("checked" in after) == (after["outcome"] == "supported")
        and ("final_request" in after) == (gate == "review")
        and ("quick" in before) == ("final_request" in before),
        "Wrong review stage",
    )
    if gate != "review":
        check(after["outcome"] == gate, "Score veto mismatch")
        return
    if "quick" in before:
        critique(item, card, "quick", before["quick"])
    verdict = "ok" if "checked" in after else after["outcome"]
    critique(item, card, "reason", dict(request=after["final_request"], verdict=verdict))
    if "checked" in after:
        keep = all(values.get(k, 0) >= 0.85 for k in previous.OPTIONAL)
        trimmed = specific.trim(card, values, dict.fromkeys(previous.OPTIONAL, keep))
        check(trimmed.model_dump() == after["checked"], "Trimming mismatch")


def readings(name, seal, rows, passages, hashes):
    base = ROOT / "audit" / name
    mapping = records(base / "mapping.jsonl", seal["mapping"])
    packet = records(base / "packet.jsonl", seal["packet"])

    def order(part, key):
        return digest(f"FunAtlas/audit/{name}/{part}/{key}".encode())

    groups = {}
    expected = {}
    for group, take in seal["counts"].items():
        pool = [
            k
            for k, r in rows.items()
            if "proposal" in r and ("checked" in r) == (group == "passed")
        ]
        check(take <= len(pool) and (group == "held" or take == len(pool)), "Wrong draw size")
        groups[group] = sorted(pool, key=lambda k: order("draw", k))[:take]
        for k in groups[group]:
            expected[order("blind", k)[:16]] = (k, group)
    check(
        len(packet) == len(mapping) == len(expected) == sum(seal["counts"].values())
        and {m["id"]: (m["key"], m["group"]) for m in mapping} == expected,
        "Unpaired draw",
    )
    for card, ident in zip(
        packet, sorted(expected, key=lambda i: order("shuffle", i)), strict=True
    ):
        k, _ = expected[ident]
        check(
            card
            == {"id": ident, "passage": passages[k], **rows[k].get("checked", rows[k]["proposal"])},
            "Blind packet mismatch",
        )
    readers = [
        ratings(sealed(base / f"{reader}.tsv", sha), expected) for reader, sha in hashes.items()
    ]
    return groups, {k: tuple(v[i] for v in readers) for i, (k, _) in expected.items()}


def detail_filter(verdict, values):
    return verdict == "ok" and min(values[q] for q in CRITICAL) >= 0.80


def paired(old, passages, first, detail, votes):
    cases = [k for k, r in old.items() if "checked" in r]
    check(len(cases) == 120 and [r["key"] for r in detail] == cases, "Mismatched detail checks")
    result = {"all": cases, "quick": [], "reason": [], "reason_and_details": [], "truncated": []}
    reasons = {method: Counter() for method in ("quick", "reason")}
    for key, d in zip(cases, detail, strict=True):
        item = Item(key, passages[key])
        card = Card.model_validate(old[key]["checked"])
        values = scores(item, card, d)
        for method, hist in reasons.items():
            verdict = critique(item, card, method, first[key]["paired_" + method])
            hist[verdict] += 1
            if verdict == "ok":
                result[method].append(key)
                if method == "reason" and detail_filter(verdict, values):
                    result["reason_and_details"].append(key)
            elif method == "reason" and verdict == "truncated":
                result["truncated"].append(key)
    tables = {name: agreement(keys, votes) for name, keys in result.items()}
    baseline = json.loads(sealed(AUDITS / "operational-results.json", PREVIOUS))
    check(tables["all"] == baseline["audit"]["passed"]["agreement"], "Prior ratings changed")
    return dict(verdicts=reasons, agreement=tables)


def trial():
    prior = json.loads(sealed(AUDITS / "operational.json", previous.AUDIT))
    old, passages, labels = previous.trial(prior)
    _, votes = readings("operational", prior, old, passages, previous.READERS)
    audit = json.loads(sealed(AUDITS / "short.json", AUDIT))
    sealed(FOLDER / "claim_audit.py", audit["code"])
    private = ROOT / "private"
    first = records(private / "short-trial.jsonl", SHORT)
    details = records(private / "detail-check.jsonl", DETAIL)
    final = records(private / "relation-trial.jsonl", audit["parents"]["relation-trial.jsonl"])
    for key, before, after in zip(old, first, final, strict=True):
        check(
            all(before[k] == after[k] == old[key][k] for k in ("key", "route", "screen"))
            and ("paired_quick" in before)
            == ("paired_reason" in before)
            == ("checked" in old[key]),
            "Unpaired trial",
        )
        verify_short(Item(key, passages[key]), before, after)
    recheck = paired(old, passages, {r["key"]: r for r in first}, details, votes)
    rows = {r["key"]: r for r in final}
    groups, grades = readings("short", audit, rows, passages, READERS)
    recheck["also_passed_short"] = sum("checked" in old[k] for k in groups["passed"])
    return rows, labels, groups, grades, recheck


def counts(rows):
    return dict(
        proposed=len(rows),
        reviewed=sum("final_request" in r for r in rows),
        passed=sum("checked" in r for r in rows),
    )


def build():
    rows, labels, groups, grades, recheck = trial()
    proposals = [r for r in rows.values() if "proposal" in r]
    passed = groups["passed"]
    groups["unchanged"] = [k for k in passed if "original_mode" not in rows[k]]
    groups["added"] = [k for k in passed if "original_mode" in rows[k]]
    return {
        "sha256": dict(
            audit=AUDIT, short=SHORT, details=DETAIL, previous=PREVIOUS, readers=READERS
        ),
        "previous_passes": recheck,
        "drafts": Counter(r.get("draft", "not-priority") for r in rows.values()),
        "by_original_mode": {
            m: counts([r for r in proposals if r.get("original_mode", "unchanged") == m])
            for m in ("unchanged", "opinion", "feature")
        },
        "vetoes": Counter(r["outcome"] for r in proposals if "final_request" not in r),
        "review": Counter(r["outcome"] for r in proposals if "final_request" in r),
        "optional_on_passes": {
            f: sum(bool(rows[k]["checked"][f]) for k in passed) for f in previous.OPTIONAL
        },
        "topics_on_passes_with_joint_claim_and_neither_fields": Counter(
            rows[k]["checked"]["topics"][0]
            for k in passed
            if all(v[3] and not v[2] for v in grades[k])
        ),
        "audit": {
            name: previous.summarize(keys, grades, labels, rows) for name, keys in groups.items()
        },
    }


if __name__ == "__main__":
    result = public_json(build())
    same_or_new(AUDITS / "short-results.json", result)
    print("Verified short claim report", digest(result))
