"""Counterbalanced client tasks and independent views of the advice and the cited observations."""

import csv
from random import Random

from .cohort import fingerprint, immutable, read, require
from .transfer_mcp import SOURCES, exposures
from .transfer_plan import BASE
from .transfer_text import ADVICE, EVIDENCE, MAKE

ARMS = ("U", "A", "B", "P")
CLIENTS = BASE / "clients"
PANELS = {"advice": ADVICE, "evidence": EVIDENCE}
HEADER = ["id", "proposal", "test", "cite", "link"]


def write(path, text):
    if not path.exists():
        path.write_text(text + "\n", "utf8")
    require(path.read_text(encoding="utf8") == text + "\n", "Unexpected instructions")


def read_table(path, header, expected):
    with path.open(encoding="utf8", newline="") as f:
        rows = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        values = list(rows)
        require(rows.fieldnames == header, f"{path.parent.name} header")
    require(
        len(values) == len(expected) and {v["id"] for v in values} == set(expected),
        f"{path.parent.name} coverage",
    )
    for r in values:
        require(
            None not in r and all(s and s.isprintable() for s in r.values()),
            f"{path.parent.name} fields",
        )
    return values


def assign(tasks, source):
    sampled = exposures(tasks)
    require(len(sampled) == 36 and set(sampled) == set(source), "Transfer inputs missing")
    rng = Random(fingerprint(["transfer", list(sampled)]))
    order = list(sampled)
    rng.shuffle(order)
    log = {}
    for i in range(3):
        group = order[i::3]
        codes = list(ARMS)
        rng.shuffle(codes)
        for j in range(len(codes)):
            deck = [(q, codes[(j + k) % len(codes)]) for k, q in enumerate(group)]
            rng.shuffle(deck)
            folder = CLIENTS / f"batch{len(log) + 1:02}"
            panel = []
            ids = {}
            for pos, (q, arm) in enumerate(deck, 1):
                code = f"w{pos:02}"
                ids[code] = [q, arm]
                records = source[q][arm]["records"]
                require(len(records) <= {"U": 0, "A": 8, "B": 8, "P": 32}[arm], "Excess context")
                panel.append(
                    dict(
                        id=code,
                        genre=sampled[q]["genre"],
                        question=sampled[q]["question"],
                        reports={str(k): r for k, r in enumerate(records, 1)},
                    )
                )
            immutable(folder / "panel.json", panel)
            write(folder / "brief.txt", MAKE)
            log[folder.name] = ids
    require(
        sorted(tuple(pair) for g in log.values() for pair in g.values())
        == sorted((q, a) for q in sampled for a in ARMS),
        "Duplicate or lost case",
    )
    immutable(CLIENTS / "ids.json", log)
    return log


def parse(r, count):
    require(r["proposal"] != "-" and r["test"] != "-", "Missing advice")
    require(sum(len(r[key].split()) for key in ("proposal", "test")) <= 115, "Advice too long")
    chosen = [] if r["cite"] == "-" else r["cite"].split(",")
    require(
        set(chosen) <= {str(i) for i in range(1, count + 1)}
        and len(set(chosen)) == len(chosen) <= 2,
        "Bad citation",
    )
    require(
        (r["link"] != "-") == bool(chosen) and len(r["link"].split()) <= 60,
        "Link required with citation, 60 words at most",
    )
    return dict(
        proposal=r["proposal"],
        test=r["test"],
        cite=[int(i) for i in chosen],
        link=None if not chosen else r["link"],
    )


def collect(tasks):
    source = read(SOURCES)
    log = assign(tasks, source)
    output = {a: {} for a in ARMS}
    for folder, ids in log.items():
        table = read_table(CLIENTS / folder / "proposals.tsv", HEADER, ids)
        for r in table:
            q, a = ids[r["id"]]
            try:
                output[a][q] = parse(r, len(source[q][a]["records"]))
            except ValueError as error:
                raise ValueError(folder + " " + r["id"] + " " + str(error)) from None
    immutable(CLIENTS / "proposals.json", output)
    return output


def view(tasks, answers, study):
    source = read(SOURCES)
    keep = {}
    for q in exposures(tasks):
        keep[q] = {}
        for a in ARMS:
            reply = answers[a][q]
            record = {k: reply[k] for k in ("proposal", "test")}
            if study == "evidence":
                if not reply["cite"]:
                    continue
                record.update(
                    link=reply["link"],
                    observations=[source[q][a]["records"][n - 1] for n in reply["cite"]],
                )
            ident = fingerprint(record)
            keep[q].setdefault(ident, dict(visible=record, arms=[]))["arms"].append(a)
    return keep


def blind(tasks, answers):
    layout = {}
    for study, text in PANELS.items():
        rows = view(tasks, answers, study)
        for assessor in ("one", "two"):
            seed = Random(fingerprint([study, assessor, sorted(rows)]))
            order = list(rows)
            seed.shuffle(order)
            for i in (0, 1):
                ids = {}
                panel = []
                for q in order[i::2]:
                    choices = list(rows[q])
                    seed.shuffle(choices)
                    visible = {}
                    for ident in choices:
                        key = f"v{len(ids) + 1:03}"
                        ids[key] = [q, rows[q][ident]["arms"]]
                        visible[key] = rows[q][ident]["visible"]
                    if visible:
                        panel.append(
                            dict(
                                question=tasks[q]["question"],
                                criterion=tasks[q]["criterion"],
                                answers=visible,
                            )
                        )
                folder = BASE / study / (assessor + str(i))
                immutable(folder / "panel.json", panel)
                write(folder / "rubric.txt", text)
                immutable(folder.parent / (folder.name + "-ids.json"), ids)
                layout[folder] = (study, assessor, ids)
    return layout
