"""Verify the single-topic confirmation trial and both blind readings offline."""

import json
from collections import Counter

from funatlas.flash import request_digest
from research.label_recovery.panel import check, digest, same_or_new
from research.label_recovery.population import public_json
from scripts.studio.field import decision_screen

from . import cards, confirmation, fidelity, routing, specific
from .calibration_report import sealed
from .claim_report import AUDITS, ENDPOINTS, agreement, ratings, records
from .filter_draw import PUBLIC
from .reading import Item
from .receipts import canonical
from .restore import FOLDER, ROOT
from .screen_report import KNOWN, read_public

SCREEN = "191ae1a600d43f97c998d273d20cf8aada302e565fa6cfeb24b71b31473ff08b"
AUDIT = "209ac610432fd0948e57449b4e20817fb748b48a604ea5f7cbad13dd378abc2c"
RULE = "a987442c7ab7793f44f7c1e10177ac71e67d4075641eed1049bd296cd3870d0c"
READERS = {
    "a": "64aa1faf69b021f7bd2eafe5e97f413ea5a31a0b1a62c1a87bea669246b273eb",
    "b": "baf9dbfbbaacccc8e6766a8b2d767acf5d88cff3f41a2874f770bce0005696ba",
}
OPTIONAL = ("condition", "response")


def proposal(item, row):
    """Reparse the recorded draft with its two original UTF-8 evidence spans."""
    text = item.passage.encode()
    raw = row["proposal"].copy()
    for name, span in zip(("operation", "consequence"), row["proof"], strict=True):
        a, b = span["start"], span["end"]
        check(0 <= a < b <= len(text), "Evidence outside passage")
        raw[name] = text[a:b].decode()
    card, reason, proof = cards.parse(item, canonical(raw).decode())
    check(
        card
        and reason == "proposed"
        and len(card.topics) == 1
        and row["proposal"] == card.model_dump()
        and row["proof"] == proof,
        "Proposal or evidence mismatch",
    )
    return card


def verify_claim(item, row):
    """Bind the requests and recompute each veto and field deletion from sealed outcomes."""
    check(request_digest(specific.write_request(item)) == row["request"], "Draft request")
    fields = {"key", "screen", "route", "request", "draft", "outcome"}
    if row["draft"] != "proposed":
        check(row.keys() == fields and row["outcome"] == row["draft"], "Invalid draft outcome")
        return
    card = proposal(item, row)
    fields.update(("proposal", "proof", "independent"))
    independent = row["independent"]
    request = fidelity.body(item, card)
    scores = independent["scores"]
    check(
        independent["key"] == item.key
        and digest(request) == independent["request"]
        and isinstance(scores, dict)
        and scores.keys() == json.loads(request)["questions"].keys()
        and all(map(decision_screen.probability, scores.values())),
        "Invalid independent check",
    )
    gate = specific.gate(scores)
    if gate != "review":
        check(row.keys() == fields and row["outcome"] == gate, "Wrong veto")
        return
    fields.update(("verdict", "index", "final_request"))
    verdict, flags = row["verdict"], row["index"]
    check(
        request_digest(specific.check_request(item, card)) == row["final_request"], "Critic request"
    )
    if verdict == "supported":
        fields.add("checked")
        check(
            flags.keys() == set(OPTIONAL) and all(type(v) is bool for v in flags.values()),
            "Invalid phrase decisions",
        )
        checked = specific.trim(card, scores, flags)
        checked.check(item)
        check(checked.model_dump() == row["checked"], "Filtered card mismatch")
    else:
        check(
            verdict in (*specific.FAILURES, "truncated", "schema") and flags == {},
            "Invalid rejection",
        )
    check(row.keys() == fields and row["outcome"] == verdict, "Invalid critic outcome")


def trial(audit):
    screen = json.loads(sealed(PUBLIC / "confirm-seal.json", SCREEN))
    manifest = json.loads(sealed(PUBLIC / "confirmation.json", screen["packet_manifest"]))
    policy = json.loads(sealed(PUBLIC / "thresholds.json", screen["policy"]))
    sealed(FOLDER / "routing.py", policy["rule"])
    sealed(FOLDER / "confirmation.py", manifest["code"])
    sealed(FOLDER / "specific.py", RULE)
    refs = read_public("confirm")
    private = ROOT / "private"
    sources = records(private / "confirm.jsonl", manifest["queue"])
    decisions = records(private / "decision-confirm.jsonl", screen["decisions"])
    rows = records(private / "specific-confirm.jsonl", audit["parents"]["specific-confirm.jsonl"])
    check(
        len({s["source"]["sha256"] for s in sources})
        == len({s["key"] for s in sources})
        == len({s["span"]["sha256"] for s in sources})
        == len(sources)
        == 1080,
        "Repeated source",
    )
    for i in range(3):
        packet = b"".join(
            canonical({"id": s["id"], "passage": s["passage"]}) + b"\n" for s in sources[i::3]
        )
        check(digest(packet) == manifest["packets"][f"packet-{i}.jsonl"], "Passage packet")
    labels = {}
    for source, decision, ref, row in zip(sources, decisions, refs, rows, strict=True):
        key, passage = source["key"], source["passage"]
        span = source["span"]
        check(
            key == decision["key"] == row["key"]
            and source["language"] == source["source"]["language"]
            and source["id"] == confirmation.order("id", source["source"]["sha256"])[:16]
            and all(source[k] == ref[k] for k in ("id", "group", "genre", "language", "signal"))
            and span["sha256"] == digest(passage.encode())
            and span["end"] - span["start"] == len(passage.encode()),
            "Source or reference mismatch",
        )
        check(
            not ref["hold"]
            and decision["tokens"] == ref["tokens"]
            and decision["probabilities"] == {k: ref[k] for k in KNOWN}
            and digest(decision_screen.message(passage)) == decision["request"] == row["screen"]
            and row["route"] == routing.scheduling(decision) != "hold",
            "Screen mismatch",
        )
        labels[key] = ref["reference"]
        verify_claim(Item(key, passage), row)
    return {r["key"]: r for r in rows}, {s["key"]: s["passage"] for s in sources}, labels


