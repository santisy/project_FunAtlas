"""Draw, grade and publicly re-score the unseen single-screen production cohorts."""

import argparse
import re
from collections import Counter
from pathlib import Path

from funatlas.studio.sources import Source, Span
from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode

from . import audit_table, cohort_expenses, expansion, news_draw, public_audit, single_screen
from .cards import Card
from .claim_report import AUDITS
from .inventory import resolve
from .queue import file_hash
from .reading import CODES
from .receipts import canonical, digest
from .restore import ROOT
from .run import save

HEAD = ("id", "group", "origin", "genre", "language", "outcome", "mode", "topic", "card", "entry")
VOTE = ("id", *public_audit.HEAD[-6:])
MINIMUM = 160


def paths(wave):
    check(wave in single_screen.WAVES, "Unsupported panel")
    return tuple(
        AUDITS / f"primary-{wave}-{name}"
        for name in ("proposals.tsv", "packets.json", "votes.tsv", "audit.json")
    )


def cost(wave):
    return cohort_expenses.OUTPUT / f"primary-{wave}.json"


def mask(wave, key):
    return digest(f"FunAtlas/audit/{wave}/blind/{key}".encode())[:16]


def seal(key, app, source, span, language, pool, card, hashes):
    """Commit to the complete source and location, five requests, and every candidate field."""
    return digest(canonical([key, app, source, span, language, pool, card, hashes]))


def attribute(wave, ref, result):
    uid = mask(wave, ref["item"])
    approved = result["outcome"] == "supported"
    card = Card.model_validate(result["proposal"]).model_dump()
    check(card == result["proposal"] and len(card["topics"]) == 1, "Changed proposal")
    checksum = digest(canonical(card))
    token = "-"
    if approved:
        details = resolve(ref)
        token = seal(
            ref["item"],
            ref["app"],
            Source.model_validate(details["source"]).model_dump(mode="json"),
            Span.model_validate(details["span"]).model_dump(mode="json"),
            ref["language"],
            ref["pool"],
            checksum,
            single_screen.digests(result),
        )
    return [
        uid,
        "passed" if approved else "held",
        ref["pool"],
        ref["genre"],
        ref["language"],
        result["outcome"],
        card["mode"],
        card["topics"][0],
        checksum,
        token,
    ]


def selection(wave, rows):
    """Sample independently of extraction order, scores, game and retrieval quality."""

    def rank(label, keys):
        return sorted(
            keys, key=lambda uid: (digest(f"FunAtlas/primary/{wave}/{label}/{uid}".encode()), uid)
        )

    included = []
    for label, n in (("passed", 400), ("held", 80)):
        included.extend(rank(label, [k for k, v in rows.items() if v["group"] == label])[:n])
    order = rank("shuffle", included)
    count = (len(order) + 239) // 240
    return {f"primary-{wave}-{i + 1}": order[i::count] for i in range(count)}


def packets(wave, pairs):
    entries = {}
    rows = []
    for ref, r in pairs:
        single_screen.validate(ref, r, "priority")
        if "proposal" not in r:
            check("checked" not in r, "No draft")
            continue
        cols = attribute(wave, ref, r)
        uid = cols[0]
        check(uid not in entries, "Repeated masked item")
        entries[uid] = (ref, r)
        rows.append("\t".join(cols))
    body = ("\n".join(["\t".join(HEAD), *sorted(rows)]) + "\n").encode("ascii")
    table = public_audit.parse_table(body, HEAD)
    groups = selection(wave, table)
    output = {}
    for packet, keys in groups.items():
        output[packet] = [
            dict(id=k, passage=resolve(entries[k][0])["passage"], **entries[k][1]["proposal"])
            for k in keys
        ]
    return body, output


def draw(wave, pairs, *, write=False):
    full, records = packets(wave, pairs)
    table, maskfile, _, _ = paths(wave)
    exports = {}
    for name, packet in records.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        check(write or path.exists(), "Missing original reading packet")
        save(path, packet)
        exports[name] = dict(packet=file_hash(path), count=len(packet))
    proof = dict(
        replay=file_hash(cost(wave)),
        proposals=digest(full),
        method=file_hash(Path(__file__)),
        protocol=single_screen.method(),
        packets=exports,
    )
    raw = canonical(proof) + b"\n"
    if write:
        same_or_new(table, full)
        same_or_new(maskfile, raw)
    check(maskfile.read_bytes() == raw and table.read_bytes() == full, "Changed masked sample")
    print(wave, exports)
    return records


def score(wave, entries, votes):
    """A negative grade can only remove a candidate. It can never be replaced by an ungraded note."""
    panels = selection(wave, entries)
    check(
        votes.keys() == {uid for group in panels.values() for uid in group},
        "Unpaired claims or vote drift",
    )
    groups = {}
    for label in ("passed", "held"):
        members = [uid for uid in votes if entries[uid]["group"] == label]
        if members:
            groups[label] = audit_table.by_group(members, votes)
    check("passed" in groups, "Empty acceptance sample")
    full = groups["passed"]["all_three"]
    qualified = full["n"] >= MINIMUM and audit_table.test_rule(groups["passed"])
    potential = sum(r["group"] == "passed" for r in entries.values())
    direct = full["both_yes"]
    automatic = potential - full["n"] if qualified else 0
    return dict(
        groups=groups,
        qualified=qualified,
        potential=potential,
        paired=direct,
        unsampled=automatic,
        withheld=potential - direct - automatic,
    )


