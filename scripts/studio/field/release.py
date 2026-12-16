"""Replay privately, reconcile the sample and export paraphrases with content-free audit trails."""

import argparse
import csv
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from itertools import batched
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.studio.cohorts import assemble, export
from funatlas.studio.depth import current_pack
from funatlas.studio.fieldwork import EXPANDED, Edition, Observation, expanded_pack
from funatlas.studio.pack import Pack, rows
from funatlas.studio.sources import Span

from .annotation import compact
from .assessment import assess
from .capture import CUTOFF, complete, digest
from .challenge import validate
from .refine import project, public_record, review
from .replay import Candidate, Replay, read, replay
from .selection import clean_key, forum_posts

HOLDS = Path(__file__).resolve().parents[3] / "eval/v04/field/holds.tsv"
DECISIONS = (
    "app",
    "stage",
    "key",
    "sample",
    "assessment",
    "alignment",
    "outcome",
    "cue_sha256",
    "batch",
    "check",
    "entailment",
    "verifier",
)
SENSITIVE = re.compile(
    r"\b(?:https?|www|email|paypal|contact me|discord|steam id|my name|fuck\w*|shit\w*|"
    r"bullshit|asshole|bitch|faggot|retard\w*|rape|suicid\w*|doxx?ing)\b|[#@<>\[\]{}]|[0-9]{8,}",
    re.I,
)
SUBJECT = re.compile(
    r"^(?:the )?(?:it|its|this|that|these|those|they|their|his|her|effect|ability|card|skill|weapon|item|unit|damage|cost|price)(?:[ ']|$)",
    re.I,
)


def holds(path: Path) -> set[str]:
    records = list(csv.DictReader(path.read_text().splitlines(), delimiter="\t"))
    keys = {r["key"] for r in records}
    if len(keys) != len(records) or not all(r["concern"] and r["reason"] for r in records):
        raise ValueError("Duplicate hold or missing disposition")
    return keys


def publishable(item: Candidate, pack: Pack) -> Observation:
    row = item.row
    n, s = row.note, row.source
    if n.experience:
        x = n.experience.model_copy(update={"review": "model-checked"})
        caveat = n.limit
        release = pack.catalog[row.app].release
        if s.discussion and release and s.created and s.created < release:
            caveat = "This discussion predates the listed Steam release date. It may describe an earlier demo, prototype or Early Access build."
        elif s.discussion and not s.created:
            caveat = "This post has no confirmed publication date. Its game version and relation to the Steam release are unknown."
        n = n.model_copy(update={"experience": x, "limit": caveat})
    return row.model_copy(update={"note": n})


