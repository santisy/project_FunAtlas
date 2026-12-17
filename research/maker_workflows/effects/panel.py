"""Prepare shuffled public statement panels only after freezing the rankers."""

import hashlib
import json
from pathlib import Path

from funatlas.studio.discovery import cite
from research.evidence_loop.holdout import sample

ARMS = ("v04", "v05")
RANKERS = ("reference", "candidate")
HERE = Path(__file__).resolve().parent


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def seal() -> dict[str, str]:
    return {
        n: sha((HERE / n).read_bytes())
        for n in ("plan.md", "account_rank.py", "replay.py", "panel.py")
    }


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def panel(release, trial, seed, side):
    """Keep separate aliases and presentation order for each independent reader."""

    def alias(*parts):
        return sha(canonical([seed, side, *parts]))[:16]

    records, lookup = [], {}
    for r in sample("maker", public=True, evaluation=True):
        q = r["id"]
        groups = {}
        for ed in ARMS:
            for method in RANKERS:
                group = trial[ed][q][method]
                if len(group) > 3 or len(set(group)) != len(group):
                    raise ValueError("Invalid ranking")
                for k in group:
                    src = cite(release, k)
                    if src.genre != r["genre"] or release.sources[
                        release.notes[k].source
                    ].channel not in {"review", "discussion"}:
                        raise ValueError("Unexpected candidate")
                    groups.setdefault((src.game, src.statement), set()).add(k)
        items = []
        for (game, text), keys in groups.items():
            mask = alias(q, game, text)
            if mask in lookup:
                raise ValueError("Duplicate masked item")
            lookup[mask] = [[q, k] for k in sorted(keys)]
            items.append(dict(id=mask, game=game, statement=text))
        records.append(
            (
                alias(q),
                dict(
                    question=r["question"],
                    criterion=r["criterion"],
                    items=sorted(items, key=lambda i: i["id"]),
                ),
            )
        )
    raw = b"".join(canonical(row) + b"\n" for _, row in sorted(records))
    return raw, lookup
