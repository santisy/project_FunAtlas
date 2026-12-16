"""Filter the private replay through the registered admission policy, preserving every outcome."""

import argparse
import csv
import os
import shutil
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from itertools import batched, groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.flash import MODEL, Completion, Flash
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.fieldwork import Edition, Observation, expanded_pack
from funatlas.studio.pack import rows

from .admission import DIMENSIONS, PASS, batches, examine
from .admission_study import verify
from .annotation import compact
from .audit import PUBLIC, lines, require, tsv
from .provider import FieldModel
from .replay import Candidate, read
from .selection import FORMATTING, Fragment, forum_posts


def recover(source, steam: Path, extra: Path | None, forum: Path, genres, titles):
    """Resolve original UTF-8 spans while keeping at most one game's pages in memory."""
    discussion = {
        (a, p["sha256"]): p["text"] for a, items in forum_posts(forum).items() for p in items
    }
    for app, local in groupby(source, key=lambda o: o.app):
        genre = genres.get(app, "deckbuilder")
        folder = steam if genre == "deckbuilder" else extra
        pages = {}
        for observation in local:
            n, s = observation.note, observation.source
            if s.discussion:
                body = discussion[app, s.sha256]
            else:
                if not folder:
                    raise ValueError("Missing private capture")
                name = observation.sample
                if "-recent-" in name:
                    name = name.rsplit("-", 1)[0]
                if name not in pages:
                    page = read(folder / str(app) / (name + ".json"))
                    require((page["app"], page["stream"]) == (app, name), "Wrong source page")
                    pages[name] = {r["sha256"]: r["text"] for r in page["records"]}
                body = pages[name][s.sha256]
            raw = body.encode()
            if not s.resolves(raw) or not n.span.check(raw):
                raise ValueError("Private source changed")
            excerpt = raw[n.span.start : n.span.end].decode()
            if observation.transition:
                excerpt = FORMATTING.sub("", excerpt)
            f = Fragment(s, n.span, excerpt, observation.sample, 0, titles[app].title, genre=genre)
            yield Candidate(f, observation)


def groups(base: Path, steam: Path, extra: Path | None, forum: Path, policy: list[str]):
    pack = expanded_pack(base)
    source = rows(base / "observations.jsonl", Observation)
    data = recover(source, steam, extra, forum, pack.genres, pack.catalog)
    # Group within each game so arrivals elsewhere cannot change an existing prompt.
    for _, local in groupby(data, key=lambda c: c.row.app):
        roles = defaultdict(list)
        for candidate in local:
            roles[candidate.row.source.channel].append(candidate)
        for mode in policy:
            for group in roles.values():
                for items in batches(group, mode):
                    yield mode, items


def disposition(root: Path, *, publication: bool):
    """Later source audits have independent sampling and are never model training input."""
    if not publication:
        return set()
    excluded = set()
    for name in ("admission-validation.tsv", "casual-validation.tsv"):
        for r in tsv(root / name):
            require(r["decision"] in ("pass", "hold"), "Unknown final editorial decision")
            if r["decision"] == "hold":
                require(
                    r["reason"].strip() and r["key"] not in excluded,
                    "Missing reason or repeated audit",
                )
                excluded.add(r["key"])
    return excluded


def apply(base: Path, out: Path, records: dict, excluded: set[str]):
    changes = {}
    seen = set()
    published = []
    for row in rows(base / "observations.jsonl", Observation):
        k = row.note.key
        seen.add(k)
        if any(status != PASS for status in records[k].values()):
            changes[k] = "admission"
        elif k in excluded:
            changes[k] = "editorial"
        else:
            published.append(row)
    require(
        seen == records.keys() and all(changes.get(k) == "editorial" for k in excluded),
        "Unmatched, missing or previously removed admission key",
    )
    return export_decisions(base, out, changes, published)


