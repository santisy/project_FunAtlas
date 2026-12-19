"""Manually sample newer Steam material, stage a reviewable delta and approve its exact digest."""

import argparse
import os
import re
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.design_model import DesignModel
from funatlas.studio.fieldwork import Observation, expanded_pack
from funatlas.studio.updates import (
    Delta,
    State,
    Window,
    apply,
    approve,
    decode,
    digest,
    encode,
    load,
)

from .field.admission import PASS, batches, examine
from .field.admission_study import verify
from .field.assessment import assess
from .field.capture import FIRST_PAGES, collect, complete, write
from .field.challenge import validate
from .field.precision_study import verify as precision_policy
from .field.qualified import qualify
from .field.refine import project, review
from .field.release import Registry
from .field.replay import Candidate, read
from .field.run import decision, partition
from .field.selection import groups, spread


def snapshot(base=None):
    parent = os.environ.get("FUNATLAS_UPDATE")
    return load(base or expanded_pack(), Path(parent) if parent else None)


def capture(state: State, folder: Path, apps: list[int], until: int | None, pause: float) -> None:
    if not apps or len(set(apps)) != len(apps) or not set(apps) <= state.pack.catalog.keys():
        raise ValueError("Choose distinct, known applications")
    marker = folder / "scope.json"
    if marker.exists():
        old = read(marker)
        if old["apps"] != apps or (until is not None and old["until"] != until):
            raise ValueError("Choose a fresh folder for a different scope or time window")
        until = old["until"]
    through = int(datetime.now(UTC).timestamp()) if until is None else until
    if type(through) is not int or through > datetime.now(UTC).timestamp() or through <= 0:
        raise ValueError("Use a valid UTC cutoff in the past")
    if all(
        through <= state.cutoff(app, channel).timestamp()
        for app in apps
        for channel in ("review", "announcement")
    ):
        raise ValueError("All selected streams have already reached this cutoff")
    if not marker.exists():
        write(marker, {"apps": apps, "until": through})
    collect(folder / "steam", apps, until=through, recent=True, pause=pause)
    if any(not complete(folder / "steam" / str(a)) for a in apps):
        raise RuntimeError("Capture incomplete. Resume with the identical scope.")


def fresh(state, app, folder, until):
    """A small recent-page sample, deliberately excluding edits and earlier publications."""
    if app not in state.pack.catalog:
        raise ValueError("Unknown game")
    root = folder / str(app)
    if not complete(root) or not (root / "recent.json").is_file():
        raise ValueError("Run capture for all selected applications first")
    if read(root / "recent.json") != {"app": app, "until": until}:
        raise ValueError("Capture marker does not match the staged scope")
    for stream in FIRST_PAGES:
        page = read(root / (stream + ".json"))
        if (page["app"], page["stream"], page["until"]) != (app, stream, until):
            raise ValueError("Staged pages belong to different cutoffs")
    options, counts = groups(app, state.pack, folder)
    recent = defaultdict(list)
    for name, items in options.items():
        for fragment in items:
            src = fragment.source
            if not state.cutoff(app, src.channel).timestamp() < (src.created or 0) <= until:
                continue
            if src.channel == "review" and src.updated != src.created:
                continue
            if src.fetched.timestamp() < until:
                raise ValueError("Future capture boundary")
            recent[name].append(fragment)
    return spread(recent, depth=True), counts


def annotate(fragments, app, folder, meter, policy, *, appraisals=None):
    """All gates run in their own contexts. A claim cannot be admitted by one vote."""
    proposed = []
    calls = []
    for section in partition(fragments):
        result = decision(section, folder / "receipts", meter)
        calls.extend(result["calls"])
        for f, record in zip(section, result["decisions"], strict=True):
            if record["decision"] == "pass":
                fields = record["proposal"]
                row = Observation(
                    app=app,
                    source=f.source,
                    note=fields["note"],
                    transition=fields.get("transition"),
                    sample=f.stratum,
                )
                if row.note.key != f.key or row.note.span != f.span:
                    raise ValueError("Mismatched refresh extraction")
                proposed.append(Candidate(f, row))
    aligned = assess(proposed, folder, meter)
    challenged = validate(proposed, aligned, folder, meter)
    verified = review(proposed, challenged, folder, meter)
    calls.extend(aligned["calls"] + challenged["calls"])
    calls.extend(next(iter(d.values())) for d in verified["calls"])
    by_key = {c.fragment.key: c for c in proposed}
    groups_by_role = defaultdict(list)
    for record in verified["decisions"]:
        candidate = project(by_key[record["key"]], record)
        if candidate:
            if appraisals is not None:
                appraisals[record["key"]] = (
                    record["index"]["status"] == "stance",
                    record["fields"]["status"] == "no-appraisal",
                )
            groups_by_role[candidate.row.source.channel].append(candidate)
    passed = []
    for group in groups_by_role.values():
        group.sort(key=lambda c: c.fragment.key)
        admitted = {c.fragment.key for c in group}
        for method in policy:
            for items in batches(group, method):
                call = examine(items, folder, method, meter)
                calls.append(call)
                for key, code in call["judgments"]:
                    if code != PASS:
                        admitted.discard(key)
        passed.extend(c for c in group if c.fragment.key in admitted)
    return passed, calls