def population(wave, rows, receipt):
    from . import single_replay

    manifest = expansion.PUBLIC / f"{wave}.json"
    cfg = decode(manifest.read_bytes())
    check(
        receipt["ready"] is True
        and receipt["schema"] == single_replay.VERSION
        and receipt["workflow_sha256"] == file_hash(Path(single_replay.__file__))
        and receipt["protocol"] == single_screen.method()
        and receipt["wave"] == wave
        and receipt["manifest"] == file_hash(manifest)
        and set(receipt["by_kind"]) == set(single_screen.ROUTES),
        "Different execution",
    )
    files = set()
    for kind, group in receipt["by_kind"].items():
        size = cfg["groups"][kind]["count"]
        check(
            group["ready"] is True
            and group["rows"] == size == sum(group["outcomes"].values())
            and group["proposed"] <= size,
            "Incomplete release range",
        )
        files.update(
            f"{kind}/result-{i:05d}.jsonl"
            for i in range((size + expansion.WIDTH - 1) // expansion.WIDTH)
        )
    check(
        set(receipt["files"]) == files
        and all(re.fullmatch("[0-9a-f]{64}", d) for d in receipt["files"].values()),
        "Incorrect block seals",
    )
    primary = receipt["by_kind"]["priority"]
    counts = Counter(r["outcome"] for r in rows.values())
    check(
        len(rows) == primary["proposed"]
        and counts["supported"] == primary["outcomes"]["supported"]
        and not counts - Counter(primary["outcomes"]),
        "Wrong proposal counts",
    )
    for uid, row in rows.items():
        passed = row["outcome"] == "supported"
        check(
            re.fullmatch("[0-9a-f]{16}", uid)
            and row["id"] == uid
            and row["group"] == ("passed" if passed else "held")
            and row["origin"] in expansion.SEGMENTS[wave]
            and row["genre"] in cfg["groups"]["priority"]["cohorts"]
            and row["language"] in cfg["groups"]["priority"]["languages"]
            and row["mode"] in ("played", "rule", "opinion", "wish")
            and row["topic"] in CODES
            and re.fullmatch("[0-9a-f]{64}", row["card"])
            and (re.fullmatch("[0-9a-f]{64}", row["entry"]) if passed else row["entry"] == "-"),
            "Invalid masked proposal",
        )


def calculate(wave, raw, hashes):
    source, draw_path, _, _ = paths(wave)
    info = decode(draw_path.read_bytes())
    rows = public_audit.table(source, info["proposals"], HEAD)
    population(wave, rows, decode(cost(wave).read_bytes()))
    groups = selection(wave, rows)
    check(
        info["replay"] == file_hash(cost(wave))
        and info["method"] == file_hash(Path(__file__))
        and info["protocol"] == single_screen.method()
        and {n: v["count"] for n, v in info["packets"].items()}
        == {n: len(v) for n, v in groups.items()}
        and set(hashes) == {f"{n}-{p}" for n in groups for p in ("a", "b")}
        and all(
            re.fullmatch("[0-9a-f]{64}", x)
            for x in [*hashes.values(), *[p["packet"] for p in info["packets"].values()]]
        ),
        "Missing study, votes or packet",
    )
    votes = {k: public_audit.score_pair(r) for k, r in public_audit.parse_table(raw, VOTE).items()}
    result = score(wave, rows, votes)
    result.update(draw=file_hash(draw_path), readers=hashes, ratings=digest(raw))
    return result, {k: v for k, v in rows.items() if v["group"] == "passed"}, votes


def public(wave):
    _, _, table, results = paths(wave)
    proof = results.read_bytes()
    report, rows, votes = calculate(wave, table.read_bytes(), decode(proof)["readers"])
    check(proof == canonical(report) + b"\n", "Different masked review findings")
    return report, rows, votes


def grade(wave, packets, *, write=False):
    grades, hashes = news_draw.readings(packets)
    lines = ["\t".join(VOTE)]
    for uid, pair in sorted(grades.items()):
        lines.append("\t".join([uid, *[str(i) for v in pair for i in v[:3]]]))
    body = ("\n".join(lines) + "\n").encode("ascii")
    report = calculate(wave, body, hashes)
    _, _, table, summary = paths(wave)
    if write:
        same_or_new(table, body)
        same_or_new(summary, canonical(report[0]) + b"\n")
    check(public(wave) == report, "Different private and public readings")
    print(wave, report[0]["qualified"], report[0]["paired"], report[0]["unsampled"])
    return report


def run(wave, *, write=False, packet=False):
    from . import single_replay

    pairs, report = single_replay.run(wave, write=write)
    check(
        report["ready"] is True
        and cost(wave).is_file()
        and cost(wave).read_bytes() == canonical(report) + b"\n",
        "Unsettled or unsealed wave",
    )

    samples = draw(wave, pairs["priority"], write=write)
    if not packet:
        return pairs["priority"], grade(wave, samples, write=write)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=single_screen.WAVES)
    cli.add_argument("--packet", action="store_true")
    cli.add_argument("--write", action="store_true")
    run(**vars(cli.parse_args()))