def draw(rows, passages, counts):
    """Use the untrimmed proposal for holds and only the filtered card for passes."""

    def order(part, key):
        return digest(f"FunAtlas/audit/operational/{part}/{key}".encode())

    mapping, packet = [], []
    for name, take in sorted(counts.items()):
        field = "checked" if name == "passed" else "proposal"
        pool = [
            k for k, r in rows.items() if "proposal" in r and ("checked" in r) == (name == "passed")
        ]
        check(take <= len(pool) and (name == "held" or take == len(pool)), "Incomplete audit")
        for k in sorted(pool, key=lambda k: order("draw", k))[:take]:
            ident = order("blind", k)[:16]
            mapping.append({"key": k, "id": ident, "group": name})
            packet.append({"id": ident, "passage": passages[k], **rows[k][field]})
    check(len({m["id"] for m in mapping}) == len(mapping), "Repeated audit ID")
    return mapping, sorted(packet, key=lambda r: order("shuffle", r["id"]))


def summarize(keys, votes, labels, rows):
    def counts(group):
        return {
            "n": len(group),
            **{
                name: sum(all(v[i] for v in votes[k]) for k in group)
                for i, name in enumerate(ENDPOINTS)
            },
        }

    def split(category):
        groups = {}
        for k in keys:
            groups.setdefault(category(k), []).append(k)
        return {key: counts(group) for key, group in groups.items()}

    approved = [k for k in keys if all(v[3] for v in votes[k])]
    return {
        "agreement": agreement(keys, votes),
        "fields_given_both_claim": agreement(approved, votes)["fields"],
        "both_yes_by_passage_label": split(labels.get),
        "both_yes_by_outcome": split(lambda k: rows[k]["outcome"]),
        "both_yes_by_mode": split(lambda k: rows[k]["proposal"]["mode"]),
    }


def build():
    audit = json.loads(sealed(AUDITS / "operational.json", AUDIT))
    sealed(FOLDER / "claim_audit.py", audit["code"])
    rows, passages, labels = trial(audit)
    mapping, packet = draw(rows, passages, audit["counts"])
    base = ROOT / "audit/operational"
    for key, rebuilt in (("mapping", mapping), ("packet", packet)):
        check(rebuilt == records(base / f"{key}.jsonl", audit[key]), "Audit draw mismatch")
    readers = [
        ratings(sealed(base / f"{name}.tsv", sha), [m["id"] for m in mapping])
        for name, sha in READERS.items()
    ]
    votes = {m["key"]: tuple(d[m["id"]] for d in readers) for m in mapping}
    passed = [r for r in rows.values() if "checked" in r]
    return {
        "sha256": dict(screen=SCREEN, audit=AUDIT, rule=RULE, readers=READERS),
        "stages": {
            "draft": dict(Counter(r["draft"] for r in rows.values())),
            "gate": dict(
                Counter(
                    specific.gate(r["independent"]["scores"])
                    for r in rows.values()
                    if "proposal" in r
                )
            ),
            "critic": dict(Counter(r["verdict"] for r in rows.values() if "verdict" in r)),
        },
        "passage_labels": {
            field: dict(Counter(labels[k] for k in rows if field in rows[k]))
            for field in ("draft", "proposal", "verdict", "checked")
        },
        "optional_on_passes": {
            field: {
                name: sum(all(r[field][k] is not None for k in required) for r in passed)
                for name, required in (
                    ("condition", ("condition",)),
                    ("response", ("response",)),
                    ("both", OPTIONAL),
                )
            }
            for field in ("proposal", "checked")
        },
        "audit": {
            name: summarize([m["key"] for m in mapping if m["group"] == name], votes, labels, rows)
            for name in audit["counts"]
        },
        "pooled_agreement": agreement(votes, votes),
    }


if __name__ == "__main__":
    result = public_json(build())
    same_or_new(AUDITS / "operational-results.json", result)
    print("Verified confirmation claim report", digest(result))
