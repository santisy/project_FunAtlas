"""Acquire or annotate one frozen cross-genre sample. All network access is opt-in."""

import argparse
import os
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from itertools import batched, zip_longest
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.cohorts import assemble
from funatlas.studio.depth import current_pack
from funatlas.studio.design_model import DesignModel
from funatlas.studio.pack import Pack

from .assessment import assess
from .capture import CUTOFF, collect, complete, digest, write
from .challenge import validate
from .provider import FieldModel
from .refine import review
from .replay import read, replay
from .run import decision, partition
from .selection import forum_posts, groups, shortlist, spread


def order(pack: Pack, depth: bool) -> list[int]:
    """Interleave cohorts with deterministic ordering, independent of source outcomes."""
    by_genre = defaultdict(list)
    for app, genre in pack.genres.items():
        if genre != "deckbuilder" and (app in pack.sampled) == depth:
            by_genre[genre].append(app)
    queues = [
        sorted(by_genre[g], key=lambda a: digest(f"atlas04/extra/{a}")) for g in sorted(by_genre)
    ]
    return [a for row in zip_longest(*queues) for a in row if a is not None]


def process(
    app: int,
    pack: Pack,
    capture: Path,
    private: Path,
    meter: DesignModel | None,
    *,
    posts: list[dict] | None = None,
):
    stage = "forum" if posts is not None else "casual"
    strata, counts = groups(app, pack, None if posts is not None else capture, posts=posts)
    depth = app in pack.sampled
    chosen = shortlist(strata) if posts is not None else spread(strata, depth=depth)
    pieces = list(partition(chosen))
    keys = [digest("/".join(f.key for f in piece)) for piece in pieces]
    plan = {
        "app": app,
        **({"per_cell": 9} if posts is not None else {"genre": pack.genres[app], "depth": depth}),
        "counts": counts,
        "eligible": {name: len(items) for name, items in strata.items()},
        "batches": keys,
        "candidates": len(chosen),
    }
    dest = private / f"plan-{stage}-{app}.json"
    if dest.exists() and read(dest) != plan:
        raise ValueError("Use a new edition for a different source or selection policy")
    write(dest, plan)
    for piece, key in zip(pieces, keys, strict=True):
        result = decision(piece, private / "receipts", meter)
        write(private / f"{stage}-{app}-{key}.json", {"app": app, **result})
    sample = replay(pack, capture, private, app, posts=posts)
    alignment = assess(sample.proposed, private, meter)
    write(private / f"alignment-{stage}-{app}.json", alignment)
    final = validate(sample.proposed, alignment, private, meter)
    write(private / f"challenge-{stage}-{app}.json", final)
    refined = review(sample.proposed, final, private, meter)
    write(private / f"refined-{stage}-{app}.json", refined)
    print(
        app,
        pack.genres[app],
        len(chosen),
        len(sample.proposed),
        len(refined["decisions"]),
        flush=True,
    )


def annotate(pack, capture, private, apps, workers, live, *, discussions=None):
    (private / "receipts").mkdir(parents=True, mode=0o700, exist_ok=True)
    stage = "forum" if discussions is not None else "casual"
    pending = [a for a in apps if not (private / f"refined-{stage}-{a}.json").exists()]
    print(len(pending), "pending", flush=True)
    if not pending:
        return
    with ExitStack() as resources:
        meter = FieldModel(resources.enter_context(Flash())) if live else None
        pool = resources.enter_context(ThreadPoolExecutor(max_workers=workers))

        def run(app):
            try:
                posts = discussions[app] if discussions is not None else None
                process(app, pack, capture, private, meter, posts=posts)
            except RuntimeError as exc:
                if "budget" in str(exc) or "deployment" in str(exc):
                    raise
                print("INCOMPLETE", app, type(exc).__name__, str(exc)[:90], flush=True)
                return 1
            return 0

        errors = 0
        for block in batched(pending, workers * 10):
            errors += sum(pool.map(run, block))
            if errors >= 4:
                break
        if errors:
            raise SystemExit(f"Unresolved games: {errors}")


