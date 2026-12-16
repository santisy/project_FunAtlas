"""Re-index surviving observations from the source alone and check optional annotations."""

import argparse
import os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import replace
from itertools import batched
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.depth import current_pack
from funatlas.studio.design_model import DesignModel

from .anchors import anchors, parse_anchors
from .capture import digest, write
from .precision import lever, parse_index
from .replay import Candidate, read, replay
from .run import receipts
from .selection import forum_posts

ELIGIBLE = {"agree", "stance"}
PUBLISH = {"ok", "no-appraisal"}


def _check(items, private, meter, stage, build, parse):
    name = "field04-" + stage
    response = receipts(private / "receipts", meter, name, build(items))
    log = {
        "response_sha256": digest(response.content),
        **response.model_dump(mode="json", exclude={"content"}),
    }
    try:
        judgments = list(parse(items, response.content))
    except (TypeError, ValueError):
        judgments = [{"status": "invalid"} for _ in items]
    return judgments, log


def review(proposals, final, private, meter, *, indexer=lever, parser=parse_index):
    """Rebuild batches by source role. The independent classifier never sees a proposed annotation."""
    accepted = {d["key"] for d in final["decisions"] if d["decision"] == "yes"}
    groups = defaultdict(list)
    for c in proposals:
        if c.fragment.key in accepted:
            groups[c.fragment.source.channel].append(c)
    calls = []
    records = {}
    for role in groups.values():
        for group in batched(role, 6):
            result, receipt = _check(group, private, meter, "independent", indexer, parser)
            calls.append({"independent": receipt})
            for item, verdict in zip(group, result, strict=True):
                key = item.fragment.key
                records[key] = dict(key=key, index=verdict, independent=receipt["input_sha256"])
        agreed = [c for c in role if records[c.fragment.key]["index"]["status"] in ELIGIBLE]
        for group in batched(agreed, 6):
            result, receipt = _check(group, private, meter, "anchors", anchors, parse_anchors)
            calls.append({"anchors": receipt})
            for item, verdict in zip(group, result, strict=True):
                records[item.fragment.key].update(fields=verdict, anchors=receipt["input_sha256"])
    if records.keys() != accepted:
        raise ValueError("Incomplete independent check")
    return {"calls": calls, "decisions": list(records.values())}


def project(item: Candidate, judgment: dict) -> Candidate | None:
    if judgment["key"] != item.fragment.key:
        raise ValueError("Mismatched source-only annotation")
    index = judgment["index"]
    if index["status"] not in ELIGIBLE:
        return None
    fields = judgment["fields"]
    if fields["status"] not in PUBLISH:
        return None
    note = item.row.note
    if not note.experience:
        if index["status"] != "agree" or fields["status"] != "ok":
            raise ValueError("Invalid patch review")
        return item
    x = note.experience
    stance = x.stance if index["status"] == "agree" and fields["status"] == "ok" else "unassessed"
    if {index["facets"][-1], x.stance} == {"positive", "negative"}:
        return None
    revised = x.model_copy(
        update={
            "stance": stance,
            "condition": fields.get("condition"),
            "response": fields.get("response"),
        }
    )
    row = item.row.model_copy(update={"note": note.model_copy(update={"experience": revised})})
    return replace(item, row=row)


def public_record(judgment):
    """Expose the cue hashes and dispositions, never the private cue or rejected claim."""
    item = judgment.copy()
    if "fields" in item:
        fields = item["fields"].copy()
        for key in ("condition", "response"):
            value = fields.pop(key, None)
            if value:
                fields[key + "_sha256"] = digest(value)
        item["fields"] = fields
    return item


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--forum", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=range(1, 13), default=6)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    folder = args.out
    pack = current_pack()
    posts = forum_posts(args.forum)
    jobs = []
    for name in ("forum", "steam", "supplement"):
        for f in sorted(folder.glob(f"challenge-{name}-*.json")):
            app = int(f.stem.split("-")[-1])
            path = folder / f"refined-{name}-{app}.json"
            if not path.exists():
                jobs.append((name, app, path, f))

    with ExitStack() as resources:
        meter = DesignModel(resources.enter_context(Flash())) if args.live else None
        pool = resources.enter_context(ThreadPoolExecutor(max_workers=args.workers))

        def process(job):
            stage, app, dest, check = job
            final = read(check)
            try:
                if not any(r["decision"] == "yes" for r in final["decisions"]):
                    result = {"calls": [], "decisions": []}
                else:
                    sample = replay(
                        pack,
                        args.capture,
                        folder,
                        app,
                        posts=posts[app] if stage == "forum" else None,
                        supplement=stage == "supplement",
                    )
                    result = review(sample.proposed, final, folder, meter)
            except RuntimeError as exc:
                if "budget" in str(exc) or "deployment" in str(exc):
                    raise
                print("INCOMPLETE", stage, app, str(exc)[:80], flush=True)
                return 1
            write(dest, result)
            totals = Counter(r["index"]["status"] for r in result["decisions"])
            print(stage, app, dict(totals), flush=True)
            return 0

        print(len(jobs), "scheduled", flush=True)
        errors = 0
        for batch in batched(jobs, 60):
            errors += sum(pool.map(process, batch))
            if errors >= 4:
                break
        if errors:
            raise SystemExit(f"Incomplete independent checks: {errors}")


if __name__ == "__main__":
    main()
