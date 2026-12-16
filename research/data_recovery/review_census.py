"""Read every ungraded approval of a failed review sample, preserving the original audit."""

import re
from pathlib import Path

from research.label_recovery.panel import check, same_or_new

from . import (
    audit_table,
    bulk,
    cohort_expenses,
    index_report,
    news_draw,
    public_audit,
    release_sample,
    single_audit,
    single_screen,
    single_stage,
    supplement,
    work,
)
from .cards import Card
from .claim_report import AUDITS
from .inventory import resolve
from .queue import PARENT, file_hash
from .receipts import canonical, digest
from .run import save

WAVES = ("remainder", *single_screen.WAVES)
PLAN = Path(__file__).with_name("census-plan.md")
BINDINGS = ("id", "entry")


def paths(wave):
    check(wave in WAVES, "Unknown review census")
    return tuple(
        AUDITS / f"census-{wave}-{suffix}"
        for suffix in ("bindings.tsv", "packets.json", "votes.tsv", "audit.json")
    )


def original(wave):
    """Return the original stage digest and all eligible IDs without any previous reading."""
    check(wave in WAVES, "Unknown review census")
    path = supplement.DEST / wave / "manifest.json"
    meta = index_report.read_json(path)
    primary = wave in single_screen.WAVES
    check(
        meta["stage"] == wave
        and meta["format"] == (single_stage.FORMAT if primary else "funatlas-review-stage-1")
        and meta["baseline"] == PARENT
        and meta["admission"] == "sample-only"
        and meta["individual"] is False,
        "Expected the original sample-only stage",
    )
    eligible, votes = (single_stage if primary else bulk).public(wave, meta)
    audit = single_audit.paths(wave)[3] if primary else AUDITS / f"{wave}-results.json"
    check(index_report.read_json(audit)["qualified"] is False, "Expected a failed release sample")
    remaining = {uid: r for uid, r in eligible.items() if uid not in votes}
    check(remaining, "No ungraded approvals")
    return digest(canonical(meta) + b"\n"), remaining


def groups(wave, ids):
    """Deal opaque IDs in reproducible order. The caller chooses the complete population."""
    check(re.fullmatch("[a-z0-9-]+", wave), "Invalid packet label")
    order = sorted(
        ids, key=lambda uid: (digest(f"FunAtlas/review-census/{wave}/{uid}".encode()), uid)
    )
    check(len(order) == len(set(order)), "Repeated reading")
    n = (len(order) + 239) // 240
    return {f"census-{wave}-{i + 1}": order[i::n] for i in range(n)}


def prepare(panels, cases, *, write=False):
    """Save or replay private packets of flattened cards. Return packets and public seals."""
    ids = [uid for panel in panels.values() for uid in panel]
    check(
        len(set(ids)) == len(ids)
        and set(ids) == cases.keys()
        and all(re.fullmatch("[a-z0-9-]+", n) and 0 < len(v) <= 240 for n, v in panels.items())
        and all(
            re.fullmatch("[a-f0-9]{16}", uid)
            and set(case) == {"id", "passage", *Card.model_fields}
            and case["id"] == uid
            for uid, case in cases.items()
        ),
        "Incomplete or unmasked packet",
    )
    packets = {name: [cases[uid] for uid in panel] for name, panel in panels.items()}
    exports = {}
    for name, packet in packets.items():
        path = news_draw.ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(write or path.is_file(), "Missing frozen packet")
        save(path, packet)
        exports[name] = dict(packet=file_hash(path), count=len(packet))
    return packets, exports


def table(votes):
    rows = ["\t".join(single_audit.VOTE)]
    for uid, pair in sorted(votes.items()):
        rows.append("\t".join([uid, *[str(v) for r in pair for v in r[:3]]]))
    return ("\n".join(rows) + "\n").encode("ascii")


