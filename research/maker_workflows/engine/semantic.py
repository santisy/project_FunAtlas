"""Blinded anchored versus semantic clients on a new set of player questions."""

import argparse
import asyncio
import csv
import tempfile
from itertools import product
from pathlib import Path
from random import Random
from secrets import token_hex

from funatlas.studio import snapshot
from research.evidence_loop.meter import exclusive

from . import agent_cases as client
from . import agent_panel, panels, semantic_draw
from .bench import HERE, ROOT, read
from .grades import require
from .panels import fingerprint
from .prompt_seal import ORDER, digest
from .replication import save

OUT = semantic_draw.OUT
LOCK = HERE / "semantic-lock.json"
PANEL = ROOT / "semantic-source"
AUTHORS = ("oak", "pine", "control")
ARMS = ("anchored", "semantic")
RULES = agent_panel.INSTRUCTIONS


def signature():
    client.verify()
    for name, stamp in read(OUT / "protocol.json").items():
        require(digest((HERE / name).read_bytes()) == stamp, "Study plan changed")
    require(
        semantic_draw.draw(snapshot.load().pack) == read(OUT / "targets.json"),
        "Changed control draw",
    )
    return dict(
        version=digest(client.LOCK.read_bytes()),
        protocol=digest((OUT / "protocol.json").read_bytes()),
        harness=digest(Path(__file__).read_bytes()),
        draw=digest((OUT / "targets.json").read_bytes()),
        authors={k: digest((OUT / k / "cases.tsv").read_bytes()) for k in AUTHORS},
        rules=fingerprint(RULES),
    )


def table(author, fields):
    with (OUT / author / "cases.tsv").open(encoding="utf8", newline="") as f:
        stream = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        rows = list(stream)
        require(stream.fieldnames == fields.split(), "Headers")
        for r in rows:
            require(
                None not in r and all(s and s.isprintable() for s in r.values()), "Invalid fields"
            )
    return rows


def tasks():
    require(read(LOCK) == signature(), "Changed method or data")
    rows = {}
    for author in AUTHORS[:-1]:
        group = table(author, "genre kind question criterion")
        require(
            [(x["genre"], x["kind"]) for x in group]
            == list(product(ORDER, ("action", "opinion", "interface"))),
            "Case balance",
        )
        for i, r in enumerate(group, 1):
            rows[f"{author[0]}{i:02}"] = dict(r, stratum="free")
    for r, s in zip(
        table("control", "id question criterion altered changed_criterion"),
        read(OUT / "targets.json"),
        strict=True,
    ):
        code = r["id"]
        require(code == s["id"], "Changed control id")
        rows[code] = dict(
            genre=s["genre"],
            stratum="target",
            question=r["question"],
            criterion=r["criterion"],
            target=s["key"],
        )
        rows["x" + code[1:]] = dict(
            genre=s["genre"],
            stratum="edit",
            question=r["altered"],
            criterion=r["changed_criterion"],
        )
    require(len({x["question"].lower().strip() for x in rows.values()}) == 60, "Repeated question")
    return rows


async def collect(items):
    results = {}
    with tempfile.TemporaryDirectory(prefix="funatlas-matching-") as home:
        async with client.stdio(Path(home)) as c:
            status = await client.call(c, "dataset_status")
            require(status["edition"] == client.first.EDITION, "Wrong installation")
            available = {t.name for t in (await c.list_tools()).tools}
            require("prepare_evidence" not in available, "Expected local tools")
            for i, (q, t) in enumerate(items.items()):
                methods = {}
                for match in ARMS[:: 1 if i % 2 == 0 else -1]:
                    params = dict(
                        query=t["question"],
                        genre=t["genre"],
                        channel="players",
                        limit=8,
                        match=match,
                    )
                    reply = await client.call(c, "find_examples", filters=params)
                    keys = [x["key"] for x in reply["results"]]
                    require(
                        len(keys) == len(set(keys)) <= 8 and reply["edition"] == status["edition"],
                        "Bad list",
                    )
                    args = reply["inspect_evidence"]
                    require(
                        args == (dict(edition=reply["edition"], keys=keys) if keys else None),
                        "Bad link",
                    )
                    records = (
                        (await client.call(c, "inspect_evidence", **args))["records"]
                        if keys
                        else []
                    )
                    cards = []
                    for doc, row in zip(records, reply["results"], strict=True):
                        require(
                            (doc["key"], doc["statement"]) == (row["key"], row["statement"])
                            and doc["genre"] == t["genre"]
                            and doc["source"] in {"discussion", "review"},
                            "Different scope",
                        )
                        cards.append(
                            {
                                k: doc.get(k)
                                for k in ("game", "statement", "limit", "source", "early_access")
                            }
                        )
                    methods[match] = dict(keys=keys, cards=cards, digest=fingerprint(reply))
                results[q] = methods
                print(q, flush=True)
    save(OUT / "results.json", results)


