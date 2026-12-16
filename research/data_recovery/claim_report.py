"""Verify the initial 720-passage trial and summarize its blind audit offline."""

import csv
import io
import json
from collections import Counter

from funatlas.flash import request_digest
from research.label_recovery.panel import check, digest, same_or_new
from research.label_recovery.population import public_json
from research.label_recovery.readers import concordance
from scripts.studio.field.decision_screen import probability

from . import cards, fidelity, review
from .calibration_report import sealed
from .reading import Item
from .restore import FOLDER, ROOT

AUDITS = FOLDER / "audits"
SAMPLE = "70d5cfdf08903dabc19f3d618558df47e9ac15a87201cd80d29a204cf7df45aa"
AUDIT = "dee78a9d5fc9d3582b1ec80dfb826a596aa75de1e9ef9972218746b08a49ecbf"
PASSAGE_READINGS = (
    "6dd770852c73942d5b48aa5a504e12717fb21ac5579f0a1a0fa38cad5a19cdd6",
    "ba1fcdf6a40662e13f7f9e69a603cf9e8d1c017d4f933d229771e8ad8188bc1e",
    "351df3e6e0739d6781df982fac1d05e4464a769548927ca60038dbe446dc3f8b",
)
CLAIM_READINGS = {
    "a": "c8bd2ea4f4b368b46c40c0f3d2389d7391264514c5c416e3f1984c96cd957c6e",
    "b": "cc12ce523bca2ec65a4a6d6eff98ef12129c1c19c4aad94bbd868e5343c63894",
}
FIDELITY = "86f09f61c2d8d6cae3fa2452f4044e196b3e4ba35a53efc7a687190e809ce2ae"
LABELS = ("useful", "uncertain", "noise")
QUESTIONS = ("support", "useful", "fields")
ENDPOINTS = (*QUESTIONS, "supported_and_useful", "all_three")


def records(path, sha):
    return list(map(json.loads, sealed(path, sha).splitlines()))


def ratings(raw, ids, *, passage=False):
    """Discard notes. Derive conjunctions per reader before comparing the readers."""
    rows = csv.DictReader(io.StringIO(raw.decode()), delimiter="\t", strict=True)
    columns = ("value",) if passage else QUESTIONS
    check(rows.fieldnames == ["id", *columns, "reason"], "Invalid rating header")
    values = {}
    for r in rows:
        key = r["id"]
        check(None not in r and r["reason"] and key not in values, "Malformed or repeated rating")
        if passage:
            check(r["value"] in LABELS, "Invalid passage label")
            values[key] = r["value"]
        else:
            check(all(r[q] in {"0", "1"} for q in QUESTIONS), "Invalid claim rating")
            s, u, f = (int(r[q]) for q in QUESTIONS)
            values[key] = (s, u, f, s * u, s * u * f)
    check(values.keys() == set(ids), "Unpaired ratings")
    return values


def verify_trial(sources, rows, decisions):
    """Check the source binding at each stage without opening a provider ledger."""
    check(len(sources) == len(rows) == len({r["key"] for r in sources}) == 720, "Trial size")
    check(
        len({r["source"] for r in sources}) == len({r["span"] for r in sources}) == 720,
        "Repeated source or passage",
    )
    pending = iter(decisions)
    for source, r in zip(sources, rows, strict=True):
        item = Item(source["key"], source["passage"])
        text = item.passage.encode()
        check(item.key == r["key"] and digest(text) == source["span"], "Unpaired source")
        check(request_digest(cards.message(item, "off")) == r["request"], "Draft mismatch")
        check((r["draft"] == "proposed") == ("proposal" in r) == ("check" in r), "Draft stage")
        check((r.get("check") == "ok") == ("checked" in r) == ("verdict" in r), "Check stage")
        if "proposal" not in r:
            continue
        proposal = cards.Card.model_validate(r["proposal"])
        check(request_digest(cards.fields(item, proposal)) == r["check_request"], "Field mismatch")
        check(len(r["proof"]) == 2, "Missing evidence")
        for span in r["proof"]:
            a, b = span["start"], span["end"]
            check(0 <= a < b <= len(text) and digest(text[a:b]) == span["sha256"], "Bad evidence")
        if "checked" not in r:
            continue
        card = cards.Card.model_validate(r["checked"])
        claim = Item(item.key, item.passage, card.statement)
        check(
            request_digest(review.request(claim, "contrast", "low")) == r["final_request"],
            "Review mismatch",
        )
        request = fidelity.body(item, card)
        d = next(pending, None)
        check(d and d["key"] == item.key and d["request"] == digest(request), "Unpaired scores")
        scores = d["scores"]
        check(
            isinstance(scores, dict)
            and scores.keys() == json.loads(request)["questions"].keys()
            and all(map(probability, scores.values())),
            "Invalid Decision scores",
        )
    check(next(pending, None) is None, "Extra scores")


