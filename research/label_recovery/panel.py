"""Offline, deterministic review sampling and replay. Never print extracted text."""

import csv
import json
import re
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from itertools import islice
from pathlib import Path

from funatlas.studio.cohorts import assemble
from funatlas.studio.depth import current_pack
from funatlas.studio.fieldwork import FIELD, Observation
from funatlas.studio.pack import Pack
from scripts.studio.field.refine import project, public_record
from scripts.studio.field.release import ReplayInputs, publishable
from scripts.studio.field.replay import Candidate, read

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
V04 = ROOT / "eval/v04"
AUDIT = V04 / "field"
CACHE = ROOT / ".cache/v04"
PRIVATE = ROOT / ".cache/v05/label-recovery"
PROTOCOL = "36722ecca8ab30cf22a7cfb8ecfa8899079cc11b64ed29a159aa8aebe06bfa79"
SEED = "funatlas-label-recovery-v1/"
GENRES = ("arcade", "deckbuilder", "idle", "management", "puzzle", "tabletop")
CASE = "unresolved-fields"
CONTROL = "published"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def order(domain: str, key: str) -> tuple[str, str]:
    return digest(f"{SEED}{domain}/{key}".encode()), key


def tsv(path):
    with path.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t")


def jsonl(path):
    with path.open("rb") as f:
        yield from map(json.loads, f)