def assign(items, seed):
    results = read(OUT / "results.json")
    rng = Random(seed)
    packets = [[] for _ in range(6)]
    mapping = {}
    free = [q for q, t in items.items() if t["stratum"] == "free"]
    rng.shuffle(free)
    for i, q in enumerate(free + sorted(set(items) - set(free))):
        j = (i if q in free else int(q[1:]) - 1 + (2 if q[0] == "x" else 0)) % 6
        worker = [j, (j + (3 if q in free else 1)) % 6]
        # Alternate the direction, preserving exact per-worker and stratum balance.
        if (i // 6) % 2:
            worker.reverse()
        seen = {}
        for a, index in zip(ARMS, worker, strict=True):
            accounts = results[q][a]["cards"]
            key = fingerprint(accounts)
            if key not in seen:
                code = f"{rng.getrandbits(48):012x}"
                require(code not in mapping, "Identity collision")
                seen[key] = code
                mapping[code] = dict(q=q, arms=[], client=index)
                packets[index].append(
                    dict(
                        id=code,
                        question=items[q]["question"],
                        genre=items[q]["genre"],
                        accounts=accounts,
                    )
                )
            mapping[seen[key]]["arms"].append(a)
    for packet in packets:
        rng.shuffle(packet)
        ids = [mapping[t["id"]]["q"] for t in packet]
        require(
            len(ids) == len(set(ids))
            and not any("x" + q[1:] in ids for q in ids if q.startswith("t")),
            "Client contamination",
        )
    return mapping, [dict(items=items, instructions=RULES) for items in packets]


def issue(items):
    seed = token_hex(32)
    mapping, blocks = assign(items, seed)
    for index, block in enumerate(blocks):
        folder = OUT / str(index)
        folder.mkdir(exist_ok=True)
        exclusive(folder / "packet.json", block)
    exclusive(
        OUT / "deal.json",
        dict(seed=seed, mapping=mapping, results=fingerprint(read(OUT / "results.json"))),
    )
    print("Client tasks", [len(x["items"]) for x in blocks])


def submissions(items):
    seal = read(OUT / "deal.json")
    mapping, blocks = assign(items, seal["seed"])
    results = read(OUT / "results.json")
    require(
        mapping == seal["mapping"] and seal["results"] == fingerprint(results), "Changed assignment"
    )
    data = {q: {} for q in items}
    for i, block in enumerate(blocks):
        folder = OUT / str(i)
        require(read(folder / "packet.json") == block, "Packet mismatch")
        expected = {item["id"] for item in block["items"]}
        rows = table(str(i), "id fit record answer")
        for row in rows:
            expected.remove(row["id"])
            grant = mapping[row["id"]]
            q = grant["q"]
            for a in grant["arms"]:
                k = int(row["record"])
                options = results[q][a]
                require(
                    0 <= k <= len(options["keys"]) and (k == 0) == (row["fit"] == "unresolved"),
                    "Record selection",
                )
                require(
                    row["fit"] in {"direct", "related", "unresolved"}
                    and 1 <= len(row["answer"].split()) <= 60,
                    "Client output",
                )
                data[q][a] = dict(
                    record=options["keys"][k - 1] if k else None,
                    answer=row["answer"],
                    fit=row["fit"],
                )
        require(not expected, "Missing submissions")
    return data


def display(items):
    data = submissions(items)
    records = panels.documents()
    prompts = {q: {k: r[k] for k in ("question", "criterion")} for q, r in items.items()}
    texts = {}
    for q, arms in data.items():
        texts[q] = {}
        for method, t in arms.items():
            key = t["record"]
            cited = [dict(key=key, excerpt=records[key]["statement"])] if key else []
            status = "explanation" if t["fit"] == "direct" else "insufficient"
            texts[q][method] = panels.present(
                dict(answer=t["answer"], status=status, references=cited), records
            )
    return prompts, texts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("lock", "run", "issue", "check", "panel", "score"))
    opt = ap.parse_args().action
    if opt == "lock":
        exclusive(LOCK, signature())
    else:
        items = tasks()
        if opt == "run":
            asyncio.run(collect(items))
        elif opt == "issue":
            issue(items)
        elif opt == "check":
            print("Validated", len(submissions(items)))
        elif opt == "panel":
            panels.masked(PANEL, *display(items), "source")
        else:
            panels.score(PANEL, "source")