def audit_groups(sources, rows, mapping, packet, counts):
    """Recreate the draw and verify the blinded cards contain exactly the checked fields."""

    def order(part, key):
        return digest(f"FunAtlas/audit/development/{part}/{key}".encode())

    groups = {}
    for label, take in counts.items():
        pool = [
            k
            for k, r in rows.items()
            if "checked" in r and (r["verdict"] == "supported") == (label == "passed")
        ]
        groups[label] = set(sorted(pool, key=lambda k: order("draw", k))[:take])
        check(len(groups[label]) == take, "Incomplete draw")
    ids = {order("blind", k)[:16]: (k, label) for label in groups for k in groups[label]}
    check(len(mapping) == len(packet) == len(ids) == sum(counts.values()), "Audit size mismatch")
    check({r["id"]: (r["key"], r["group"]) for r in mapping} == ids, "Draw mismatch")
    for item, ident in zip(packet, sorted(ids, key=lambda i: order("shuffle", i)), strict=True):
        k = ids[ident][0]
        check(item == {"id": ident, "passage": sources[k], **rows[k]["checked"]}, "Packet mismatch")
    return groups


def agreement(keys, votes):
    return {
        name: concordance((votes[k][0][i], votes[k][1][i]) for k in keys)
        for i, name in enumerate(ENDPOINTS)
    }


def audit_summary(keys, votes, labels, rows):
    claims = {k for k in keys if all(v[3] for v in votes[k])}
    complete = {k for k in claims if all(v[2] for v in votes[k])}
    disputed = [rows[k]["checked"] for k in claims if not any(v[2] for v in votes[k])]
    return {
        "agreement": agreement(keys, votes),
        "by_label": {
            label: dict(
                n=len(group), both_claim=len(group & claims), both_all=len(group & complete)
            )
            for label in LABELS
            if (group := {k for k in keys if labels[k] == label})
        },
        "both_claim_neither_fields": {
            "n": len(disputed),
            "one_topic": sum(len(c["topics"]) == 1 for c in disputed),
            "no_optional_phrases": sum(not (c["condition"] or c["response"]) for c in disputed),
        },
        "verdict": dict(Counter(rows[k]["verdict"] for k in keys)),
    }


def illustration(keys, scores, votes):
    """Post hoc filters of audited v1 passes only. No search over cutoffs."""
    core = {k for k in keys if min(scores[k]["play"], scores[k]["support"]) >= 0.5}
    full = {k for k in core if min(scores[k].values()) >= 0.5}
    return {
        name: {
            endpoint: table
            for endpoint, table in agreement(group, votes).items()
            if endpoint in ENDPOINTS[3:]
        }
        for name, group in (("play_and_support", core), ("all_questions", full))
    }


def build():
    sample = json.loads(sealed(FOLDER / "prefilter/sample.json", SAMPLE))
    audit = json.loads(sealed(AUDITS / "development.json", AUDIT))
    sealed(FOLDER / "claim_audit.py", audit["code"])
    sources = records(ROOT / "filter/mapping.jsonl", sample["private"]["mapping.jsonl"])
    rows = records(ROOT / "private/paired-study.jsonl", audit["parents"]["paired-study.jsonl"])
    scores = records(ROOT / "private/paired-fidelity.jsonl", FIDELITY)
    verify_trial(sources, rows, scores)
    readings = {}
    for i, sha in enumerate(PASSAGE_READINGS):
        raw = sealed(ROOT / f"filter/a-{i}.tsv", sha)
        readings.update(ratings(raw, [s["id"] for s in sources[i::3]], passage=True))
    check(len(readings) == 720, "Repeated passage ID")
    labels = {s["key"]: readings[s["id"]] for s in sources}
    base = ROOT / "audit/development"
    mapping = records(base / "mapping.jsonl", audit["mapping"])
    packet = records(base / "packet.jsonl", audit["packet"])
    by_key = {r["key"]: r for r in rows}
    groups = audit_groups(
        {s["key"]: s["passage"] for s in sources}, by_key, mapping, packet, audit["counts"]
    )
    readers = [
        ratings(sealed(base / f"{name}.tsv", sha), [m["id"] for m in mapping])
        for name, sha in CLAIM_READINGS.items()
    ]
    votes = {m["key"]: tuple(d[m["id"]] for d in readers) for m in mapping}
    stages = {
        "input": rows,
        "proposed": [r for r in rows if "proposal" in r],
        "checked": [r for r in rows if "checked" in r],
        "passed": [r for r in rows if r.get("verdict") == "supported"],
    }
    return {
        "sha256": dict(
            sample=SAMPLE,
            audit=AUDIT,
            passage_readers=PASSAGE_READINGS,
            claim_readers=CLAIM_READINGS,
            fidelity=FIDELITY,
        ),
        "stages": {
            stage: dict(Counter(r[stage] for r in rows if stage in r))
            for stage in ("draft", "check", "verdict")
        },
        "passage_labels": {
            name: dict(Counter(labels[r["key"]] for r in group)) for name, group in stages.items()
        },
        "audit": {
            name: audit_summary(keys, votes, labels, by_key) for name, keys in groups.items()
        },
        "pooled_agreement": agreement(votes, votes),
        "post_hoc_passed_at_half": illustration(
            groups["passed"], {d["key"]: d["scores"] for d in scores}, votes
        ),
    }


if __name__ == "__main__":
    result = public_json(build())
    same_or_new(AUDITS / "development-results.json", result)
    print("Verified claim development report", digest(result))
