"""Run paired local MCP searches. Do not expose a method or a rank to source readers."""

import argparse
import asyncio
import csv
import json
from collections import Counter
from itertools import chain
from math import comb
from pathlib import Path
from time import perf_counter

from mcp import Client

from funatlas.studio import design_mcp
from funatlas.studio.design_evidence import channel_of
from research.evidence_loop.meter import exclusive

from .bench import HERE, ROOT, lookups, read, temporary, write
from .prompt_seal import AUTHORS, PROTOCOL, digest, read_verified
from .vectors import original

OUT = ROOT / "local"
SEAL = HERE / "local-lock.json"
FILES = (
    "statement_search",
    "channel_search",
    "retrieval",
    "examples",
    "lookup",
    "mcp",
    "design_mcp",
)
ARMS = ("published", "candidate")


def signature():
    return dict(
        authors=AUTHORS,
        plan=PROTOCOL,
        code={
            name: digest((Path("src/funatlas/studio") / (name + ".py")).read_bytes())
            for name in FILES
        },
    )


def verify():
    if signature() != read(SEAL):
        raise ValueError("Frozen search code changed")


async def run(lib, prompts):
    output = {}
    async with Client(design_mcp.server(lib, None)) as client:
        for q, item in prompts.items():
            filters = dict(query=item["question"], genre=item["genre"], channel="players", limit=8)
            start = perf_counter()
            page = await client.call_tool("find_examples", {"filters": filters})
            elapsed = perf_counter() - start
            if page.is_error or not page.structured_content:
                raise ValueError(f"MCP failed on {q}")
            body = page.structured_content
            keys = [r["key"] for r in body["results"]]
            if len(keys) > 8 or len(keys) != len(set(keys)) or body["edition"] != lib.edition:
                raise ValueError("Incorrect result shape")
            if keys:
                details = await client.call_tool("inspect_evidence", body["inspect_evidence"])
                if details.is_error or not details.structured_content:
                    raise ValueError("Missing source")
                rows = details.structured_content["records"]
                if [r["key"] for r in rows] != keys:
                    raise ValueError("Inspection order changed")
                for r in rows:
                    key = r["key"]
                    if (
                        channel_of(lib.pack, key) not in {"review", "discussion"}
                        or r["statement"] != lib.pack.notes[key].statement
                        or r["game"] != lib.pack.listing(key).title
                        or r["genre"] != item["genre"]
                    ):
                        raise ValueError("Evidence mismatch")
            output[q] = dict(keys=keys, ms=round(elapsed * 1000, 3))
    return output


def panels(prompts, arms, pack):
    ids = {}
    for q in prompts:
        for key in chain.from_iterable(a[q]["keys"] for a in arms.values()):
            game = pack.listing(key).title
            note = pack.notes[key].statement
            code = digest(json.dumps([q, game, note]).encode())[:10]
            entry = ids.setdefault(code, dict(q=q, game=game, statement=note, keys=[]))
            if (entry["q"], entry["game"], entry["statement"]) != (q, game, note):
                raise ValueError("ID collision")
            if key not in entry["keys"]:
                entry["keys"].append(key)
    for side in ("left", "right"):
        order = sorted(prompts, key=lambda v: digest((side + v).encode()))
        for part in range(4):
            folder = OUT / f"{side}{part}"
            folder.mkdir(parents=True, exist_ok=True)
            cases = []
            for q in order[part::4]:
                rows = [
                    dict(id=c, game=v["game"], statement=v["statement"])
                    for c, v in ids.items()
                    if v["q"] == q
                ]
                rows.sort(key=lambda r: digest((side + r["id"]).encode()))
                cases.append(
                    dict(
                        question=prompts[q]["question"],
                        criterion=prompts[q]["criterion"],
                        items=rows,
                    )
                )
            write(folder / "panel.json", cases)
    return ids