def grade(packets):
    """Read a.tsv and b.tsv in packet order. Return masked TSV, all pairs and reader hashes."""
    for name in packets:
        check(re.fullmatch("[a-z0-9-]+", name), "Unsafe packet name")
        for reader in ("a", "b"):
            path = news_draw.ROOT / "audit" / name / f"{reader}.tsv"
            check(
                path.is_file() and path.resolve() == path.absolute() and path.stat().st_nlink == 1,
                "Missing or linked reader",
            )
    votes, hashes = news_draw.readings(packets)
    return table(votes), votes, hashes


def replay(wave):
    """Reproduce the original private sample and approvals offline, without a new draw."""
    if wave in single_screen.WAVES:
        pairs, _ = single_audit.run(wave)
        return pairs
    check(wave == "remainder", "Unknown review census")
    folder = news_draw.ROOT / "audit" / wave
    for name in ("packet.jsonl", "mapping.jsonl", "a.tsv", "b.tsv"):
        path = folder / name
        check(path.is_file() and path.resolve() == path.absolute(), "Missing original review")
    refs, results, checks = release_sample.prepare(wave)
    audit_table.export(wave, refs, results)
    masks, votes, _ = audit_table.validated_votes(wave)
    approved = bulk.candidates(wave, refs, results, checks, masks, votes)
    check(
        bulk.eligibility_table(wave, approved)
        == (supplement.DEST / wave / "eligible.tsv").read_bytes(),
        "Original eligibility changed",
    )
    return [
        (c.ref, dict(c.result, scope=c.scope))
        for c in approved
        if "checked" in c.result and c.votes is None
    ]


def entry(wave, item, row, fingerprint):
    """Use the original receipt order, including classification for remainder only."""
    check(wave in WAVES, "Unknown review census")
    fields = single_screen.STAGES if wave in single_screen.WAVES else supplement.FIELDS[6:]
    receipts = [row[k] for k in fields]
    check(
        ("classification" in row) == (wave == "remainder")
        and len(set(receipts)) == len(fields)
        and all(re.fullmatch("[0-9a-f]{64}", value) for value in receipts),
        "Invalid census receipt layout",
    )
    return single_audit.seal(
        item.note.key,
        item.app,
        item.source.model_dump(mode="json"),
        item.note.span.model_dump(mode="json"),
        item.source.language,
        row["pool"],
        fingerprint,
        receipts,
    )


def verify_entry(wave, item, row, decision, fingerprint):
    check(
        decision["card"] == fingerprint
        and decision["entry"] == entry(wave, item, row, fingerprint),
        "Changed census claim, source or receipts",
    )


def candidates(wave, remaining, pairs):
    """Keep source order for staging and original masks for review and public verification."""
    selected, cases, seals = [], {}, {}
    for ref, result in pairs:
        uid = single_audit.mask(wave, ref["item"])
        if uid not in remaining:
            continue
        check(uid not in cases and ref["route"] == "prioritize", "Repeated ID or control")
        source = resolve(ref)
        if wave in single_screen.WAVES:
            item, _, line = single_stage.convert(wave, ref, result, True, source)
            fields = single_stage.FIELDS
        else:
            c = supplement.Candidate(ref, result, result["scope"], wave, "unsampled", None)
            check(supplement.reviewed(c, individual=False), "Missing original checks")
            item, _, line = supplement.convert(c, source)
            fields = supplement.FIELDS
        row = dict(zip(fields, line, strict=True))
        card = result["checked"]
        decision = remaining[uid]
        fingerprint = digest(canonical(card))
        token = entry(wave, item, row, fingerprint)
        check(
            decision["group"] == "passed"
            and decision["card"] == fingerprint
            and decision.get("entry", token) == token,
            "Changed original candidate",
        )
        selected.append((ref, result, source))
        cases[uid] = dict(id=uid, passage=source["passage"], **card)
        seals[uid] = token
    check(cases.keys() == remaining.keys(), "Missing approvals")
    lines = ["\t".join(BINDINGS), *[f"{uid}\t{seals[uid]}" for uid in sorted(seals)]]
    return selected, cases, ("\n".join(lines) + "\n").encode("ascii")


def proof(wave, original_sha, bindings, exports):
    return dict(
        wave=wave,
        original=original_sha,
        plan=file_hash(PLAN),
        method=file_hash(Path(__file__)),
        bindings=digest(bindings),
        packets=exports,
    )


