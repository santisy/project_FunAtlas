"""Paired design clients with the same game, question and previous suggestion."""

import argparse
import asyncio
import csv
import io
import tempfile
from pathlib import Path
from random import Random
from secrets import token_hex

from mcp.types import TextContent

from funatlas.studio.review_prompts import REVIEW, Brief
from research.evidence_loop.meter import exclusive

from .agent_cases import stdio
from .bench import HERE, ROOT, read
from .panels import fingerprint, masked, score
from .prompt_seal import ORDER, digest
from .replication import save

NAME = "decision"
OUT = ROOT / NAME
AUTHORS = ("red", "blue")
LOCK = HERE / "decision-lock.json"
PLAN = "95fad42f1e34ae56e7df924df023346f69444ee6df1171f7a256ecabb5c93e8b"
PROMPT = "6915f5d487b5e48781a3012afb2d694cc7f857c85aeea4448a72cf28d086c863"
ARMS = ("base", "review")
GROUPS = {"initial": "design", "revision": "followup", "earlier": "followup"}
TASK = """Respond to each independent game maker. Use only their game information. Answer the latest request, respecting the live rules, prior question and any correction. Propose one feasible change, two competing predictions for the same voluntary choice and a comparable test with a concrete reversal observation. On follow-ups explain why the previous suggestion holds or changes. Respond in plain English for a person building the game. No reasoning transcript. At most 180 words per response. TSV columns id and answer, no internal tabs or newlines."""
FIELDS = [
    "genre",
    "brief",
    "question",
    "prior",
    "observation",
    "followup",
    "first_criterion",
    "second_criterion",
]


def file(a):
    return ROOT / "decision-authors" / a / "cases.tsv"


def signature():
    if (
        digest((HERE / "decision-plan.md").read_bytes()) != PLAN
        or digest(Path("src/funatlas/studio/review_prompts.py").read_bytes()) != PROMPT
    ):
        raise ValueError("Updated protocol or user-facing review")
    return dict(
        plan=PLAN,
        prompt=PROMPT,
        authors={a: digest(file(a).read_bytes()) for a in AUTHORS},
        replication={
            k: digest((ROOT / "replicate" / (k + ".json")).read_bytes())
            for k in ("tasks", "results")
        },
        drivers={
            m: digest((HERE / (m + ".py")).read_bytes()) for m in ("panels", "decision_client")
        },
    )


def tasks():
    if read(LOCK) != signature():
        raise ValueError("Different client experiment")
    rows = {}
    for a in AUTHORS:
        reader = csv.DictReader(
            io.StringIO(file(a).read_text()), delimiter="\t", quoting=csv.QUOTE_NONE
        )
        for i, (genre, r) in enumerate(zip(ORDER, reader, strict=True), 1):
            if (
                reader.fieldnames != FIELDS
                or None in r
                or any(not x.strip() for x in r.values())
                or genre != r["genre"]
            ):
                raise ValueError("Invalid maker input")
            for follow in [False, True]:
                q = ("r" if follow else "i") + a[0] + str(i)
                data = dict(brief=r["brief"], question=r["question"])
                if follow:
                    data.update(
                        previous_question=r["question"],
                        previous_suggestion=r["prior"],
                        observation=r["observation"],
                        question=r["followup"],
                    )
                rows[q] = dict(
                    group="revision" if follow else "initial",
                    genre=genre,
                    material=Brief(**data).model_dump(exclude_defaults=True),
                    criterion=r["second_criterion" if follow else "first_criterion"],
                )
    base = read(ROOT / "replicate" / "results.json")
    for q, t in read(ROOT / "replicate" / "tasks.json").items():
        if t["kind"] != "design":
            continue
        earlier = base[q]["published"]["turns"][0]["result"]["answer"]
        data = Brief(
            brief=t["brief"],
            previous_question=t["question"],
            previous_suggestion=earlier,
            observation=t["observation"],
            question=t["followup"],
        )
        rows[q] = dict(
            group="earlier",
            genre=t["genre"],
            material=data.model_dump(exclude_defaults=True),
            criterion=t["criterion"],
        )
    if len(rows) != 36:
        raise ValueError("Unbalanced")
    return rows


