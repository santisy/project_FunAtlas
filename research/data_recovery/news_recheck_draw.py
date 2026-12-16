"""Replay both news contracts offline and freeze identities before the second paired audit."""

import io
import re
from collections import Counter
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path

from funatlas.studio.sources import Span
from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode
from scripts.studio.field.release import SUBJECT
from scripts.studio.field.selection import clean_key

from . import (
    format_audit,
    format_trial,
    news_assessment,
    news_census,
    news_changes,
    news_draw,
    news_edition,
    news_inventory,
    public_audit,
)
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save

PLAN = Path(__file__).with_name("news-recheck-plan.md")
RUBRIC = PLAN.parent / "rubrics/news.md"
FRAME = AUDITS / "news-recheck-frame.tsv"
DRAW = AUDITS / "news-recheck-draw.json"
FIELDS = ("id", "part", "initial", "prior", "claim", "unclear", "binding")
# Study inputs, machine approvals and unanimous prior pairs, fixed by the registration.
COUNTS = {"development": (61, 53, 37), "confirmation": (560, 487, 414)}
SALT = "FunAtlas/news-recheck/v1/"
SHA = re.compile("[0-9a-f]{64}")


def identifier(prior):
    return digest(f"{SALT}blind/{prior}".encode())[:16]


def prior_id(part, key):
    return digest(f"FunAtlas/structure/format-news-{part}/blind/{key}".encode())[:16]


def groups(ids):
    order = sorted(ids, key=lambda uid: (digest(f"{SALT}mix/{uid}".encode()), uid))
    check(order and len(order) == len(set(order)), "Missing or repeated draw member")
    size = (len(order) + 239) // 240
    return {f"news-recheck-{i + 1}": order[i::size] for i in range(size)}


def rows_bytes(records):
    return b"".join(canonical(r) + b"\n" for r in records)


def table(rows):
    lines = ["\t".join(FIELDS)]
    lines.extend("\t".join(rows[uid][k] for k in FIELDS) for uid in sorted(rows))
    return ("\n".join(lines) + "\n").encode("ascii")


def claim_key(statement):
    return digest(clean_key(statement).encode())


def unanimous(pair):
    return len(pair) == 2 and all(v[:3] == (1, 1, 1) for v in pair)


def verify_parents(part):
    """Match the two original masks and exclude every earlier reading, including census controls."""
    tag = format_trial.STUDIES[part][-1]
    name = "format-news-" + part
    paths = format_audit.paths(name)
    summary, initial, _ = news_census.audit(tag)
    registered = decode(paths[0].read_bytes())
    format_audit.public(name)
    prior = public_audit.parse_table(paths[2].read_bytes(), format_audit.HEADER)
    already_read = (
        {k for ids in news_census.groups(initial).values() for k in ids}
        if tag == "confirmation"
        else set()
    )
    ungraded = {
        k: row
        for k, row in initial.items()
        if row["outcome"] == "review-schema"
        and row["proposal"] == "1"
        and row["a_support"] == "-"
        and k not in already_read
    }
    passed = [r for r in prior.values() if r["outcome"] == "supported"]
    check(
        registered["source"] == summary["table"]
        and registered["population"] == len(initial)
        and registered["selected"] == registered["counts"]["eligible"] == len(prior)
        and Counter(r["outcome"] for r in prior.values()) == registered["outcomes"]
        and all(re.fullmatch("[a-f0-9]{16}", k) for k in prior)
        and (len(prior), len(passed), sum(unanimous(public_audit.score_pair(r)) for r in passed))
        == COUNTS[part],
        "Wrong format study population",
    )
    files = (*paths, *news_assessment.paths(tag))
    seals = {f"{tag}-manifest.json": file_hash(news_edition.raw_files(tag)[1])}
    if tag == "confirmation":
        files += (news_census.SAMPLE, news_census.RATINGS, news_census.SUMMARY)
    seals.update({p.name: file_hash(p) for p in files})
    return ungraded, prior, seals


def verify_frame(raw):
    """Every row must match both old studies. Grades never influence order or inclusion."""
    rows = public_audit.parse_table(raw, FIELDS)
    check(table(rows) == raw, "Noncanonical recovery frame")
    parents, approved = {}, {}
    for part in COUNTS:
        initial, prior, seals = verify_parents(part)
        parents.update(seals)
        for key, previous in prior.items():
            uid = identifier(key)
            check(uid in rows, "Missing recovery")
            row = rows[uid]
            check(
                row["part"] == part
                and row["prior"] == key
                and row["initial"] in initial
                and SHA.fullmatch(row["claim"])
                and SHA.fullmatch(row["binding"])
                and row["unclear"] in ("0", "1"),
                "Unbound recovery",
            )
            if previous["outcome"] == "supported":
                approved[uid] = (row, previous, initial[row["initial"]])
    check(
        len(rows)
        == len({r["initial"] for r in rows.values()})
        == len({r["binding"] for r in rows.values()})
        == sum(count[0] for count in COUNTS.values())
        and len(approved) == sum(count[1] for count in COUNTS.values()),
        "Repeated or missing recovery",
    )
    return approved, parents


def manifest(raw, packets):
    approved, parents = verify_frame(raw)
    panels = groups(approved)
    check(
        packets.keys() == panels.keys()
        and all(
            set(p) == {"count", "packet"}
            and type(p["count"]) is int
            and p["count"] == len(panels[name])
            and SHA.fullmatch(p["packet"])
            for name, p in packets.items()
        ),
        "Changed recovery packets",
    )
    return dict(
        plan=file_hash(PLAN),
        rubric=file_hash(RUBRIC),
        workflow=file_hash(Path(__file__)),
        sources=file_hash(Path(news_inventory.__file__)),
        parents=parents,
        frame=digest(raw),
        order=digest(canonical(panels)),
        packets=packets,
    ), approved


