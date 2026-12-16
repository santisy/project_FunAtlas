"""Run short, reasoning-enabled entailment checks. A long reply splits into smaller checks."""

import argparse
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import batched
from pathlib import Path

from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.depth import current_pack
from funatlas.studio.design_model import DesignModel

from .assessment import assess
from .capture import digest, write
from .entailment import decisions, prompt
from .replay import Candidate, read, replay
from .selection import forum_posts


def challenge(
    group: tuple[Candidate, ...],
    production: Path,
    meter: DesignModel | None,
) -> tuple[list[dict], list[dict]]:
    body = prompt(list(group), "compact")
    key = request_digest(body)
    location = production / "receipts" / f"{key}.json"
    if location.is_file():
        result = Completion.model_validate_json(location.read_bytes())
    elif meter:
        result = meter.measure("field04-entail", body)
        # Store the public answer field only, never the provider's reasoning.
        if result.finish != "stop":
            result = result.model_copy(update={"content": ""})
        write(location, result.model_dump(mode="json"))
    else:
        raise ValueError("Missing entailment receipt")
    if result.input_sha256 != key or result.fingerprint != FINGERPRINT or result.model != MODEL:
        raise ValueError("Entailment receipt mismatch")
    calls = [
        {
            "response_sha256": digest(result.content),
            **result.model_dump(mode="json", exclude={"content"}),
        }
    ]
    if result.finish == "stop":
        try:
            labels = decisions(result.content, len(group))
        except (TypeError, ValueError):
            labels = ["invalid"] * len(group)
    else:
        labels = ["incomplete"] * len(group)
    if all(s in {"incomplete", "invalid"} for s in labels) and len(group) > 1:
        rows = []
        half = len(group) // 2
        for part in (group[:half], group[half:]):
            smaller, logs = challenge(part, production, meter)
            rows.extend(smaller)
            calls.extend(logs)
        return rows, calls
    return [
        {"key": item.fragment.key, "decision": status, "call": key}
        for item, status in zip(group, labels, strict=True)
    ], calls


def validate(
    proposals: list[Candidate],
    alignment: dict,
    production: Path,
    meter: DesignModel | None,
    pool: ThreadPoolExecutor | None = None,
) -> dict:
    selected = []
    for item, vote in zip(proposals, alignment["decisions"], strict=True):
        if item.fragment.key != vote["key"]:
            raise ValueError("Alignment key mismatch")
        if vote["outcome"] == "ok":
            selected.append(item)

    def check(group):
        return challenge(group, production, meter)

    checks = (map if pool is None else pool.map)(check, batched(selected, 3))
    rows, calls = [], []
    for decisions_, batch in checks:
        rows.extend(decisions_)
        calls.extend(batch)
    return {"decisions": rows, "calls": calls}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--forum", type=Path)
    p.add_argument("--stage", choices=("steam", "supplement", "forum"), default="steam")
    p.add_argument("--apps", type=int, nargs="+")
    p.add_argument("--workers", type=int, choices=range(1, 19), default=8)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    pack = current_pack()
    folder = args.out
    if bool(args.forum) != (args.stage == "forum"):
        p.error("Forum checks require the matching forum input.")
    posts = forum_posts(args.forum) if args.forum else {}
    apps = args.apps or sorted(
        int(f.stem.split("-")[-1]) for f in folder.glob(f"alignment-{args.stage}-*.json")
    )
    if len(set(apps)) != len(apps) or not set(apps) <= pack.catalog.keys():
        p.error("Use unique applications from the catalog.")
    errors = 0
    with ExitStack() as resources:
        meter = DesignModel(resources.enter_context(Flash())) if args.live else None
        pool = resources.enter_context(ThreadPoolExecutor(max_workers=args.workers))
        # A slow final batch for one title should not stall the next title.
        # There is still just one bounded pool sending requests.
        loaders = resources.enter_context(ThreadPoolExecutor(max_workers=min(args.workers, 5)))

        def process(app):
            destination = folder / f"challenge-{args.stage}-{app}.json"
            if destination.is_file() and not args.apps:
                return 0
            sample = replay(
                pack,
                args.capture,
                folder,
                app,
                posts=posts.get(app),
                supplement=args.stage == "supplement",
            )
            alignment = assess(sample.proposed, folder, None)
            if read(folder / f"alignment-{args.stage}-{app}.json") != alignment:
                raise ValueError("Recompute the alignment from current source data first")
            try:
                final = validate(sample.proposed, alignment, folder, meter, pool)
            except RuntimeError as error:
                if "budget" in str(error) or "deployment" in str(error):
                    raise
                print("INCOMPLETE", app, str(error)[:95], flush=True)
                return 1
            write(destination, final)
            print(app, dict(Counter(r["decision"] for r in final["decisions"])), flush=True)
            return 0

        for title_group in batched(apps, 20):
            errors += sum(loaders.map(process, title_group))
            if errors >= 4:
                break
    if errors:
        raise SystemExit(f"Unresolved app checks: {errors}")


if __name__ == "__main__":
    main()
