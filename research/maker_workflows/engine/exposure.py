"""Compare actual local views of free questions with the hosted answer windows."""

import argparse
import asyncio
import tempfile
from pathlib import Path
from random import Random

from mcp import Client

from funatlas.studio import design_mcp, snapshot
from research.evidence_loop.meter import exclusive

from . import agent_cases as ac
from . import agent_panel, confirmation
from .bench import HERE, ROOT, read, temporary
from .panels import fingerprint
from .prompt_seal import digest
from .replication import save

OUT = ROOT / "exposure"
LOCK = HERE / "exposure-lock.json"
SPLITS = 6
SIDES = ("a", "b")


def population():
    cases = {k: v for k, v in ac.cases().items() if v["stratum"] == "free"}
    if len(cases) != 42:
        raise ValueError("Unexpected free questions")
    for group in ("replicate", "bridge"):
        path = ROOT / group
        tasks = read(path / "tasks.json")
        for code, marks in read(path / "retrieval.json")["cases"].items():
            q = group[0] + code
            t = tasks[code]
            if t["kind"] != "target" or q in cases:
                raise ValueError("Invalid target")
            cases[q] = dict(t, study=group, stratum="target", target=marks["target"])
    if len(cases) != 78:
        raise ValueError("Incomplete population")
    return cases


def signature():
    ac.verify()
    return dict(
        agent_lock=digest(ac.LOCK.read_bytes()),
        study=digest(Path(__file__).read_bytes()),
        plan=digest((HERE / "exposure-plan.md").read_bytes()),
        inputs=fingerprint(population()),
        records={
            k: digest((ROOT / k / "results.json").read_bytes())
            for k in ("confirm", "replicate", "bridge", "agent")
        },
        responses=fingerprint(agent_panel.solutions()),
        grades=digest((ROOT / "agent-source/scores.json").read_bytes()),
    )


def verify():
    if signature() != read(LOCK):
        raise ValueError("Changed comparison or historical results")


async def window(client, edition, method, params, genre):
    page = await ac.call(client, method, filters=params)
    keys = [r["key"] for r in page["results"]]
    if page["edition"] != edition or len(keys) > 8 or len(set(keys)) != len(keys):
        raise ValueError("Invalid window")
    args = page["inspect_evidence"]
    if args != (dict(edition=edition, keys=keys) if keys else None):
        raise ValueError("Invalid inspection request")
    rows = (await ac.call(client, "inspect_evidence", **args))["records"] if args else []
    for sent, r in zip(page["results"], rows, strict=True):
        if (
            (sent["key"], sent["statement"]) != (r["key"], r["statement"])
            or r["genre"] != genre
            or r["source"] not in {"review", "discussion"}
        ):
            raise ValueError("Inspection mismatch")
    return keys, page


def filters(row):
    return dict(query=row["question"], genre=row["genre"], channel="players", limit=8)