def public():
    for path in (FRAME, DRAW):
        check(path.is_file() and path.absolute() == path.resolve(), "Untrusted draw path")
    raw = DRAW.read_bytes()
    result, approved = manifest(FRAME.read_bytes(), decode(raw)["packets"])
    check(raw == canonical(result) + b"\n", "Recovery draw changed")
    return approved


def verified_study(part):
    """Use the original private replay, with no provider client, and suppress its progress logs."""
    name = "format-news-" + part
    with redirect_stdout(io.StringIO()):
        tasks, records = format_trial.run("news", part, workers=1)
    packets, outcomes = format_audit.assemble(name, "news", tasks, records)
    _, mask, table_path, report = format_audit.paths(name)
    receipts = decode(mask.read_bytes())["packets"]
    check(
        receipts
        == {
            group: dict(count=len(packet), packet=digest(rows_bytes(packet)))
            for group, packet in packets.items()
        },
        "Original format packet drift",
    )
    for group, receipt in receipts.items():
        path = ROOT / "audit" / group / "packet.jsonl"
        news_inventory._private(path)
        check(file_hash(path) == receipt["packet"], "Changed prior packet")
    votes, hashes = news_draw.readings(packets)
    check(
        hashes == decode(report.read_bytes())["readers"]
        and table_path.read_bytes() == format_audit.encode(outcomes, votes),
        "Prior readings changed",
    )
    return tasks, records


def verify_input(row, fragment, old, result):
    raw = fragment.text.encode()
    cues = [Span.model_validate(c) for c in result["proof"]]
    check(
        row["key"] == old["key"] == result["key"] == fragment.key
        and row["passage"] == fragment.text
        and row["sample"] == fragment.stratum == "patch"
        and row["title"] == fragment.game
        and row["when"]
        == f"Announcement {datetime.fromtimestamp(fragment.source.created, UTC).date()}"
        and row["source"] == fragment.source.model_dump(mode="json")
        and row["span"] == fragment.span.model_dump()
        and fragment.span.sha256 == digest(raw)
        and fragment.span.end - fragment.span.start == len(raw)
        and fragment.source.language == "unknown"
        and row["prior"] is None
        and old["outcome"] == "review-schema"
        and old["grades"] == {}
        and "hold" not in old
        and "hold" not in result
        and all(old[k] == result[k] for k in ("screen", "route", "request", "proposal", "proof"))
        and old["final_request"] == result["original"]
        and len({result[k] for k in ("screen", "request", "original", "final_request")}) == 4
        and len(cues) == len({span.sha256 for span in cues}) == 2
        and all(span.check(raw) for span in cues),
        "Source, proposal or request changed",
    )


def prepare():
    queue = {r["key"]: r for r in news_inventory.candidates()}
    rows, cards, records = {}, {}, {}
    for part in COUNTS:
        tag = format_trial.STUDIES[part][-1]
        tasks, repairs = verified_study(part)
        _, previous, _ = verify_parents(part)
        for (fragment, old), result in zip(tasks, repairs, strict=True):
            key = fragment.key
            row = queue[key]
            verify_input(row, fragment, old, result)
            prior = prior_id(part, key)
            uid = identifier(prior)
            check(
                uid not in rows and previous[prior]["outcome"] == result["outcome"],
                "Repeated or inconsistent recovery",
            )
            proposal = result["proposal"]
            phrase = proposal["statement"]
            if result["outcome"] == "supported":
                event = news_changes.observation(row, fragment, result)
                receipt = {
                    k: result[k]
                    for k in ("proof", "screen", "request", "original", "final_request")
                }
                receipt.update(
                    id=uid,
                    capture=row["locator"]["page_sha256"],
                    first_result=digest(canonical(old)),
                    repair_result=digest(canonical(result)),
                    evidence=event.model_dump(mode="json"),
                )
                cards[uid] = dict(id=uid, passage=fragment.text, proposal=proposal)
                records[uid] = receipt
                binding = digest(canonical([receipt, previous[prior]]))
            else:
                binding = digest(canonical([row, old, result, previous[prior]]))
            rows[uid] = dict(
                id=uid,
                part=part,
                initial=news_draw.identifier(tag, key),
                prior=prior,
                claim=claim_key(phrase),
                unclear=str(int(bool(SUBJECT.match(phrase)))),
                binding=binding,
            )
    panels = {k: [cards[uid] for uid in ids] for k, ids in groups(cards).items()}
    return table(rows), panels, records


def draw(*, write=False):
    raw, panels, records = prepare()
    packets = {
        name: dict(count=len(packet), packet=digest(rows_bytes(packet)))
        for name, packet in panels.items()
    }
    seal, approved = manifest(raw, packets)
    check(records.keys() == approved.keys(), "Wrong approved population")
    for name, packet in panels.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        check(path.resolve() == path.absolute(), "Unexpected packet path")
        if write:
            save(path, packet)
        news_inventory._private(path)
        check(file_hash(path) == packets[name]["packet"], "Recovery packet drift")
    if write:
        same_or_new(FRAME, raw)
        same_or_new(DRAW, canonical(seal) + b"\n")
    check(
        FRAME.read_bytes() == raw
        and DRAW.read_bytes() == canonical(seal) + b"\n"
        and public() == approved,
        "Recovery derivation changed",
    )
    return panels, records
