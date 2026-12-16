"""Select an admission check on the 72 development cases. Publish dispositions, no source text."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from funatlas.flash import MODEL, Flash, Usage
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.design_model import DesignModel
from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import rows

from .admission import DIMENSIONS, PASS, POLICIES, batches, examine
from .audit import PUBLIC, require, tsv
from .gate_study import inputs
from .replay import Candidate, read
from .selection import Fragment, forum_posts

PLAN = "89cc2836c655034397add64eea4735d7b6cb7b9d6e5d82d3a7eeb1a290d53f7c"


def sample(root, truth):
    from funatlas.studio.depth import current_pack

    preview = root / "confirmed-preview"
    titles = current_pack().catalog
    people = forum_posts(root / "community/inputs.jsonl")
    data = {
        c.fragment.key: c
        for c in inputs(
            root / "steam", preview, {k: r for k, r in truth.items() if r["stratum"] != "forum"}
        )
    }
    for row in rows(preview / "observations.jsonl", Observation):
        n = row.note
        if row.sample != "discussion" or n.key not in truth:
            continue
        body = next(x["text"].encode() for x in people[row.app] if x["sha256"] == n.digest)
        require(n.span.check(body), "Changed development forum body")
        text = body[n.span.start : n.span.end].decode()
        data[n.key] = Candidate(
            Fragment(row.source, n.span, text, row.sample, 0, titles[row.app].title), row
        )
    return [data[k] for k in truth]


def score(truth, runs):
    require(
        Counter(v["original"] for v in truth.values()) == {"pass": 39, "hold": 33}, "Wrong labels"
    )
    require(runs.keys() == POLICIES.keys(), "Unregistered option")
    cost = Counter()
    allowed = {}
    for mode, calls in runs.items():
        allowed[mode] = set()
        for items, reply in zip(batches(list(truth), mode), calls, strict=True):
            require(
                reply["model"] == MODEL
                and reply["fingerprint"] == FINGERPRINT
                and reply["mode"] == mode,
                "Changed editorial model or mode",
            )
            cost[mode] += Usage.model_validate(reply["usage"]).cost_cny(peak=False)
            for key, (k, verdict) in zip(items, reply["judgments"], strict=True):
                require(
                    k == key
                    and verdict in (*DIMENSIONS, PASS, "invalid", "discrepancy", "incomplete")
                    and (reply["finish"] == "stop") == (verdict != "incomplete"),
                    "Invalid decision",
                )
                if verdict == PASS:
                    allowed[mode].add(k)
    comparisons = []
    for size in (1, 2):
        for group in combinations(POLICIES, size):
            kept = set.intersection(*(allowed[m] for m in group))
            useful = sum(truth[k]["statement"] == "ok" and truth[k]["useful"] == "ok" for k in kept)
            correct = sum(truth[k]["original"] == "pass" for k in kept)
            penalty = 15 * (len(kept) - useful) + 5 * (useful - correct) + 39 - correct
            comparisons.append(
                dict(
                    methods=group,
                    retained=len(kept),
                    passed=correct,
                    useful_and_faithful=useful,
                    unfit=len(kept) - useful,
                    other_holds=useful - correct,
                    eligible=correct >= 20,
                    penalty_fifths=penalty,
                    off_peak_cny=round(sum(cost[m] for m in group), 6),
                )
            )
    return sorted(
        comparisons, key=lambda v: (not v["eligible"], v["penalty_fifths"], v["off_peak_cny"])
    )


def verify(root=PUBLIC):
    truth = {r["key"]: r for r in tsv(root / "diagnosis.tsv")}
    data = read(root / "admission-study.json")
    require(data["plan_sha256"] == PLAN, "Unregistered objective")
    require(
        data["scores"] == json.loads(json.dumps(score(truth, data["runs"]))),
        "Changed admission results",
    )
    return data["scores"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    if args.private:
        require(
            sha256(Path("docs/v04/admission.md").read_bytes()).hexdigest() == PLAN,
            "Changed study plan",
        )
        truth = {r["key"]: r for r in tsv(PUBLIC / "diagnosis.tsv")}
        data = sample(args.private, truth)
        folder = args.private / "production"
        with ExitStack() as resources:
            client = DesignModel(resources.enter_context(Flash())) if args.live else None
            workers = resources.enter_context(ThreadPoolExecutor(max_workers=8))
            results = {
                m: list(workers.map(lambda g, m=m: examine(g, folder, m, client), batches(data, m)))
                for m in POLICIES
            }
        report = dict(plan_sha256=PLAN, runs=results, scores=score(truth, results))
        (PUBLIC / "admission-study.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(verify(), indent=2))
