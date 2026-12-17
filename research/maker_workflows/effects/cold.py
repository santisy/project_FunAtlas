"""Compare frozen retrieval paths without access to relevance votes or saved selections."""

import argparse
from collections import deque
from pathlib import Path

from funatlas.studio.account_answer import SELECT
from funatlas.studio.account_terms import Language
from funatlas.studio.design_evidence import build_of
from funatlas.studio.discovery import describe
from funatlas.studio.engine import encode
from funatlas.studio.snapshot import load
from research.evidence_loop.holdout import sample
from research.evidence_loop.meter import read

from .account_rank import Query
from .panel import canonical
from .replay import NEW, index


def alternate(first, second, cap):
    streams = [deque(first), deque(second)]
    chosen = {}
    while len(chosen) < cap and any(streams):
        for queue in streams:
            while queue and queue[0] in chosen:
                queue.popleft()
            if queue and len(chosen) < cap:
                chosen[queue.popleft()] = None
    return list(chosen)


def present(release, version, ask, keys):
    if len(set(keys)) != len(keys) or len(keys) > 24:
        raise ValueError("Invalid account list")
    rows = []
    data = dict(ask=ask, accounts=rows)
    for i, r in enumerate(describe(release, version, keys).records):
        rows.append(
            dict(id=i, game=r.game, channel=r.source, build=build_of(r), statement=r.statement)
        )
        if len(encode(data)) + len(SELECT) > 11_500:
            rows.pop()
            break
    return dict(keys=keys[: len(rows)], characters=len(encode(data)) + len(SELECT))


def run(inputs: Path, release=None):
    release = load().pack if release is None else release
    saved = read(inputs / "editions.json")["v05"]
    if release.revision != NEW or saved["revision"] != NEW:
        raise ValueError("Wrong edition")
    topics = read(inputs / "search.json")["terms"]
    plans = read(inputs / "plans.json")
    indexes = {}
    trial = {}
    for prompt in sample("maker", public=True):
        q = prompt["id"]
        terms = Language.model_validate(topics[q])
        if terms.model_dump(mode="json") != plans[q]["facets"]["english"]:
            raise ValueError("Changed query terms")
        ask, genre = prompt["question"], prompt["genre"]
        if genre not in indexes:
            indexes[genre] = index(release, genre)
        table = indexes[genre]
        baseline = saved["cases"][q]["checked"]
        n = len(baseline)
        roles = [m.key for m in table.rank(Query.parse(ask, terms))]
        methods = dict(current=baseline, interleaved=alternate(baseline, roles, n), roles=roles[:n])
        if any(not set(keys) <= table.texts.keys() for keys in methods.values()):
            raise ValueError("Changed scope")
        trial[q] = {k: present(release, saved["edition"], ask, keys) for k, keys in methods.items()}
        if trial[q]["current"]["keys"] != baseline:
            raise ValueError("Baseline list does not fit")
    return trial


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    cfg = parser.parse_args()
    result = run(cfg.inputs)
    cfg.output.write_bytes(canonical(result) + b"\n")
    print(len(result), "questions ranked")
