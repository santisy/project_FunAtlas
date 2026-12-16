"""Rebuild the exact sample, binding each result to its own source and model request."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import Pack
from funatlas.studio.reader import no_duplicates

from .capture import CUTOFF, digest, streams_for
from .run import decision, partition
from .selection import Fragment, groups, shortlist, spread


@dataclass(frozen=True)
class Candidate:
    fragment: Fragment
    row: Observation


@dataclass(frozen=True)
class Replay:
    plan: dict[str, Any]
    results: list[dict[str, Any]]
    proposed: list[Candidate]
    channels: dict[str, Any]


def read(path: Path) -> dict:
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)


def summary(folder: Path, app: int) -> dict[str, Any]:
    output = {}
    root = folder / str(app)
    seen_ids: set[str] = set()
    contents: set[str] = set()
    for stream in streams_for(root):
        page = read(root / (stream + ".json"))
        if page["until"] != int(CUTOFF.timestamp()):
            raise ValueError("Source cutoff changed")
        output[stream] = {k: page[k] for k in ("received", "rejected", "fetched")}
        unique = 0
        for row in page["records"]:
            identity = row.get("dedup", row.get("gid", row["sha256"]))
            if identity in seen_ids or row["sha256"] in contents:
                continue
            unique += 1
            seen_ids.add(identity)
            contents.add(row["sha256"])
        output[stream]["distinct"] = unique
    return output


def replay(
    pack: Pack,
    folder: Path,
    production: Path,
    app: int,
    *,
    posts: list[dict] | None = None,
    supplement: bool = False,
) -> Replay:
    stage = "forum" if posts is not None else "supplement" if supplement else "steam"
    casual = pack.genres.get(app, "deckbuilder") != "deckbuilder" and posts is None
    if casual:
        if supplement:
            raise ValueError("No second draw for a casual sample")
        stage = "casual"
    plan = read(production / f"plan-{stage}-{app}.json")
    if plan["app"] != app or (not casual and not 1 <= plan["per_cell"] <= 32):
        raise ValueError("Wrong sample plan")
    strata, counts = groups(app, pack, folder if posts is None else None, posts=posts)
    if casual:
        if plan["depth"] != (app in pack.sampled) or plan["genre"] != pack.genres[app]:
            raise ValueError("Cohort or sampling plan changed")
        chosen = spread(strata, depth=app in pack.sampled)
    else:
        chosen = shortlist(strata, per_cell=plan["per_cell"], supplement=supplement)
    pieces = list(partition(chosen))
    channels = summary(folder, app) if posts is None else {}
    if (
        plan["counts"] != counts
        or counts["received"] != sum(v for k, v in counts.items() if k != "received")
        or plan["eligible"] != {k: len(v) for k, v in strata.items()}
        or plan["candidates"] != len(chosen)
        or len(set(c.key for c in chosen)) != len(chosen)
        or len(pieces) != len(plan["batches"])
    ):
        raise ValueError(f"Sample accounting failed for {stage} {app}")
    results = []
    proposed = []
    for group, key in zip(pieces, plan["batches"], strict=True):
        if key != digest("/".join(i.key for i in group)):
            raise ValueError("Unbound sample key")
        batch = read(production / f"{stage}-{app}-{key}.json")
        if batch != {"app": app, **decision(group, production / "receipts", None)}:
            raise ValueError("Recorded decisions differ from replay")
        results.append(batch)
        for fragment, d in zip(group, batch["decisions"], strict=True):
            if d["decision"] != "pass":
                continue
            proposal = d["proposal"]
            row = Observation(
                app=app,
                source=d["source"],
                note=proposal["note"],
                transition=proposal.get("transition"),
                sample=d["stratum"],
            )
            if (
                row.source != fragment.source
                or row.note.span != fragment.span
                or proposal["stratum"] != row.sample
                or row.note.key != fragment.key
            ):
                raise ValueError("Mismatched extract")
            proposed.append(Candidate(fragment, row))
    return Replay(plan, results, proposed, channels)
