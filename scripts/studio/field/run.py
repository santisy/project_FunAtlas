"""Metered, restartable inference over private inputs. Outputs here are private candidates."""

import argparse
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from funatlas.flash import Completion, Flash, request_digest
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.depth import current_pack
from funatlas.studio.design_model import DesignModel

from .annotation import critique, propose, screen, summarize, verdicts
from .capture import complete, digest, write
from .selection import Fragment, forum_posts, groups, shortlist


def receipts(out: Path, meter: DesignModel | None, stage: str, body: dict) -> Completion:
    key = request_digest(body)
    target = out / f"{key}.json"
    if target.is_file():
        reply = Completion.model_validate_json(target.read_bytes())
    elif meter is None:
        raise ValueError(f"Missing cached {stage} receipt {key}")
    else:
        reply = meter(stage, body)
        write(target, reply.model_dump(mode="json"))
    if (
        reply.input_sha256 != key
        or reply.fingerprint != FINGERPRINT
        or reply.model != body["model"]
        or reply.finish != "stop"
    ):
        raise ValueError(f"Invalid {stage} receipt {key}")
    return reply


def decision(items: list[Fragment], out: Path, meter: DesignModel | None) -> dict:
    logs: list[Completion] = []

    def validated(stage, body, parse):
        for attempt in range(2):
            reply = receipts(out, meter, stage, body)
            logs.append(reply)
            try:
                return parse(reply.content)
            except (ValueError, TypeError, KeyError):
                if attempt:
                    return None
                # Do not repair the response with guessed IDs or a permissive JSON parser.
                body["messages"][0]["content"] += (
                    "\\nThe previous output did not parse. Quote every string including enum values. Return a JSON object with a rows array."
                )

    parsed = validated("field04-extract", propose(items), lambda text: screen(items, text))
    if parsed is None:
        parsed = ({}, dict.fromkeys(range(len(items)), "invalid-envelope"), 0)
    valid, errors, foreign = parsed
    checks = {}
    if valid:
        checks = validated(
            "field04-check", critique(items, valid), lambda text: verdicts(text, valid, len(items))
        )
        if checks is None:
            checks = dict.fromkeys(valid, "invalid-check")
    rows = []
    for i, item in enumerate(items):
        reason = checks.get(i, errors.get(i, "skipped"))
        record = {"key": item.key, "stratum": item.stratum, "decision": reason}
        if reason == "pass":
            record.update(
                proposal=valid[i].model_dump(mode="json", exclude_none=True),
                source=item.source.model_dump(mode="json", exclude_none=True),
            )
        rows.append(record)
    return {
        "decisions": rows,
        "foreign_ids": foreign,
        "calls": [
            {"response_sha256": digest(r.content), **r.model_dump(mode="json", exclude={"content"})}
            for r in logs
        ],
    }


def partition(fragments: list[Fragment]):
    """Keep each batch small enough for a second, blind-to-vote review."""
    ordered = defaultdict(list)
    for item in fragments:
        ordered[item.source.channel].append(item)
    for group in ordered.values():
        for i in range(0, len(group), 8):
            yield group[i : i + 8]


def infer(
    out: Path,
    jobs: list[tuple[int, list[Fragment]]],
    stage: str,
    meter: DesignModel | None,
    workers: int,
):
    def process(job):
        app, items = job
        key = digest("/".join(i.key for i in items))
        target = out / f"{stage}-{app}-{key}.json"
        try:
            record = decision(items, out / "receipts", meter)
        except (ValueError, RuntimeError) as error:
            if "budget" in str(error) or "deployment" in str(error):
                raise
            print("INCOMPLETE", app, key[:10], type(error).__name__, str(error)[:100], flush=True)
            return False
        write(target, {"app": app, **record})
        print(stage, app, items[0].source.channel, summarize(record["decisions"]), flush=True)
        return True

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return sum(not ok for ok in pool.map(process, jobs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--capture", type=Path)
    source.add_argument("--forum", type=Path)
    parser.add_argument(
        "--supplement", action="store_true", help="Process remaining high-signal Steam passages."
    )
    parser.add_argument("--apps", type=int, nargs="+")
    parser.add_argument("--workers", type=int, choices=range(1, 13), default=4)
    parser.add_argument(
        "--live", action="store_true", help="Use metered Flash for missing receipts."
    )
    parser.add_argument("--per-cell", type=int, choices=range(1, 33), default=9)
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out
    (out / "receipts").mkdir(parents=True, exist_ok=True, mode=0o700)
    pack = current_pack()
    forums = forum_posts(args.forum) if args.forum else {}
    if args.forum and args.supplement:
        parser.error("The supplement applies only to Steam.")
    stage = "forum" if args.forum else "supplement" if args.supplement else "steam"
    apps = args.apps or (
        sorted(forums)
        if args.forum
        else sorted(int(d.name) for d in args.capture.iterdir() if complete(d))
    )
    if not apps or len(set(apps)) != len(apps) or not set(apps) <= pack.catalog.keys():
        parser.error("Use unique catalog games with completed input files.")
    jobs = []
    for app in apps:
        strata, counts = groups(app, pack, args.capture, posts=forums.get(app))
        chosen = shortlist(strata, per_cell=args.per_cell, supplement=args.supplement)
        pieces = list(partition(chosen))
        batch_hashes = [digest("/".join(i.key for i in items)) for items in pieces]
        manifest = {
            "app": app,
            "counts": counts,
            "eligible": {k: len(v) for k, v in strata.items()},
            "candidates": len(chosen),
            "batches": batch_hashes,
            "per_cell": args.per_cell,
        }
        write(out / f"plan-{stage}-{app}.json", manifest)
        jobs.extend((app, items) for items in pieces)
    print(
        len(apps),
        "applications",
        len(jobs),
        "batches",
        sum(len(v) for _, v in jobs),
        "candidates",
        flush=True,
    )
    if args.live:
        with Flash() as client:
            errors = infer(out, jobs, stage, DesignModel(client), args.workers)
    else:
        errors = infer(out, jobs, stage, None, args.workers)
    if errors:
        raise SystemExit(f"Unresolved batches: {errors}")


if __name__ == "__main__":
    main()