@dataclass
class Registry:
    """Keep one submission per review or post and avoid recycling text across titles."""

    pack: Pack
    hold: set[str]
    spans: dict[str, list[Span]] = field(default_factory=lambda: defaultdict(list))
    fragments: set[str] = field(default_factory=set)
    paragraphs: set[str] = field(default_factory=set)
    statements: set[tuple[int, str]] = field(default_factory=set)
    apps: dict[str, int] = field(default_factory=dict)
    posts: set[str] = field(default_factory=set)
    accepted: list[Observation] = field(default_factory=list)
    seen: set[str] = field(default_factory=set)
    until: int = int(CUTOFF.timestamp())

    def __post_init__(self):
        for n in self.pack.notes.values():
            app = self.pack.apps[n.key]
            self.spans[n.digest].append(n.span)
            self.fragments.add(n.span.sha256)
            self.statements.add((app, clean_key(n.statement)))
            self.apps[n.digest] = app

    def register(self, item: Candidate) -> str:
        row = publishable(item, self.pack)
        n, s, app = row.note, row.source, row.app
        if n.key in self.hold:
            return "held"
        phrases = [n.statement]
        if x := n.experience:
            phrases.extend(t for t in [x.mechanic, x.condition, x.response] if t)
        if any(SENSITIVE.search(text) for text in phrases):
            return "sensitive"
        if n.kind == "change" and SUBJECT.match(n.statement):
            return "unclear-subject"
        if (s.updated or s.created or 0) > self.until:
            return "after-cutoff"
        if s.sha256 in self.apps and self.apps[s.sha256] != app:
            return "different-game"
        prev = self.spans[s.sha256]
        if prev and (
            s.channel != "announcement"
            or any(n.span.start < old.end and old.start < n.span.end for old in prev)
        ):
            return "overlap"
        paragraph = digest(clean_key(item.fragment.text))
        if n.span.sha256 in self.fragments or paragraph in self.paragraphs:
            return "repeated-passage"
        if (app, clean_key(n.statement)) in self.statements:
            return "repeated-claim"
        if s.discussion:
            if s.discussion.url in self.posts:
                return "repeated-post"
            self.posts.add(s.discussion.url)
        self.spans[s.sha256].append(n.span)
        self.fragments.add(n.span.sha256)
        self.statements.add((app, clean_key(n.statement)))
        self.apps[s.sha256] = app
        self.paragraphs.add(paragraph)
        self.accepted.append(row)
        return "published"

    def reconcile(self, stage: str, result: Replay, alignment: dict, final: dict, refinement: dict):
        plan = result.plan
        proposals = {c.fragment.key: c for c in result.proposed}
        aligned = {d["key"]: (i, d) for i, d in enumerate(alignment["decisions"])}
        if list(aligned) != list(proposals) or len(aligned) != len(alignment["decisions"]):
            raise ValueError("Broken alignment")
        challenged = {d["key"]: d for d in final["decisions"]}
        if len(challenged) != len(final["decisions"]) or list(challenged) != [
            k for k, (_, d) in aligned.items() if d["outcome"] == "ok"
        ]:
            raise ValueError("Missing or repeated entailment check")
        refined = {r["key"]: r for r in refinement["decisions"]}
        expected = {k for k, r in challenged.items() if r["decision"] == "yes"}
        if len(refined) != len(refinement["decisions"]) or refined.keys() != expected:
            raise ValueError("Missing or repeated independent annotations")
        for key, batch in zip(plan["batches"], result.results, strict=True):
            for d in batch["decisions"]:
                k = d["key"]
                if k in self.seen:
                    raise ValueError("Repeated decision")
                self.seen.add(k)
                cue, check, reason, outcome = "", "", "", "filtered"
                challenge = challenged.get(k, {})
                if d["decision"] == "pass":
                    pos, a = aligned[k]
                    reason = a["outcome"]
                    check = alignment["calls"][pos // 6]["input_sha256"]
                    cue = a.get("cue_sha256", "")
                    if reason != "ok":
                        outcome = "unconfirmed"
                    elif k in self.hold:
                        outcome = "held"
                    elif challenge["decision"] != "yes":
                        outcome = "challenged"
                    else:
                        record = project(proposals[k], refined[k])
                        outcome = self.register(record) if record else "unresolved-fields"
                yield (
                    plan["app"],
                    stage,
                    k,
                    d["stratum"],
                    d["decision"],
                    reason,
                    outcome,
                    cue,
                    key,
                    check,
                    challenge.get("decision", ""),
                    challenge.get("call", ""),
                )


def snapshot(root: Path, registry: Registry, rules: Path | None = None) -> Edition:
    payload = root / "observations.jsonl"
    ordered = sorted(registry.accepted, key=lambda row: (row.app, row.note.key))
    with payload.open("w") as f:
        for item in ordered:
            f.write(item.model_dump_json(exclude_none=True) + "\n")
    wiki_digest = None
    number = 0
    if rules:
        separate = root / "rules.jsonl"
        separate.write_bytes(rules.read_bytes())
        for record in rows(separate, Observation):
            if not record.source.wiki:
                raise ValueError("Rules file contains a different source")
            number += 1
        wiki_digest = sha256(separate.read_bytes()).hexdigest()
    manifest = Edition(
        version=EXPANDED,
        base=registry.pack.revision,
        cutoff=CUTOFF,
        count=len(ordered) + number,
        rules=number,
        rules_sha256=wiki_digest,
        **export(registry.pack, root),
        observations_sha256=sha256(payload.read_bytes()).hexdigest(),
    )
    (root / "manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n")
    return manifest


@dataclass(frozen=True)
class ReplayInputs:
    """Only local reads go to workers. Decisions across titles stay in the parent."""

    pack: Pack
    production: Path
    capture: Path
    extra: Path | None
    posts: dict[int, list[dict]]

    def check(self, job: tuple[str, int]):
        stage, app = job
        folder = self.production
        result = replay(
            self.pack,
            self.extra if stage == "casual" and self.extra else self.capture,
            folder,
            app,
            posts=self.posts[app] if stage == "forum" else None,
            supplement=stage == "supplement",
        )
        alignment = assess(result.proposed, folder, None)
        final = validate(result.proposed, alignment, folder, None)
        refinement = review(result.proposed, final, folder, None)
        for name, value in (
            ("alignment", alignment),
            ("challenge", final),
            ("refined", refinement),
        ):
            if read(folder / f"{name}-{stage}-{app}.json") != value:
                raise ValueError(f"Unreproducible {name} for {stage} {app}")
        return result, alignment, final, refinement


# The read-only pack is several MB. Transfer it once per spawned process.
_worker_inputs: ReplayInputs


def _start_worker(inputs: ReplayInputs):
    global _worker_inputs
    _worker_inputs = inputs


def _check(job):
    return _worker_inputs.check(job)


@contextmanager
def ordered_checks(inputs: ReplayInputs, workers: int):
    """Bound queued work on Python 3.13 and preserve serial ordering for duplicate checks."""
    if not 1 <= workers <= 8:
        raise ValueError("Use one to eight replay workers")
    if workers == 1:
        yield lambda jobs: map(inputs.check, jobs)
        return

    with ProcessPoolExecutor(
        workers, initializer=_start_worker, initargs=(inputs,), mp_context=get_context("spawn")
    ) as pool:

        def checked(jobs):
            for chunk in batched(jobs, 16 * workers):
                yield from pool.map(_check, chunk)

        yield checked


def release(
    capture: Path,
    production: Path,
    forum: Path | None,
    output: Path,
    *,
    preview=False,
    hold=HOLDS,
    casual: Path | None = None,
    extra: Path | None = None,
    rules: Path | None = None,
    depth_only: bool = False,
    workers: int = 1,
):
    pack = current_pack()
    posts = forum_posts(forum) if forum else {}
    if not preview and not forum:
        raise ValueError("Include the forum sample or choose a private preview")
    if depth_only and not (preview and casual):
        raise ValueError("Depth-only replay is restricted to cross-genre previews")
    steam = {int(d.name) for d in capture.iterdir() if complete(d)}
    if not preview and steam != set(pack.catalog):
        raise ValueError("Missing or unexpected Steam pages")
    if bool(casual) != bool(extra):
        raise ValueError("Include both the casual selection folder and the capture path")
    additional = set()
    if casual and extra:
        additions = {int(d.name) for d in extra.iterdir() if complete(d)}
        original = pack.catalog.keys()
        pack = assemble(
            pack, casual / "candidates.jsonl", casual / "catalog.jsonl", casual / "facets.json"
        )
        additional = pack.catalog.keys() - original
        if not preview and additions != additional:
            raise ValueError("Missing or extra cross-genre sample")
        additional &= additions
        if depth_only:
            additional &= pack.sampled
            if additional != pack.sampled:
                raise ValueError("The registered depth sample is incomplete")
    if not posts.keys() <= pack.catalog.keys():
        raise ValueError("Unknown forum title")
    registry = Registry(pack, holds(hold))
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        work = Path(temp)
        counts = Counter()
        inputs = ReplayInputs(pack, production, capture, extra, posts)
        with (
            ordered_checks(inputs, workers) as checks,
            (work / "decisions.tsv").open("w", newline="") as table,
            (work / "receipts.jsonl").open("w") as receipts,
            (work / "sampling.jsonl").open("w") as sampling,
            (work / "refinement.jsonl").open("w") as refinements,
        ):
            writer = csv.writer(table, delimiter="\t", lineterminator="\n")
            writer.writerow(DECISIONS)
            for stage, apps in (
                ("steam", steam),
                ("supplement", steam),
                ("forum", posts.keys()),
                ("casual", additional),
            ):
                jobs = (
                    (stage, app)
                    for app in sorted(apps)
                    if not preview
                    or (depth_only and stage == "casual")
                    or (production / f"refined-{stage}-{app}.json").is_file()
                )
                for num, (result, alignment, final, refinement) in enumerate(checks(jobs)):
                    app = result.plan["app"]
                    for call in refinement["calls"]:
                        receipts.write(compact(call) + "\n")
                    for r in refinement["decisions"]:
                        refinements.write(compact(public_record(r)) + "\n")
                    sample = {"stage": stage, **result.plan, "channels": result.channels}
                    # A split check can have a billed parent with no surviving decision.
                    # Keep its provenance by binding the entire receipt block to this plan.
                    sample["receipt_rows"] = (
                        len(refinement["calls"])
                        + len(result.results)
                        + len(alignment["calls"])
                        + len(final["calls"])
                    )
                    if stage == "supplement":
                        # This branch reuses exactly the same input. Do not double count it.
                        if any(
                            result.plan[k] != read(production / f"plan-steam-{app}.json")[k]
                            for k in ("per_cell", "eligible", "counts")
                        ):
                            raise ValueError("Supplement uses a different sample")
                        for name in ("counts", "eligible", "channels"):
                            del sample[name]
                    sampling.write(compact(sample) + "\n")
                    for key, b in zip(result.plan["batches"], result.results, strict=True):
                        receipts.write(
                            compact(
                                {"batch": key, "foreign_ids": b["foreign_ids"], "calls": b["calls"]}
                            )
                            + "\n"
                        )
                    for c in alignment["calls"]:
                        receipts.write(compact({"alignment": c}) + "\n")
                    for c in final["calls"]:
                        receipts.write(compact({"entailment": c}) + "\n")
                    for row in registry.reconcile(stage, result, alignment, final, refinement):
                        counts[row[6]] += 1
                        writer.writerow(row)
                    if (num + 1) % 50 == 0:
                        print(stage, num + 1, dict(counts), flush=True)
        if not preview and not registry.hold <= registry.seen:
            raise ValueError("Unknown editorial hold")
        snapshot(work, registry, rules)
        edition = expanded_pack(work)
        print(edition.revision, edition.stats(), dict(counts), flush=True)
        # Commit a complete, checked edition. The manifest is written last.
        for name in (
            "sampling.jsonl",
            "refinement.jsonl",
            "decisions.tsv",
            "receipts.jsonl",
            "observations.jsonl",
            *(["taxonomy.json", "catalog.jsonl"] if casual else []),
            *(["rules.jsonl"] if rules else []),
            "manifest.json",
        ):
            (work / name).replace(output / name)
    return edition


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--production", type=Path, required=True)
    p.add_argument("--forum", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    p.add_argument("--casual", type=Path, help="Public discovery artifacts")
    p.add_argument("--extra", type=Path, help="Private additional Steam captures")
    p.add_argument(
        "--depth-only",
        action="store_true",
        help="Replay only screened games from the additional Steam catalog during validation",
    )
    p.add_argument(
        "--rules", type=Path, help="Separately checked and attributed Wikipedia adaptations"
    )
    p.add_argument(
        "--preview", action="store_true", help="Allow a private, incomplete development sample."
    )
    args = p.parse_args()
    release(
        args.capture,
        args.production,
        args.forum,
        args.output,
        preview=args.preview,
        casual=args.casual,
        extra=args.extra,
        rules=args.rules,
        depth_only=args.depth_only,
        workers=args.workers,
    )


if __name__ == "__main__":
    main()