async def relay(items):
    with tempfile.TemporaryDirectory(prefix="funatlas-prompt-") as home:
        async with stdio(Path(home)) as client:
            if "review_design_decision" not in [
                x.name for x in (await client.list_prompts()).prompts
            ]:
                raise ValueError("Missing review")
            msgs = {}
            for q, t in items.items():
                args = t["material"]
                answer = await client.get_prompt("review_design_decision", args)
                (msg,) = answer.messages
                expected = REVIEW + "\n\n" + Brief(**args).material()
                if (
                    msg.role != "user"
                    or not isinstance(msg.content, TextContent)
                    or msg.content.text != expected
                ):
                    raise ValueError("Did not relay the public prompt")
                msgs[q] = msg.content.text
    return msgs


def split(items, replies, seed):
    rng = Random(seed)
    out = {}
    groups = list(range(6))
    rng.shuffle(groups)
    packets = [dict(instructions="", items=[]) for _ in range(6)]
    keys = {g: [q for q, t in items.items() if t["group"] == g] for g in GROUPS}
    for name in ("initial", "earlier"):
        rng.shuffle(keys[name])
    keys["revision"] = [q.replace("i", "r", 1) for q in keys["initial"]]
    for arm in ARMS:
        for g, qs in keys.items():
            for i, q in enumerate(qs):
                part = groups[3 * ARMS.index(arm) + (i + int(g == "revision")) % 3]
                code = f"{rng.getrandbits(48):012x}"
                guidance, data = replies[q].rsplit("\n\n", 1)
                if code in out or data != Brief(**items[q]["material"]).material():
                    raise ValueError("Changed input or collision")
                out[code] = dict(q=q, arm=arm, part=part)
                packets[part]["instructions"] = TASK + (
                    "\n\n" + guidance if arm == "review" else ""
                )
                packets[part]["items"].append(dict(id=code, **items[q]["material"]))
    for packet in packets:
        rng.shuffle(packet["items"])
        ids = [out[r["id"]]["q"] for r in packet["items"]]
        if len(ids) != 12 or any(q.startswith("i") and "r" + q[1:] in ids for q in ids):
            raise ValueError("Cross-contamination")
    return out, packets


def issue(items):
    OUT.mkdir(exist_ok=True)
    replies = asyncio.run(relay(items))
    save(OUT / "relay.json", replies)
    if (OUT / "deal.json").exists():
        frozen = read(OUT / "deal.json")
        seed = frozen["seed"]
    else:
        seed = token_hex(32)
    mapping, packets = split(items, replies, seed)
    for i, packet in enumerate(packets):
        folder = OUT / str(i)
        folder.mkdir(exist_ok=True)
        save(folder / "packet.json", packet)
    save(OUT / "deal.json", dict(seed=seed, inputs=fingerprint(items), mapping=mapping))
    print("Verified client inputs", len(mapping), [len(v["items"]) for v in packets])


def responses(items):
    frozen = read(OUT / "deal.json")
    mapping, packets = split(items, read(OUT / "relay.json"), frozen["seed"])
    if frozen["mapping"] != mapping or frozen["inputs"] != fingerprint(items):
        raise ValueError("Changed assignment")
    data = {q: {} for q in items}
    for i, packet in enumerate(packets):
        folder = OUT / str(i)
        if read(folder / "packet.json") != packet:
            raise ValueError("Packet changed")
        with (folder / "answers.tsv").open(encoding="utf8") as f:
            lines = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            for line, expected in zip(lines, packet["items"], strict=True):
                if (
                    lines.fieldnames != ["id", "answer"]
                    or None in line
                    or line["id"] != expected["id"]
                ):
                    raise ValueError("Malformed reply")
                meta = mapping[line["id"]]
                text = line["answer"]
                if not text.isprintable() or not 1 <= len(text.split()) <= 180:
                    text = None
                data[meta["q"]][meta["arm"]] = text
    return data


def display(items, data, group):
    prompts = {
        q: {**r["material"], "criterion": r["criterion"]}
        for q, r in items.items()
        if r["group"] == group
    }
    return prompts, {q: data[q] for q in prompts}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("lock", "issue", "check", "panel", "score"))
    args = ap.parse_args()
    if args.command == "lock":
        exclusive(LOCK, signature())
        print("Frozen", digest(LOCK.read_bytes()))
    else:
        cases = tasks()
        if args.command == "issue":
            issue(cases)
        else:
            data = responses(cases)
            print(
                "Replies",
                len(data) * 2,
                "null",
                sum(not x for r in data.values() for x in r.values()),
            )
            for g, kind in GROUPS.items():
                folder = ROOT / (NAME + "-" + g)
                if args.command == "panel":
                    masked(folder, *display(cases, data, g), kind)
                elif args.command == "score":
                    print(g)
                    score(folder, kind)