def draft(state, folder, meter=None):
    policy = verify()[0]
    precision = precision_policy()[0]
    if not policy["eligible"] or not precision["eligible"]:
        raise ValueError("No eligible editorial policy")
    scope = read(folder / "scope.json")
    until = scope["until"]
    capture_dir = folder / "steam"
    (folder / "receipts").mkdir(mode=0o700, exist_ok=True)
    registry = Registry(state.pack, set(), until=until)
    stats = Counter()
    checks = []
    for app in scope["apps"]:
        items, counts = fresh(state, app, capture_dir, until)
        stats["sampled"] += counts["received"]
        stats["new_windows"] += len(items)
        passed, calls = annotate(items, app, folder, meter, policy["methods"])
        checks.extend(calls)
        stats["before_precision"] += len(passed)
        qualified = 0
        for c in passed:
            result = qualify(c, precision["methods"], folder, meter)
            checks.extend(step for check in result["checks"] for step in check["calls"])
            if any(check["verdict"] != "pass" for check in result["checks"]):
                stats["precision_rejected"] += 1
                continue
            qualified += 1
            stats[registry.register(c)] += 1
        print(
            "App",
            app,
            "new windows",
            len(items),
            "admitted before deduplication",
            qualified,
            flush=True,
        )
    rows = registry.accepted
    write(
        folder / "accounting.json",
        dict(
            edition=state.pack.revision,
            through=until,
            policy=policy["methods"],
            precision=precision["methods"],
            counts=stats,
            calls=checks,
        ),
    )
    if not rows:
        return None
    streams = sorted({(r.app, r.source.channel) for r in rows})
    windows = [
        Window(
            app=a, channel=c, after=state.cutoff(a, c), through=datetime.fromtimestamp(until, UTC)
        )
        for a, c in streams
    ]
    result = Delta(base=state.base, parent=state.pack.revision, windows=windows, observations=rows)
    apply(state, result)
    return result


def select(delta: Delta, exclude: list[str]) -> Delta:
    """Remove whole observations only. A stream without evidence does not advance."""
    keys = {r.note.key for r in delta.observations}
    skip = set(exclude)
    if len(skip) != len(exclude) or not skip < keys:
        raise ValueError("Exclude distinct proposed keys and retain at least one observation")
    retained = [r for r in delta.observations if r.note.key not in skip]
    streams = {(r.app, r.source.channel) for r in retained}
    return Delta(
        base=delta.base,
        parent=delta.parent,
        windows=[w for w in delta.windows if (w.app, w.channel) in streams],
        observations=retained,
    )


def store(target: Path, delta: Delta) -> None:
    data = encode(delta)
    if target.exists():
        if target.read_bytes() != data:
            raise ValueError("Proposal changed. Choose a fresh staging directory.")
    else:
        with target.open("xb") as fp:
            fp.write(data)


def stage(
    state: State,
    folder: Path,
    meter: DesignModel | None = None,
    *,
    exclude: list[str] | None = None,
) -> None:
    delta = draft(state, folder, meter)
    target = folder / "candidate.json"
    if not delta:
        if target.exists():
            raise ValueError("Earlier proposal no longer reproducible")
        print("No new qualifying observations. The pinned edition is unchanged.")
        return
    store(target, delta)
    if exclude:
        delta = select(delta, exclude)
        apply(state, delta)
        store(folder / f"selection-{digest(delta)}.json", delta)
    for row in delta.observations:
        print(row.app, row.note.key, row.note.statement)
    print("Candidate SHA-256", digest(delta))


def authorize(state: State, folder: Path, directory: Path, expected: str) -> None:
    candidate = decode((folder / "candidate.json").read_bytes())
    if not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("Review the candidate before approving its exact digest")
    selection = folder / f"selection-{expected}.json"
    if digest(candidate) != expected and not selection.is_file():
        raise ValueError("Review the candidate before approving its exact digest")
    rebuilt = draft(state, folder)
    if not rebuilt or encode(rebuilt) != encode(candidate):
        raise ValueError("The candidate differs from the acquisition and receipt replay")
    if digest(rebuilt) != expected:
        subset = decode(selection.read_bytes())
        keep = {r.note.key for r in subset.observations}
        filtered = select(
            rebuilt, [r.note.key for r in rebuilt.observations if r.note.key not in keep]
        )
        if encode(filtered) != encode(subset) or digest(filtered) != expected:
            raise ValueError("Selected observations must exactly match the original proposal")
        candidate = filtered
    print(approve(state, candidate, directory, expected=expected))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", required=True, type=Path)
    commands = p.add_subparsers(dest="command", required=True)
    acquire = commands.add_parser("capture", help="Request recent Steam pages")
    acquire.add_argument("--apps", nargs="+", type=int, required=True)
    acquire.add_argument("--through", type=int, help="Optional UTC epoch seconds")
    acquire.add_argument("--pause", type=float, default=1.0)
    acquire.add_argument("--live", action="store_true", required=True)
    screen = commands.add_parser(
        "stage", help="Create an inactive proposal or replay saved receipts"
    )
    screen.add_argument(
        "--live", action="store_true", help="Allow metered Flash for uncached records"
    )
    screen.add_argument(
        "--exclude", nargs="+", help="Remove named observation keys and inspect a new digest"
    )
    accept = commands.add_parser(
        "approve", help="Verify and copy one reviewed proposal. No automatic activation."
    )
    accept.add_argument("--expected", required=True)
    accept.add_argument("--directory", required=True, type=Path)
    args = p.parse_args()
    os.umask(0o077)
    root = args.private
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
        p.error("Choose an owner-only staging directory")
    state = snapshot()
    if args.command == "capture":
        capture(state, root, args.apps, args.through, args.pause)
    elif args.command == "stage":
        with ExitStack() as resources:
            meter = DesignModel(resources.enter_context(Flash())) if args.live else None
            stage(state, root, meter, exclude=args.exclude)
    else:
        authorize(state, root, args.directory, args.expected)


if __name__ == "__main__":
    main()