def encode(rows):
    return b"".join(
        (json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n").encode() for r in rows
    )


def same_or_new(path, data, mode=0o600):
    """An existing seal is read only. Do not overwrite an earlier draw."""
    if path.exists():
        check(path.read_bytes() == data, f"Different frozen artifact: {path.name}")
    else:
        with path.open("xb") as f:
            path.chmod(mode)
            f.write(data)


def catalog():
    PRIVATE.mkdir(mode=0o700, exist_ok=True, parents=True)
    check(not PRIVATE.is_symlink() and PRIVATE.stat().st_mode & 0o077 == 0, "Insecure cache")
    before = tempfile.tempdir
    try:
        tempfile.tempdir = str(PRIVATE)
        base = current_pack()
    finally:
        tempfile.tempdir = before
    p = V04 / "casual"
    return assemble(base, p / "candidates.jsonl", p / "catalog.jsonl", p / "facets.json")


def exposures(key: str, pack: Pack):
    source, span = key.rsplit("-", 1)
    check(re.fullmatch("[a-f0-9]{10}", span), "Bad passage key")
    if source in pack.sources:
        source_hash = pack.sources[source].sha256[:14]
    else:
        suffix = source.rsplit("-", 1)[-1]
        check(re.fullmatch("[rnd][a-f0-9]{14}", suffix), "Unknown legacy source key")
        source_hash = suffix[1:]
    return frozenset((("key", key), ("source", source), ("document", source_hash), ("span", span)))


def prior(pack):
    """Check roster bindings and cover rejected historical packet items too."""
    sets = {}
    for name, n in (("precision-calibration", 120), ("precision-test", 180)):
        keys = [r["key"] for r in read(AUDIT / f"{name}.json")["items"]]
        check(
            len(set(keys)) == n and keys == [r["key"] for r in tsv(AUDIT / f"{name}.tsv")],
            "Precision roster mismatch",
        )
        sets[name] = keys
    for name, n in (("backfill", 299), ("depth-round", 438), ("maker-followup", 4)):
        base = HERE.parent / "maker_questions/followup" if n == 4 else V04 / name
        added = read(base / "update.json")["observations"]
        keys = [r["note"]["key"] for r in added]
        check(len(set(keys)) == n, "Historical addition count changed")
        for row in added:
            tokens = exposures(row["note"]["key"], pack)
            check(
                ("document", row["source"]["sha256"][:14]) in tokens
                and ("span", row["note"]["span"]["sha256"][:10]) in tokens,
                "Historical digest mismatch",
            )
        if n != 4:
            packets = read(base / "selection.json")["packets"]
            packet_keys = [key for packet in packets.values() for key in packet]
            checked = {c["key"] for x in jsonl(base / "ledger.jsonl") for c in x["checks"]}
            check(set(keys) <= checked <= set(packet_keys), "Unbound historical checks")
            keys = packet_keys
        sets[name] = keys
    return {name: set().union(*(exposures(k, pack) for k in keys)) for name, keys in sets.items()}


@dataclass(frozen=True)
class Item:
    app: int
    genre: str
    plan: str
    key: str
    stage: str
    sample: str
    outcome: str
    reason: str
    tokens: frozenset
    excluded: tuple

    @property
    def language(self):
        return self.sample.split("-")[0]

    @property
    def stratum(self):
        return self.genre, self.plan, self.language

    @property
    def job(self):
        return self.stage, self.app


def refine_reason(record):
    index = record["index"]["status"]
    if index not in ("agree", "stance"):
        return index
    status = record["fields"]["status"]
    if status not in ("ok", "no-appraisal"):
        return "fields-" + status
    return "opposing-stance"


def load(pack):
    """Determine eligibility using the ledgers alone. Read no passage or statement."""
    games = {int(g["app"]): g for g in tsv(AUDIT / "by-game.tsv")}
    check(games.keys() == pack.catalog.keys() and len(games) == 7300, "Game frame mismatch")
    for app, game in games.items():
        genre = pack.genres.get(app, "deckbuilder")
        plan = "original" if genre == "deckbuilder" else "depth" if app in pack.sampled else "light"
        check((genre, plan) == (game["genre"], game["design_sample"]), "Wrong study cell")
    masks = prior(pack)
    ref = {}
    for r in jsonl(AUDIT / "refinement.jsonl"):
        check(r["key"] not in ref, "Repeated refinement")
        ref[r["key"]] = r
    pool, audit = {}, {}
    for row in tsv(AUDIT / "decisions.tsv"):
        if row["outcome"] not in (CASE, CONTROL) or row["sample"] in ("patch", "discussion"):
            continue
        app, key = int(row["app"]), row["key"]
        g = games[app]
        check(
            key not in pool
            and key in ref
            and row["stage"] in ("steam", "supplement", "casual")
            and re.fullmatch("(?:en|zh)-(?:recent-)?(?:up|down)", row["sample"])
            and (row["assessment"], row["alignment"], row["entailment"]) == ("pass", "ok", "yes"),
            "Unbound or unverified decision",
        )
        tokens = exposures(key, pack)
        excluded = tuple(name for name, mask in masks.items() if tokens & mask)
        reason = refine_reason(ref[key]) if row["outcome"] == CASE else "accepted"
        pool[key] = Item(
            app,
            g["genre"],
            g["design_sample"],
            key,
            row["stage"],
            row["sample"],
            row["outcome"],
            reason,
            tokens,
            excluded,
        )
        audit[key] = (row, ref[key])
    return games, masks, pool, audit


def match_level(case, control):
    return (case.app != control.app) * 2 + (case.sample != control.sample)


def draw(pool, genres=GENRES, quota=10):
    """Select the complete case sample first, then match within language and plan."""
    candidates, controls = defaultdict(list), defaultdict(list)
    for r in pool:
        if r.excluded or r.plan != ("original" if r.genre == "deckbuilder" else "light"):
            continue
        if r.outcome == CASE:
            candidates[r.genre].append(r)
        elif r.outcome == CONTROL:
            controls[r.stratum].append(r)
    cases, occupied, apps = [], set(), set()
    for genre in genres:
        count = 0
        for r in sorted(candidates[genre], key=lambda x: order("case", x.key)):
            if r.app in apps or r.tokens & occupied:
                continue
            cases.append(r)
            occupied.update(r.tokens)
            apps.add(r.app)
            count += 1
            if count == quota:
                break
        check(count == quota, "Insufficient distinct cases")
    pairs = []
    for case in cases:
        available = [
            r
            for r in controls[case.stratum]
            if (r.app == case.app or r.app not in apps) and not r.tokens & occupied
        ]
        check(available, "No matched control")
        control = min(
            available,
            key=lambda x, case=case: (match_level(case, x), order(f"control/{case.key}", x.key)),
        )
        occupied.update(control.tokens)
        apps.add(control.app)
        pairs.append((case, control))
    return pairs


def public_receipts(jobs):
    blocks = {}
    with (AUDIT / "receipts.jsonl").open("rb") as stream:
        for plan in jsonl(AUDIT / "sampling.jsonl"):
            job = plan["stage"], plan["app"]
            block = list(islice(stream, plan["receipt_rows"]))
            check(len(block) == plan["receipt_rows"], "Truncated receipt ledger")
            if job in jobs:
                check(job not in blocks, "Repeated public sample")
                blocks[job] = (plan, [json.loads(b) for b in block])
        check(not stream.read(1) and blocks.keys() == jobs, "Missing or trailing receipt blocks")
    return blocks


def replay_block(result, alignment, final, refinement):
    calls = list(refinement["calls"])
    for key, batch in zip(result.plan["batches"], result.results, strict=True):
        calls.append(dict(batch=key, foreign_ids=batch["foreign_ids"], calls=batch["calls"]))
    calls.extend({"alignment": c} for c in alignment["calls"])
    calls.extend({"entailment": c} for c in final["calls"])
    return calls


def verify_passage(item, candidate, pack, folder):
    """Check the selected window against the actual bytes, not only a cached paraphrase."""
    f, row = candidate.fragment, candidate.row
    s, n = row.source, row.note
    subject = pack.games[item.app].key if item.app in pack.games else f"g{item.app}"
    check(
        s.game == subject
        and s.channel == "review"
        and row.app == item.app
        and f.genre == item.genre
        and f.game == pack.catalog[item.app].title
        and f.key == n.key == item.key
        and f.stratum == row.sample == item.sample
        and s == f.source
        and n.span == f.span
        and n.digest == s.sha256
        and ("document", s.sha256[:14]) in item.tokens
        and ("span", n.span.sha256[:10]) in item.tokens,
        "Source, candidate or subject mismatch",
    )
    stream = item.sample.rsplit("-", 1)[0] if "-recent-" in item.sample else item.sample
    page = read(folder / str(item.app) / f"{stream}.json")
    check((page["app"], page["stream"]) == (item.app, stream), "Wrong capture page")
    matches = [r for r in page["records"] if r["sha256"] == s.sha256]
    check(matches, "Source document absent")
    for match in matches:
        raw = match["text"].encode("utf-8")
        check(
            match["channel"] == "review"
            and match["language"] == s.language
            and s.resolves(raw)
            and n.span.check(raw)
            and raw[n.span.start : n.span.end].decode("utf-8") == f.text,
            "Bad UTF-8 boundary, digest or captured passage",
        )


def verified(items, pack, audit) -> dict[str, Candidate]:
    """Reconstruct original candidates, with no provider or network fallback."""
    jobs = defaultdict(list)
    for r in items:
        jobs[r.job].append(r)
    capture, extra = CACHE / "steam", CACHE / "casual-steam"
    inputs = ReplayInputs(pack, CACHE / "production", capture, extra, {})
    blocks = public_receipts(jobs.keys())
    published = {}
    wanted = {r.key for rows in jobs.values() for r in rows}
    for observation in jsonl(FIELD / "observations.jsonl"):
        key = observation["note"]["key"]
        if key in wanted:
            check(key not in published, "Repeated published key")
            published[key] = Observation.model_validate(observation)
    original = {}
    for job, group in jobs.items():
        result, alignment, final, refinement = inputs.check(job)
        stage, _ = job
        plan, receipts = blocks[job]
        public_plan = dict(
            stage=stage, **result.plan, channels=result.channels, receipt_rows=len(receipts)
        )
        if stage == "supplement":
            for field in ("channels", "eligible", "counts"):
                del public_plan[field]
        check(
            plan == public_plan and replay_block(result, alignment, final, refinement) == receipts,
            "Public sampling or receipt mismatch",
        )
        for item in group:
            row, metadata = audit[item.key]
            found = [c for c in result.proposed if c.fragment.key == item.key]
            check(len(found) == 1, "Missing or repeated candidate")
            candidate = found[0]
            verify_passage(item, candidate, pack, extra if stage == "casual" else capture)
            batches = [
                key
                for key, batch in zip(plan["batches"], result.results, strict=True)
                for d in batch["decisions"]
                if d["key"] == item.key and d["decision"] == "pass"
            ]
            align = [(i, d) for i, d in enumerate(alignment["decisions"]) if d["key"] == item.key]
            challenge = [d for d in final["decisions"] if d["key"] == item.key]
            labels = [d for d in refinement["decisions"] if d["key"] == item.key]
            check(
                batches == [row["batch"]] and len(align) == len(challenge) == len(labels) == 1,
                "Missing candidate lineage",
            )
            i, aligned = align[0]
            check(
                aligned["outcome"] == row["alignment"] == "ok"
                and aligned["cue_sha256"] == row["cue_sha256"]
                and alignment["calls"][i // 6]["input_sha256"] == row["check"]
                and challenge[0]["decision"] == row["entailment"] == "yes"
                and challenge[0]["call"] == row["verifier"]
                and public_record(labels[0]) == metadata,
                "Refinement or alignment mismatch",
            )
            projected = project(candidate, labels[0])
            if item.outcome == CASE:
                check(projected is None and item.key not in published, "Case leaked into release")
            else:
                check(
                    projected is not None
                    and publishable(projected, pack) == published[item.key]
                    and candidate.row.note.statement == published[item.key].note.statement,
                    "Unbound or edited control",
                )
            original[item.key] = candidate
    check(original.keys() == wanted, "Incomplete candidate verification")
    return original


def retrieve(key: str) -> Candidate:
    """Return a checked candidate. Its .fragment.text and .row.note.statement remain private."""
    pack = catalog()
    _, _, pool, audit = load(pack)
    item = pool[key]
    check(not item.excluded, "Previously exposed")
    return verified([item], pack, audit)[key]


def panel_records(pairs, verified_rows):
    panel, links = [], []
    for pair, (case, control) in enumerate(pairs, 1):
        for row in (case, control):
            candidate = verified_rows[row.key]
            token = order("id", row.key)[0][:16]
            panel.append(
                dict(
                    id=token,
                    passage=candidate.fragment.text,
                    statement=candidate.row.note.statement,
                )
            )
            links.append(
                dict(
                    id=token,
                    key=row.key,
                    pair=pair,
                    app=row.app,
                    genre=row.genre,
                    sample_plan=row.plan,
                    sample=row.sample,
                    outcome=row.outcome,
                    reason=row.reason,
                    match=match_level(case, control),
                    source_sha256=candidate.row.source.sha256,
                    span_sha256=candidate.fragment.span.sha256,
                )
            )
    for field in ("id", "key", "source_sha256", "span_sha256"):
        check(len({r[field] for r in links}) == len(links), "Duplicate key or text")
    return sorted(panel, key=lambda r: order("shuffle", r["id"])), links


def main():
    check(digest((HERE / "protocol.md").read_bytes()) == PROTOCOL, "Changed protocol")
    pack = catalog()
    _, _, pool, audit = load(pack)
    pairs = draw(pool.values())
    checked = verified([r for pair in pairs for r in pair], pack, audit)
    panel, links = panel_records(pairs, checked)
    check(len(panel) == 120, "Incomplete draw")
    for name, data in (("linkage", links), ("panel", panel)):
        encoded = encode(data)
        same_or_new(PRIVATE / f"{name}.jsonl", encoded)
        print(name, len(data), digest(encoded))


if __name__ == "__main__":
    main()