def stream(pack, capture, private, cohorts, workers, pause, meter):
    """One rate-limited Steam client can feed a bounded set of independent Flash jobs."""
    (private / "receipts").mkdir(parents=True, mode=0o700, exist_ok=True)
    pending = set()

    def drain():
        done, _ = wait(pending, return_when=FIRST_COMPLETED)
        for task in done:
            task.result()
        pending.difference_update(done)

    with ThreadPoolExecutor(max_workers=workers) as pool:

        def ready(app):
            if (private / f"refined-casual-{app}.json").is_file():
                return
            if len(pending) >= workers * 2 or any(t.done() for t in pending):
                drain()
            pending.add(pool.submit(process, app, pack, capture, private, meter))

        for apps, depth in cohorts:
            if not apps:
                continue
            collect(
                capture,
                apps,
                until=int(CUTOFF.timestamp()),
                pause=pause,
                adaptive=depth,
                recent=not depth,
                on_complete=ready,
            )
        while pending:
            drain()
    incomplete = [
        app
        for apps, _ in cohorts
        for app in apps
        if not complete(capture / str(app))
        or not (private / f"refined-casual-{app}.json").is_file()
    ]
    if incomplete:
        raise RuntimeError(
            f"Missing captures or receipts for {len(incomplete)} titles, resume this scope"
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, required=True)
    p.add_argument("--screened", type=Path, required=True)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--production", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--acquire", action="store_true", help="Collect Steam pages only")
    mode.add_argument(
        "--stream",
        action="store_true",
        help="Collect and annotate completed games with metered Flash",
    )
    p.add_argument("--live", action="store_true")
    p.add_argument("--pause", type=float, default=1.0)
    p.add_argument("--workers", type=int, default=8, choices=range(1, 25))
    scope = p.add_mutually_exclusive_group()
    scope.add_argument("--depth-only", action="store_true")
    scope.add_argument("--light-only", action="store_true")
    p.add_argument("--apps", nargs="+", type=int)
    mode.add_argument("--available", action="store_true", help="Annotate only completed captures")
    mode.add_argument(
        "--discussions", type=Path, help="Annotate a frozen secondary discussion file only"
    )
    args = p.parse_args()
    os.umask(0o077)
    pack = assemble(current_pack(), args.catalog, args.screened)
    deep = [] if args.light_only else order(pack, True)
    light = [] if args.depth_only else order(pack, False)
    if args.apps:
        wanted = set(args.apps)
        if len(wanted) != len(args.apps) or not wanted <= set(deep + light):
            p.error("Choose distinct applications within the specified sample.")
        deep = [a for a in deep if a in wanted]
        light = [a for a in light if a in wanted]
    if args.stream:
        if not args.live or not args.production:
            p.error("Streaming requires --live and a private --production directory.")
        with Flash() as client:
            stream(
                pack,
                args.capture,
                args.production,
                ((deep, True), (light, False)),
                args.workers,
                args.pause,
                FieldModel(client),
            )
        return
    if args.acquire:
        if not args.live:
            p.error("Set --live explicitly for network requests.")
        for batch, depth in ((deep, True), (light, False)):
            collect(
                args.capture,
                batch,
                until=int(CUTOFF.timestamp()),
                pause=args.pause,
                adaptive=depth,
                recent=not depth,
            )
        return
    if not args.production:
        p.error("Provide a private production folder.")
    if args.discussions:
        discussions = forum_posts(args.discussions)
        eligible = [app for app in deep + light if app in discussions]
        if not eligible or any(
            pack.genres.get(a, "deckbuilder") == "deckbuilder" for a in discussions
        ):
            p.error("Select known discussion titles from the additional catalog.")
        annotate(
            pack,
            args.capture,
            args.production,
            eligible,
            args.workers,
            args.live,
            discussions=discussions,
        )
        return
    ready = [a for a in deep + light if complete(args.capture / str(a))]
    if not args.available and len(ready) != len(deep + light):
        p.error("Missing source pages. Resume acquisition or select --available.")
    annotate(pack, args.capture, args.production, ready, args.workers, args.live)


if __name__ == "__main__":
    main()
