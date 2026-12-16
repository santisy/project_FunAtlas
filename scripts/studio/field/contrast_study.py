"""Compare three ways of finding opposed reactions with equal reading budgets."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.perspectives import words

from ..isolation import ROOT
from .audit import PUBLIC, lines, require, tsv
from .contrasts import GENERIC, samples
from .precision_sample import file_hash
from .replay import read

FOLDER = ROOT / "eval/v04/contrast"
PLAN = "458d5576cd7769abce434f2b458fdbe8e117d05a3732c95bfda0797f9f1ba38d"
SOURCE = "ae4a20eecd169872c49b3def61ffe3f37406b2ca5200d4300a530a558fa38c50"
PASS = {"trade-off", "different-perception"}
HOLD = {"different-feature", "different-context", "missing-appraisal", "unclear"}
type Pair = tuple[str, str]


def digest(pair: Pair, purpose="order") -> bytes:
    return sha256(f"funatlas-contrast-1/{purpose}/{'/'.join(pair)}".encode()).digest()


def population(pack, path):
    pools, confirmed = {}, []
    for (app, positive, negative), row in zip(samples(pack), lines(path), strict=True):
        require(
            (app, positive, negative) == (row["app"], row["positive"], row["negative"])
            and not pools.keys() & set(positive)
            and len(row["shortlist"]) == row["confirmed"],
            "Changed contrast batch",
        )
        pools.update(dict.fromkeys(positive, negative))
        for entry in row["shortlist"]:
            pair = entry["positive"], entry["negative"]
            require(pair[0] in positive and pair[1] in negative, "Pair outside pool")
            confirmed.append(pair)
    require(len({a for a, _ in confirmed}) == len(confirmed), "Repeated positive anchor")
    return pools, confirmed


def pairs(pools):
    return sorted((a, b) for a, others in pools.items() for b in others)


def encode(keys, notes):
    import numpy as np

    from funatlas.config import Settings
    from funatlas.embedding import Encoder

    encoder = Encoder(Settings().cache)
    embeddings = {}
    for k in sorted({k for pair in keys for k in pair}):
        v = np.array(encoder.query(notes[k].statement))
        embeddings[k] = v / np.linalg.norm(v)
    return [round(float(embeddings[a] @ embeddings[b]), 6) for a, b in keys]


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a or b else 0


def select(pack, pools, confirmed, scores):
    keys = pairs(pools)
    require(
        len(scores) == len(keys)
        and all(type(x) is float and -1 <= x <= 1 and round(x, 6) == x for x in scores),
        "Unexpected vector scores",
    )
    tokens = {k: words(pack.notes[k].statement) - GENERIC for p in keys for k in p}
    vectors = dict(zip(keys, scores, strict=True))
    lexical = {(a, b): jaccard(tokens[a], tokens[b]) for a, b in keys}

    def rank(group, values):
        return sorted(group, key=lambda p: (-values.get(p, 0), digest(p), p))

    def unique(group, limit):
        chosen = {}
        for pair in group:
            chosen.setdefault(pack.apps[pair[0]], pair)
            if len(chosen) == limit:
                break
        return list(chosen.values())

    flash = unique(rank(confirmed, {}), 40)
    require(flash, "No confirmed contrasts")
    result = {"matched": {"flash": flash}, "budget": {"flash": flash}}
    for name, values in (("words", lexical), ("vectors", vectors)):
        result["matched"][name] = [rank(product([a], pools[a]), values)[0] for a, _ in flash]
        result["budget"][name] = unique(rank(keys, values), len(flash))
    return result


def mask(selected):
    distinct = {p for trial in selected.values() for group in trial.values() for p in group}
    ordered = sorted(distinct, key=lambda p: (digest(p, "mask"), p))
    return {pair: f"d{i:03}" for i, pair in enumerate(ordered, 1)}


def presentation(notes, ids) -> bytes:
    rows = []
    for pair, label in ids.items():
        a, b = pair[::-1] if digest(pair, "mask")[0] % 2 else pair
        rows.append(dict(id=label, left=notes[a].statement, right=notes[b].statement))
    return "".join(json.dumps(row) + "\n" for row in rows).encode()


def judgments(path, ids):
    rows = list(tsv(path))
    require(
        [r["id"] for r in rows] == list(ids.values())
        and all(
            tuple(r) == ("id", "reason", "rationale")
            and r["reason"] in PASS | HOLD
            and r["rationale"]
            and 16 <= len(r["rationale"].strip()) <= 300
            for r in rows
        ),
        "Incomplete or invalid masked decisions",
    )
    return {pair: row["reason"] for pair, row in zip(ids, rows, strict=True)}


def results(pack, pools, selected, ids, decisions):
    def compare(groups):
        by_method = {}
        for method, group in groups.items():
            counts = Counter(decisions[p] for p in group)
            by_method[method] = dict(
                passed=sum(counts[k] for k in PASS),
                total=len(group),
                reasons=dict(counts),
                ids=[ids[p] for p in group],
            )
        overlaps = {}
        for a, b in combinations(groups, 2):
            left, right = groups[a], groups[b]
            overlaps[f"{a}_{b}"] = dict(
                games=len({pack.apps[p] for p, _ in left} & {pack.apps[p] for p, _ in right}),
                pairs=len(set(left) & set(right)),
            )
        return {"methods": by_method, "overlap": overlaps}

    def matched(groups):
        counts = {}
        for a, b in combinations(groups, 2):
            cells = Counter()
            for p, q in zip(groups[a], groups[b], strict=True):
                require(p[0] == q[0], "Unmatched anchors")
                outcome = ("pass" if decisions[p] in PASS else "hold") + "_"
                cells[outcome + ("pass" if decisions[q] in PASS else "hold")] += 1
            counts[f"{a}_{b}"] = dict(cells)
        return {**compare(groups), "paired_decisions": counts}

    multiple = {
        k: [p for p in group if len(pools[p[0]]) > 1] for k, group in selected["matched"].items()
    }
    return dict(
        matched=matched(selected["matched"]),
        multiple=matched(multiple),
        budget=compare(selected["budget"]),
        cases=[dict(id=label, positive=a, negative=b) for (a, b), label in ids.items()],
    )


def save(path, value):
    with path.open("x") as out:
        print(json.dumps(value, indent=2), file=out)


def study(*, prepare=None, score=False, verify_vectors=False):
    require(file_hash(ROOT / "docs/v04/contrast-plan.md") == PLAN, "Changed comparison plan")
    require(file_hash(Path(__file__).with_name("contrasts.py")) == SOURCE, "Changed matcher")
    pack = expanded_pack()
    ledger = PUBLIC / "comparisons.jsonl"
    pools, confirmed = population(pack, ledger)
    keys = pairs(pools)
    vectors, seal = FOLDER / "cosines.json", FOLDER / "seal.json"
    if prepare:
        require(not prepare.exists() and not FOLDER.exists(), "Use an unsealed population")
        scores = encode(keys, pack.notes)
        FOLDER.mkdir()
        save(vectors, scores)
    scores = read(vectors)
    if verify_vectors:
        observed = encode(keys, pack.notes)
        require(observed == scores, "Changed cosine scores on this installation")
    selected = select(pack, pools, confirmed, scores)
    ids = mask(selected)
    masked = presentation(pack.notes, ids)
    registration = dict(
        dataset=pack.revision,
        plan=PLAN,
        encoder=MODEL_REV,
        ledger_sha256=file_hash(ledger),
        scores_sha256=file_hash(vectors),
        masked_sha256=sha256(masked).hexdigest(),
        games=len({pack.apps[k] for k in pools}),
        positive_anchors=len(pools),
        one_candidate=sum(len(v) == 1 for v in pools.values()),
        candidate_pairs=len(keys),
        confirmed_anchors=len(confirmed),
        confirmed_games=len({pack.apps[a] for a, _ in confirmed}),
        assessed_pairs=len(ids),
    )
    if prepare:
        prepare.mkdir(mode=0o700, parents=True)
        (prepare / "pairs.jsonl").write_bytes(masked)
        save(seal, registration)
        return registration
    require(read(seal) == registration, "Changed masked comparison")
    path = FOLDER / "judgments.tsv"
    table = results(pack, pools, selected, ids, judgments(path, ids))
    output = FOLDER / "summary.json"
    summary = {"judgments_sha256": file_hash(path), **table}
    if score:
        save(output, summary)
    require(read(output) == summary, "Changed contrast study")
    return {k: v for k, v in summary.items() if k != "cases"}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--prepare", type=Path, help="Write private masked pairs and seal scores")
    mode.add_argument("--score", action="store_true", help="Score the frozen judgments once")
    mode.add_argument("--verify-vectors", action="store_true", help="Repeat the local encoding")
    print(json.dumps(study(**vars(cli.parse_args())), indent=2))