def generate():
    verify()
    prompts = read_verified()
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "proof.json").exists():
        raise ValueError("Preserve the original comparison")
    with temporary() as lib:
        apps = [original(lib), lib]
        arms = {name: asyncio.run(run(a, prompts)) for name, a in zip(ARMS, apps, strict=True)}
        write(OUT / "lists.json", arms)
        ids = panels(prompts, arms, lib.pack)
        write(OUT / "records.json", ids)
        before, after = [lookups(a) for a in apps]
        saved = read(ROOT / "lookup-before.json")
        if any(before[q]["keys"] != v["keys"] for q, v in saved.items()):
            raise ValueError("Original index drift")
        write(OUT / "controls.json", dict(published=before, candidate=after))
        print("Tasks", len(prompts), "distinct items", len(ids))
        print("Controls verified", len(before))
        exclusive(
            OUT / "proof.json",
            dict(
                edition=lib.edition,
                revision=lib.pack.revision,
                files={
                    str(p.relative_to(OUT)): digest(p.read_bytes())
                    for p in sorted([*OUT.glob("*.json"), *OUT.glob("*/panel.json")])
                },
            ),
        )


def read_grades(folder):
    ids = {r["id"] for case in read(folder / "panel.json") for r in case["items"]}
    with (folder / "grades.tsv").open(encoding="utf8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames != ["id", "fit", "reason"]:
            raise ValueError("Wrong grade format")
        grades = {}
        for row in reader:
            key = row["id"]
            if (
                key in grades
                or key not in ids
                or row["fit"] not in {"direct", "partial", "none"}
                or not row["reason"].strip()
                or None in row
            ):
                raise ValueError(f"Invalid or duplicated vote {key}")
            grades[key] = row["fit"]
    if ids != grades.keys():
        raise ValueError(f"{folder} missing {sorted(ids - grades.keys())}")
    return grades


def paired(a, b):
    gains = sum(y and not x for x, y in zip(a, b, strict=True))
    losses = sum(x and not y for x, y in zip(a, b, strict=True))
    n = gains + losses
    return dict(
        n=len(a),
        before=sum(a),
        after=sum(b),
        gains=gains,
        losses=losses,
        ties=len(a) - n,
        sign_p=round(
            min(1.0, sum(comb(n, i) for i in range(min(gains, losses) + 1)) * 2 / 2**n), 6
        ),
    )


def score():
    verify()
    for name, value in read(OUT / "proof.json")["files"].items():
        if digest((OUT / name).read_bytes()) != value:
            raise ValueError("Readout changed")
    arms = read(OUT / "lists.json")
    ids = read(OUT / "records.json")
    ballots = [
        {k: v for p in range(4) for k, v in read_grades(OUT / f"{side}{p}").items()}
        for side in ("left", "right")
    ]
    if any(set(r) != set(ids) for r in ballots):
        raise ValueError("Incomplete masked reading")
    keys = {(entry["q"], k): c for c, entry in ids.items() for k in entry["keys"]}
    prompts = read_verified()
    out = {}
    for mode in ("direct", "useful", "first"):
        for size in (1, 3, 8):

            def qualifies(code, mode=mode):
                a, b = (side[code] for side in ballots)
                if mode == "first":
                    return a == "direct"
                if mode == "direct":
                    return a == b == "direct"
                return "none" not in {a, b}

            outcomes = [
                [any(qualifies(keys[q, k]) for k in arms[a][q]["keys"][:size]) for q in prompts]
                for a in ARMS
            ]
            out[f"{mode}@{size}"] = paired(*outcomes)
    out["judgments"] = len(ids)
    out["agreement"] = sum(ballots[0][k] == ballots[1][k] for k in ids)
    out["list_lengths"] = {a: dict(Counter(len(v["keys"]) for v in arms[a].values())) for a in ARMS}
    write(OUT / "score.json", out)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("seal", "generate", "score"))
    stage = parser.parse_args().phase
    if stage == "seal":
        exclusive(SEAL, signature())
    elif stage == "generate":
        generate()
    else:
        score()