def export_decisions(base: Path, out: Path, changes: dict, published: list[Observation]):
    """Advance the release ledger without changing the wording of any selected observation."""
    with (out / "decisions.tsv").open("w", newline="") as f:
        stream = csv.reader((base / "decisions.tsv").read_text().splitlines(), delimiter="\t")
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(next(stream))
        for record in stream:
            if record[2] in changes:
                require(record[6] == "published", "Unexpected admission input")
                record[6] = changes[record[2]]
            writer.writerow(record)
    target = out / "observations.jsonl"
    target.write_text("".join(r.model_dump_json(exclude_none=True) + "\n" for r in published))
    metadata = Edition.model_validate_json((base / "manifest.json").read_bytes())
    require(not metadata.views, "Pair opinions only after the admission and editorial checks")
    for name in (
        "receipts.jsonl",
        "sampling.jsonl",
        "refinement.jsonl",
        "catalog.jsonl",
        "taxonomy.json",
        "rules.jsonl",
        "admission.jsonl",
        "precision.jsonl",
    ):
        if (base / name).exists():
            shutil.copyfile(base / name, out / name)
    revised = metadata.model_copy(
        update={
            "count": len(published) + metadata.rules,
            "observations_sha256": sha256(target.read_bytes()).hexdigest(),
        }
    )
    (out / "manifest.json").write_text(revised.model_dump_json(indent=2) + "\n")
    expanded_pack(out)
    return dict(Counter(changes.values()), published=len(published))


def verify_calls(path: Path, policy: list[str]):
    records = defaultdict(dict)
    charges = {}
    for call in lines(path):
        mode = call["mode"]
        c = Completion.model_validate({**call, "content": ""})
        require(
            mode in policy and c.model == MODEL and c.fingerprint == FINGERPRINT,
            "Unregistered editorial model",
        )
        require(
            c.input_sha256 not in charges and len(call["response_sha256"]) == 64,
            "Repeated editorial receipt",
        )
        charges[c.input_sha256] = c
        for key, label in call["judgments"]:
            require(
                mode not in records[key]
                and label in (*DIMENSIONS, PASS, "invalid", "incomplete", "discrepancy")
                and (c.finish == "stop") == (label != "incomplete"),
                "Invalid or repeated decision",
            )
            records[key][mode] = label
    require(all(list(r) == policy for r in records.values()), "Missing independent judgment")
    return dict(records), charges


def execute(args, meter):
    scores = verify()
    require(scores[0]["eligible"], "No policy met the registered retention floor")
    policy = scores[0]["methods"]
    jobs = groups(args.input, args.capture, args.extra, args.forum, policy)

    def run(job):
        mode, batch = job
        return examine(batch, args.private, mode, meter)

    with TemporaryDirectory(dir=args.output.parent) as tmp:
        folder = Path(tmp)
        target = folder / "admission.jsonl"
        count = 0
        with ThreadPoolExecutor(max_workers=args.workers) as pool, target.open("w") as ledger:
            for part in batched(jobs, 250):
                for reply in pool.map(run, part):
                    print(compact(reply), file=ledger)
                count += len(part)
                print(count, "editorial batches", flush=True)
        records, calls = verify_calls(target, policy)
        withheld = disposition(PUBLIC, publication=args.publish)
        outcomes = apply(args.input, folder, records, withheld)
        print(
            "policy",
            policy,
            outcomes,
            "off-peak CNY",
            round(sum(c.usage.cost_cny(peak=False) for c in calls.values()), 4),
            flush=True,
        )
        folder.rename(args.output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, required=True)
    cli.add_argument("--private", type=Path, required=True)
    cli.add_argument("--capture", type=Path, required=True)
    cli.add_argument("--extra", type=Path)
    cli.add_argument("--forum", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--workers", type=int, choices=range(1, 25), default=6)
    cli.add_argument("--live", action="store_true")
    cli.add_argument(
        "--publish", action="store_true", help="Enforce final independent editorial holds"
    )
    args = cli.parse_args()
    os.umask(0o077)
    if args.output.exists():
        cli.error("Choose a new directory for this filtered snapshot")
    with ExitStack() as stack:
        client = FieldModel(stack.enter_context(Flash())) if args.live else None
        execute(args, client)
