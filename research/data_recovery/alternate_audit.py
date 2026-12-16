"""Read every eligible alternate window twice. No extrapolation from an audit sample."""

import argparse
import re
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check

from . import index_report, public_audit, review_census, single_audit, single_screen, single_stage
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest

WAVE = "alternate"


def paths(wave):
    check(wave == WAVE, "Unexpected alternate review set")
    return tuple(
        AUDITS / f"alternate-{suffix}"
        for suffix in ("proposals.tsv", "packets.json", "votes.tsv", "audit.json")
    )


def complete(rows, results):
    counts = results["priority"]
    outcomes = Counter(r["outcome"] for _, r, _ in rows)
    check(
        results["ready"] is True
        and results["rows"] == sum(results["routes"].values())
        and len(rows) == results["routes"]["prioritize"] == counts["rows"]
        and counts["outcomes"] == dict(outcomes)
        and len({r["item"] for r, _, _ in rows}) == len(rows),
        "Incomplete alternate replay",
    )
    selected, cases, lines = [], {}, []
    for ref, result, source in rows:
        single_screen.validate(ref, result, "priority")
        if result["outcome"] != "supported":
            continue
        item, _, values = single_stage.convert(WAVE, ref, result, True, source)
        uid = single_audit.mask(WAVE, item.note.key)
        check(uid not in cases and ref["pool"] == WAVE, "Repeated or unexpected alternate record")
        card = result["checked"]
        checksum = digest(canonical(card))
        token = single_audit.seal(
            item.note.key,
            item.app,
            item.source.model_dump(mode="json"),
            item.note.span.model_dump(mode="json"),
            item.source.language,
            WAVE,
            checksum,
            list(values[6:]),
        )
        lines.append(
            "\t".join(
                [
                    uid,
                    "passed",
                    WAVE,
                    ref["genre"],
                    item.source.language,
                    "supported",
                    card["mode"],
                    card["topics"][0],
                    checksum,
                    token,
                ]
            )
        )
        cases[uid] = dict(id=uid, passage=source["passage"], **card)
        selected.append((ref, result, source))
    check(cases and len(cases) == outcomes["supported"], "Missing or empty direct review")
    raw = ("\n".join(["\t".join(single_audit.HEAD), *sorted(lines)]) + "\n").encode("ascii")
    return selected, cases, raw


def proof(body, exports):
    from . import alternate_pass

    return dict(
        replay=file_hash(alternate_pass.OUTPUT),
        method=file_hash(Path(__file__)),
        census=file_hash(Path(review_census.__file__)),
        proposals=digest(body),
        packets=exports,
    )


def public(wave):
    from . import alternate_pass

    table, draw, ratings, summary = paths(wave)
    packet = index_report.read_json(draw)
    rows = public_audit.table(table, packet["proposals"], single_audit.HEAD)
    report = index_report.read_json(alternate_pass.OUTPUT)
    exports = packet["packets"]
    panels = review_census.groups(WAVE, rows)
    check(
        packet == proof(table.read_bytes(), exports)
        and report["ready"] is True
        and len(rows) == report["priority"]["outcomes"]["supported"] > 0
        and all(
            re.fullmatch("[a-f0-9]{16}", uid)
            and r["origin"] == WAVE
            and r["group"] == "passed"
            and r["outcome"] == "supported"
            and all(re.fullmatch("[a-f0-9]{64}", r[k]) for k in ("card", "entry"))
            for uid, r in rows.items()
        )
        and exports.keys() == panels.keys()
        and all(
            exports[n]["count"] == len(ids) and re.fullmatch("[a-f0-9]{64}", exports[n]["packet"])
            for n, ids in panels.items()
        ),
        "Missing or inconsistent alternate audit population",
    )
    result = index_report.read_json(summary)
    scores = public_audit.table(ratings, result["ratings"], single_audit.VOTE)
    votes = {uid: public_audit.score_pair(r) for uid, r in scores.items()}
    check(
        result == review_census.report(WAVE, rows, votes, result["readers"], draw=draw),
        "Altered individual audit",
    )
    return result, rows, votes


def run(wave, *, packets=False, write=False):
    from . import alternate_pass

    table, draw, ratings, summary = paths(wave)
    rows, results = alternate_pass.replay()
    selected, cases, body = complete(rows, results)
    if packets and write:
        AUDITS.mkdir(parents=True, exist_ok=True)
    panels = review_census.groups(WAVE, cases)
    packet, exports = review_census.prepare(panels, cases, write=packets and write)
    review_census.freeze(table, body, packets and write)
    review_census.freeze(draw, canonical(proof(body, exports)) + b"\n", packets and write)
    if packets:
        print(wave, exports)
        return
    raw, votes, readers = review_census.grade(packet)
    audit = review_census.report(wave, cases, votes, readers, draw=draw)
    review_census.freeze(ratings, raw, write)
    review_census.freeze(summary, canonical(audit) + b"\n", write)
    result, _, verified = public(wave)
    check(result == audit and votes == verified, "Different private and public readings")
    print(wave, audit["counts"])
    return selected, audit["counts"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--packets", action="store_true")
    cli.add_argument("--write", action="store_true")
    run(WAVE, **vars(cli.parse_args()))