async def collect():
    verify()
    tasks = population()
    reference = read(ac.OUT / "results.json")
    hosted = {
        name: read(ROOT / name / "results.json") for name in ("confirm", "replicate", "bridge")
    }
    picked = agent_panel.solutions()
    output = {}
    with temporary() as lib:
        pack = lib.pack
        async with Client(design_mcp.server(lib, None)) as local:
            for q, item in tasks.items():
                keys, _ = await window(
                    local, lib.edition, "find_examples", filters(item), item["genre"]
                )
                output[q] = dict(windows=dict(text=keys))
    print("Text", len(output), flush=True)
    with tempfile.TemporaryDirectory(prefix="funatlas-exposure-") as home:
        async with ac.stdio(Path(home)) as client:
            version = await ac.call(client, "dataset_status")
            edition = version["edition"]
            if edition != ac.first.EDITION or version["dataset"] != pack.revision:
                raise ValueError("Wrong snapshot")
            for q, item in tasks.items():
                windows = output[q]["windows"]
                params = filters(item)
                genre = item["genre"]
                for method, name in ac.ARMS.items():
                    keys, page = await window(client, edition, name, params, genre)
                    if q in reference and fingerprint(page) != reference[q][method]["digest"]:
                        raise ValueError("Original packet changed")
                    windows[method] = keys
                    if method == "hybrid":
                        nxt = page["next_page"]
                        more = (await window(client, edition, name, nxt, genre))[0] if nxt else []
                        windows["two_pages"] = keys + more
                windows["semantic"] = (
                    await window(
                        client, edition, "find_examples", dict(params, match="semantic"), genre
                    )
                )[0]
                if item["stratum"] == "free":
                    cited = {k: [x["key"]] if x["key"] else [] for k, x in picked[q].items()}
                    for arm, condition in (("hosted", "published"), ("trial", "candidate")):
                        data = hosted[item["study"]][q][condition]["turns"][0]["result"]
                        windows[arm] = data["retrieved"]
                        cited[arm] = [r["key"] for r in data["references"]]
                    if any(not set(keys) <= set(windows[a]) for a, keys in cited.items()):
                        raise ValueError("Citation outside matching window")
                    output[q]["cited"] = cited
                for keys in windows.values():
                    if len(keys) != len(set(keys)) or any(
                        pack.genres[pack.apps[k]] != genre
                        or pack.sources[pack.notes[k].source].channel
                        not in {"review", "discussion"}
                        for k in keys
                    ):
                        raise ValueError("Invalid producer scope")
                print(q, flush=True)
    OUT.mkdir(exist_ok=True, parents=True)
    save(OUT / "lists.json", output)


def packets():
    verify()
    pack = snapshot.load().pack
    cases = population()
    lists = read(OUT / "lists.json")
    if cases.keys() != lists.keys():
        raise ValueError("Unexpected keys")
    tasks = {q: r for q, r in cases.items() if r["stratum"] == "free"}
    ids = {}
    panels = {}
    for side in SIDES:
        seed = side + digest(LOCK.read_bytes())
        rng = Random(seed)
        order = sorted(tasks)
        rng.shuffle(order)
        for part in range(SPLITS):
            panel = []
            for q in order[part::SPLITS]:
                groups = {}
                for key in sorted({k for window in lists[q]["windows"].values() for k in window}):
                    mark = (pack.listing(key).title, pack.notes[key].statement)
                    groups.setdefault(mark, []).append(key)
                items = []
                for (game, text), keys in groups.items():
                    code = f"{rng.getrandbits(40):010x}"
                    if code in ids:
                        raise ValueError("Collision")
                    ids[code] = dict(q=q, keys=keys, side=side)
                    items.append(dict(id=code, game=game, statement=text))
                rng.shuffle(items)
                panel.append(
                    dict(
                        question=tasks[q]["question"], criterion=tasks[q]["criterion"], items=items
                    )
                )
            panels[f"{side}{part}"] = panel
    return panels, ids


def issue():
    panels, ids = packets()
    for name, block in panels.items():
        (OUT / name).mkdir(exist_ok=True)
        save(OUT / name / "panel.json", block)
        print(name, len(block), sum(len(r["items"]) for r in block))
    save(OUT / "map.json", ids)


def ballots():
    panels, ids = packets()
    if read(OUT / "map.json") != ids:
        raise ValueError("Changed identities")
    votes = {s: {} for s in SIDES}
    for name, block in panels.items():
        if read(OUT / name / "panel.json") != block:
            raise ValueError("Corrupt panel")
        for code, fit in confirmation.read_grades(OUT / name).items():
            row = ids[code]
            votes[row["side"]][code] = fit
    if set.union(*(set(rows) for rows in votes.values())) != set(ids):
        raise ValueError("Incomplete grades")
    return ids, votes


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("task", choices=("lock", "collect", "issue", "check"))
    task = ap.parse_args().task
    if task == "lock":
        exclusive(LOCK, signature())
    elif task == "collect":
        asyncio.run(collect())
    elif task == "issue":
        issue()
    else:
        print(len(ballots()[0]))