def report(wave, eligible, votes, readers, *, draw=None):
    """Account for a complete set of paired readings before source and duplicate checks."""
    panels = groups(wave, eligible)
    check(
        votes.keys() == eligible.keys()
        and readers.keys() == {f"{name}-{side}" for name in panels for side in ("a", "b")}
        and all(re.fullmatch("[0-9a-f]{64}", v) for v in readers.values()),
        "Wrong population or missing reader",
    )
    stats = audit_table.by_group(eligible, votes)
    n, paired = len(eligible), stats["all_three"]["both_yes"]
    return dict(
        wave=wave,
        draw=file_hash(draw if draw is not None else paths(wave)[1]),
        readers=readers,
        ratings=digest(table(votes)),
        agreement=stats,
        counts=dict(eligible=n, paired=paired, withheld=n - paired),
    )


def public(wave):
    """Recompute (report, eligible, votes) on original masked IDs, including every negative."""
    bindings, draw, ratings, summary = paths(wave)
    prior, remaining = original(wave)
    packet = index_report.read_json(draw)
    exports = packet["packets"]
    seals = public_audit.table(bindings, packet["bindings"], BINDINGS)
    panels = groups(wave, remaining)
    check(
        packet == proof(wave, prior, bindings.read_bytes(), exports)
        and seals.keys() == remaining.keys()
        and exports.keys() == panels.keys()
        and all(
            exports[n].keys() == {"count", "packet"}
            and type(exports[n]["count"]) is int
            and exports[n]["count"] == len(ids)
            and re.fullmatch("[0-9a-f]{64}", exports[n]["packet"])
            for n, ids in panels.items()
        ),
        "Incorrect census or original stage",
    )
    eligible = {}
    for uid, row in remaining.items():
        token = seals[uid]["entry"]
        check(
            re.fullmatch("[0-9a-f]{64}", token) and row.get("entry", token) == token,
            "Changed candidate binding",
        )
        eligible[uid] = dict(row, entry=token)
    result = index_report.read_json(summary)
    rows = public_audit.table(ratings, result["ratings"], single_audit.VOTE)
    votes = {uid: public_audit.score_pair(row) for uid, row in rows.items()}
    expected = report(wave, eligible, votes, result["readers"])
    check(canonical(result) == canonical(expected), "Changed census report")
    return result, eligible, votes


def freeze(path, raw, write):
    check(not path.is_symlink() and path.resolve() == path.absolute(), "Linked census output")
    if write:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        same_or_new(path, raw)
    check(path.is_file() and path.read_bytes() == raw, "Missing or changed census output")


def run(wave, *, packets=False, write=False):
    """Return all new (ref, result including scope, source) triples and counts before deduplication."""
    bindings, draw, ratings, summary = paths(wave)
    prior, remaining = original(wave)
    selected, cases, raw = candidates(wave, remaining, replay(wave))
    samples, exports = prepare(groups(wave, cases), cases, write=packets and write)
    freeze(bindings, raw, packets and write)
    freeze(draw, canonical(proof(wave, prior, raw, exports)) + b"\n", packets and write)
    if packets:
        print(wave, "packets", len(samples), "approvals", len(selected))
        return
    body, votes, hashes = grade(samples)
    result = report(wave, remaining, votes, hashes)
    freeze(ratings, body, write)
    freeze(summary, canonical(result) + b"\n", write)
    audit, _, paired = public(wave)
    check(result == audit and paired == votes, "Private and public census differ")
    print(wave, result["counts"])
    return selected, result["counts"]


def main(argv=None):
    cli = cohort_expenses.Parser(description=__doc__, allow_abbrev=False)
    cli.add_argument("wave", choices=WAVES)
    cli.add_argument("--packets", action="store_true")
    cli.add_argument("--write", action="store_true")
    try:
        run(**vars(cli.parse_args(argv)))
    except Exception:
        # Provider records, private reader reasons and parser errors can contain source text.
        print("Review census verification failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
