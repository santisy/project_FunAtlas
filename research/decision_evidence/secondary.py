"""Replay the two supplementary readings without importing the project or its raw archive."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from . import metrics
from .links.tabulate import stats

BASE = Path(__file__).parent
ROOT = BASE / "links"
COLUMNS = ("given", "alternative")
ARMS = ("selected", "unaided")


def require(flag, reason):
    if not flag:
        raise ValueError(reason)


def encode(v):
    return json.dumps(
        v, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(v):
    return sha256(encode(v)).hexdigest()


def rank(group, key):
    return digest(["funatlas-design-02", group, key])


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def table(path):
    result = {}
    for line in path.read_text(encoding="utf8").splitlines():
        i, row = line.split("\t", 1)
        require(int(i) not in result, "Duplicate worksheet slot")
        result[int(i)] = row
    return result


def contrast(rows, n=None):
    """Score actual and unused sources independently, preserving two-point changes."""
    deltas = []
    cells = Counter()
    for row in rows:
        flags = row["reader"] if n is None else row["echo"][str(n)]
        delta = 0
        for src in COLUMNS:
            for arm in ARMS:
                code = flags[src][arm]
                require(type(code) is (str if n is None else bool), "Bad contribution marker")
                used = int(code == "U" if n is None else code)
                cells[f"{src}_{arm}"] += used
                delta += used if (src == "given") == (arm == "selected") else -used
        deltas.append(dict(delta=delta, batch=row["batch"]))
    gains = sum(r["delta"] > 0 for r in deltas)
    losses = sum(r["delta"] < 0 for r in deltas)
    return dict(
        cells=dict(cells),
        n=len(rows),
        gains=gains,
        losses=losses,
        net=sum(r["delta"] for r in deltas) / len(rows),
        neutral=len(rows) - gains - losses,
        interval=metrics.cluster_interval(deltas, "batch"),
        sign=metrics.sign_test(gains, losses),
    )


def contribution(load):
    rows = load("influence")
    lock = load("influence-locks")
    reranking = load("followup")["discovery"]
    flags = set(json.loads((BASE / "lab/examples.json").read_bytes()))
    decisions = load("decisions")
    labels = BASE / "annotations/influence.tsv"
    annotations = table(labels)
    require(
        rows.keys() == reranking.keys() == decisions.keys() and len(rows) == 216,
        "Lost contribution slots",
    )
    order = []
    panel = []
    complete = []
    for q in sorted(rows, key=lambda q: rank("contribution-slot", q)):
        r = rows[q]
        d = decisions[q]
        k = reranking[q]["routes"]["review_literal"]["key"]
        expected = (
            "missing"
            if not d["intact"]
            else (
                "abstained"
                if not k
                else ("transport" if d["unaided"]["outcome"] == "missing" else "complete")
            )
        )
        eligible = bool(d["unseen"] and not d["independent"])
        require(
            r["status"] == expected
            and r["batch"] == d["batch"]
            and r["eligible"] == eligible
            and (q in flags) == r["exposed"]
            and r["arm"] == k
            and r["mixed_read"] == reranking[q]["sampled"],
            "Contribution inclusion",
        )
        if expected == "complete":
            require(r["alternative"] and r["alternative"] != k, "Missing reference alternative")
            complete.append(r)
        if not (expected == "complete" and eligible and q not in flags):
            require("mask" not in r and "reader" not in r, "Unplanned annotation")
            continue
        sources = sorted(COLUMNS, key=lambda s: rank("contribution-reference", [q, s]))
        writers = sorted(ARMS, key=lambda w: rank("contribution-action", [q, w]))
        order.append((q, sources, writers))
        num = len(order)
        kind, marks, why = annotations[num].split("\t")
        require(
            why.strip()
            and r["comparison"] == kind
            and r["mask"] == num
            and re.fullmatch("[UEX-]{4}", marks)
            and marks == "".join(r["reader"][s][w] for s in sources for w in writers),
            "Unblinding mismatch",
        )
        panel.append(r)
    require(
        len(annotations) == len(panel) == 43 and len(complete) == 144, "Contribution population"
    )
    before = lock["before"]
    require(
        before["order"] == digest(order)
        and before["method"] == file_hash(BASE / "influence.py")
        and before["plan"] == file_hash(BASE / "influence.md")
        and lock["after"] == dict(labels=file_hash(labels), output=digest(rows)),
        "Changed reading lock",
    )
    report = dict(
        slots=dict(Counter(r["status"] for r in rows.values())),
        eligible=dict(Counter(r["status"] for r in rows.values() if r["eligible"])),
        all_codes={
            s + "_" + w: dict(Counter(r["reader"][s][w] for r in panel))
            for s in COLUMNS
            for w in ARMS
        },
        same_role=sum(r["same_role"] for r in complete),
        changes=dict(Counter(r["comparison"] for r in panel)),
        panel=contrast(panel),
        stricter=contrast([r for r in panel if not r["mixed_read"]]),
        echo={str(n): contrast(complete, n) for n in (2, 3, 4)},
    )
    require(report == load("contribution"), "Contribution table")
    return len(panel)


def matches(load):
    grades = load("link-grades")
    lock = load("link-locks")
    summary = stats(grades)
    require(summary == load("links") and digest(summary) == lock["summaries"], "Match totals")
    titles = defaultdict(list)
    for key, r in grades.items():
        titles[r["app"]].append(key)
    cells = {}
    isolated = []
    first, second = table(ROOT / "first.tsv"), table(ROOT / "second.tsv")
    games = sorted(titles, key=lambda app: rank("link-game", app))
    require(len(first) == len(games) == 181, "Title census")
    for i, app in enumerate(games, 1):
        rules = sorted(titles[app], key=lambda k: rank("link-rule", k))
        players = sorted(grades[rules[0]]["codes"], key=lambda k: rank("link-player", k))
        col = {k: str(j) for j, k in enumerate(players, 1)}
        for j, k in enumerate(rules, 1):
            row = grades[k]
            require(
                row["title"] == i and row["col"] == col and row["row"] == j,
                "Changed worksheet order",
            )
            require(
                row["order"]["fixed"]
                == sorted(players, key=lambda p: rank("link-control", [k, p])),
                "Changed random order",
            )
        marked = {}
        for entry in [] if first[i] == "-" else first[i].split():
            n, value = entry.split(".")
            for j in value[1:].split(","):
                pair = (rules[int(n) - 1], players[int(j) - 1])
                require(pair not in marked and value[0] in "ARQ", "Duplicate first mark")
                marked[pair] = value[0]
        others = [(r, p) for r in rules for p in players if (r, p) not in marked]
        others.sort(key=lambda k: rank("link-contrast", k))
        isolated.extend([*marked, *others[: max(1, len(marked))]])
        cells.update(marked)
    isolated.sort(key=lambda k: rank("link-alone", k))
    expected = {(r, p): str(i) for i, (r, p) in enumerate(isolated, 1)}
    require(len(second) == len(expected) == 1258, "Isolated pair census")
    for r, v in grades.items():
        for p, code in v["codes"].items():
            key = (r, p)
            number = int(expected[key]) if key in expected else None
            require(
                v["isolated"].get(p) == number
                and code == cells.get(key, "-") + second.get(number, "?"),
                "Changed reading",
            )
    file = lock["method"]
    require(
        digest({k: r["order"] for k, r in grades.items()}) == lock["before"]["orders"]
        and sha256(encode(file) + b"\n").hexdigest() == lock["before"]["version"]
        and file["inventory"] == file_hash(ROOT / "inventory.py")
        and lock["plan"] == file["plan"] == file_hash(ROOT / "plan.md")
        and file["edition"] == lock["edition"] == load("commitments")["edition"]
        and lock["first_pass"]["first"] == file_hash(ROOT / "first.tsv")
        and lock["second"] == file_hash(ROOT / "second.tsv")
        and lock["tabulation"] == file_hash(ROOT / "tabulate.py")
        and digest(grades) == lock["sheets"],
        "Unverified retrieval or reading inputs",
    )
    return grades


def admission(load, grades):
    audit, pack = load("link-review"), load("connections")
    edition = load("commitments")["edition"]
    require(audit["edition"] == pack["edition"] == edition, "Unknown release")
    pairs = sorted(
        ((r, p) for r, v in grades.items() for p, code in v["codes"].items() if code == "AA"),
        key=lambda pair: rank("admit-pair", pair),
    )
    keys = sorted({k for pair in pairs for k in pair}, key=lambda k: rank("admit-member", k))
    codes = table(ROOT / "support.tsv")
    holds = table(ROOT / "holds.tsv")
    support = audit["support"]
    require(
        len(keys) == len(codes) == len(support) == 273 and len(pairs) == len(audit["cases"]) == 184,
        "Link pool",
    )
    require(holds.keys() == {i for i, v in codes.items() if v in {"X", "H"}}, "Unexpected holds")
    for i, k in enumerate(keys, 1):
        s = support[k]
        require(
            s["grade"] == codes[i]
            and s["slot"] == i
            and s["reason"] == holds.get(i)
            and re.fullmatch(r"[a-f0-9]{64}", s["witness"]),
            "Support grades",
        )
    eligible = {i: t for i, t in enumerate(pairs, 1) if all(support[k]["grade"] == "S" for k in t)}
    permitted = table(ROOT / "operations.tsv")
    require(eligible.keys() == permitted.keys(), "Qualified pool")
    members = set()
    links = []
    for i, (r, p) in enumerate(pairs, 1):
        mark = permitted.get(i, "-\tsource")
        keep = not mark.startswith("-\t")
        row = dict(
            slot=i,
            rule=r,
            player=p,
            operation=mark if keep else None,
            hold=None if keep else mark[2:],
        )
        require(row == audit["cases"][i - 1], "Operation decision")
        if not keep:
            continue
        rule = pack["cards"][r]
        player = pack["cards"][p]
        require(
            rule["app"] == player["app"] == grades[r]["app"]
            and rule["game"] == player["game"]
            and rule["document"] != player["document"]
            and rule["attribution"]
            and rule["link"].startswith("https://en.wikipedia.org/w/index.php?oldid="),
            "Incorrect game or attribution",
        )
        for role, key, item in (("rule", r, rule), ("player", p, player)):
            require(
                item["role"] == role
                and item["dataset"] == edition
                and item["source"]["key"] == key
                and item["original_span"]["sha256"] == support[key]["witness"]
                and (item["channel"] != "review" or item["link"] is None),
                "Unexpected source",
            )
            members.add(key)
        stamp = digest(["funatlas-operation-v1", edition, mark, rule["source"], player["source"]])
        links.append(
            dict(rule=r, player=p, slot=i, operation=mark, receipt=stamp, genre=grades[r]["genre"])
        )
    require(
        pack["links"] == links
        and members == pack["cards"].keys()
        and digest(pack) == audit["links"],
        "Unbound connection",
    )
    method = audit["method"]
    require(
        method["slots"] == digest(eligible)
        and all(
            method[f] == file_hash(ROOT / path)
            for f, path in [
                ("holds", "holds.tsv"),
                ("support", "support.tsv"),
                ("reader", "support.py"),
                ("protocol", "admission.md"),
            ]
        )
        and audit["compiler"] == file_hash(ROOT / "admit.py")
        and audit["operations"] == file_hash(ROOT / "operations.tsv"),
        "Changed admission protocol",
    )
    return len(links)


def clients(load):
    """Reconcile the scripted interactions against the exported records and objective checks."""
    source = load("connections")
    pairs = {c["receipt"]: c for c in source["links"]}
    tape = load("mcp-linked")
    require(
        len(tape) == 20
        and [i for i, r in enumerate(tape) if r["result"].get("error")] == [3, 7, 8, 14],
        "Linked transport expectations",
    )
    version = tape[0]["result"]["revision"]
    require([i for i, r in enumerate(tape) if r["client"] == 2] == [15, 16], "Separate clients")
    found = tape[1]["result"]
    require(
        tape[16]["result"] == found
        and not tape[15]["result"]["reports"]
        and not tape[15]["result"]["challenged"]
        and not tape[15]["result"].get("brief"),
        "Cross-session change",
    )
    (group,) = found["groups"]
    rule = group["rule"]["source"]["key"]
    accounts = group["accounts"]
    require(
        found["library"] == digest(source)
        and len(accounts) == 5
        and {row["connection"] for row in accounts}
        == {h for h, v in pairs.items() if v["rule"] == rule},
        "Lost account in a rule group",
    )
    for row in accounts:
        c = pairs[row["connection"]]
        card = source["cards"][c["player"]]
        require(
            row["operation"] == c["operation"]
            and row["limitation"] == card["limitation"]
            and all(card[k] == v for k, v in row["player"].items()),
            "Mismatched player",
        )
    opened = {}
    for i in (2, 4, 5, 6):
        entry = tape[i]["result"]
        k = entry["source"]["key"]
        require(
            entry == source["cards"][k] and tape[i]["arguments"]["source"] == entry["source"],
            "Wrong citation in transcript",
        )
        opened[k] = entry["source"]
    for i in (9, 10):
        request = tape[i]["arguments"]["change"]
        # The client omits empty optional fields. The typed server serializes both.
        item = request["submission"]
        submission = {"replaces": None, **item, "examples": {"artifact": None, **item["examples"]}}
        target = tape[i]["result"]
        proposal = submission["idea"]
        require(
            {a["source"]["key"]: a["source"] for a in proposal["analogies"]} == opened
            and {rule} | {pairs[c]["player"] for c in request["connections"]} == set(opened)
            and {pairs[c]["rule"] for c in request["connections"]} == {rule}
            and submission["revision"] == version
            and submission["examples"]["origin"] == "hypothetical",
            "Provenance chain",
        )
        states = submission["examples"]["observations"]
        require([s["case"] for s in states] == ["empty", "partial", "full"], "Field cases")
        for s, n in zip(states, (0, 1, 4), strict=True):
            require(
                s["given"]["standing"] == dict(value=n, unit="crops")
                and s["candidate"]["kept"] == dict(value=n if i == 10 else 0, unit="crops")
                and s["candidate"]["plans"] == dict(value=2 if i == 10 else 1, unit="plans"),
                "Farm state",
            )
        require(
            target["observation_digest"] == digest(submission["examples"])
            and target["receipt"]
            == digest(["decision-check-v1", source["edition"], submission, target["checks"]])
            and target["status"] == ("within_sample" if i == 10 else "counterexample")
            and target["maker_hypothesis"] == (proposal if i == 10 else None),
            "MCP sample status",
        )
    objection = tape[11]["arguments"]["challenge"]
    remaining = [a for a in accounts if a["player"]["source"] != objection["source"]]
    held = tape[12]["result"]
    require(
        held["status"] == "withheld"
        and held["maker_hypothesis"] is None
        and held["receipt"] == tape[10]["result"]["receipt"]
        and held["checks"] == tape[10]["result"]["checks"]
        and held["holds"]
        == [dict(code="challenged", key=objection["source"]["key"], concern=objection["objection"])]
        and tape[13]["result"]["groups"][0]["accounts"] == remaining
        and len(remaining) == 4
        and not tape[18]["result"]["groups"]
        and tape[19]["result"] == tape[5]["result"],
        "Invalidated link remained visible or unaffected source disappeared",
    )
    for name in ("lexical", "hybrid"):
        calls = load("mcp-" + name)
        require(
            len(calls) == 21
            and [i for i, r in enumerate(calls) if r["result"].get("error")]
            == [1, 2, 4, 5, 9, 12, 16, 18],
            "Base error cases",
        )
        require(
            calls[6]["result"] == calls[19]["result"]
            and calls[6]["result"] in load("precedents")
            and [calls[i]["result"]["status"] for i in (7, 8, 13, 14)]
            == ["counterexample", "within_sample", "withheld", "within_sample"]
            and calls[15]["result"] == calls[20]["result"]
            and not calls[17]["result"]["challenged"],
            "Changed base client",
        )
    for r in load("mcp-paths"):
        original = load("paths")[str(r["opening"])]["report"]
        require(
            {k for k in original if original[k] != r["response"][k]} == {"receipt", "revision"}
            and r["partial"]["gaps"] == 3
            and r["partial"]["status"] == "unknown"
            and r["rejected"] == 2,
            "Tree transport",
        )
    return len(tape)


def selector(load):
    packet = load("selector")
    registry = packet["cases"]
    cases = load("followup")["discovery"]
    counts = Counter(r["status"] for r in registry.values())
    require(
        registry.keys() == cases.keys()
        and digest(registry) == packet["requests"]
        and counts == packet["counts"]
        and counts["selected"] + counts["abstain"] == packet["matches"],
        "Reader totals",
    )
    for q, record in registry.items():
        route = cases[q]["routes"]["review_literal"]
        if record["status"] in {"selected", "abstain"}:
            require(
                record["key"] == route["key"]
                and record["direct"] == (route["grade"] == "DD")
                and 0 < record["items"] <= 16,
                "Unmatched selection",
            )
    direct = sum(v.get("direct", False) for v in registry.values())
    require(direct == packet["direct"] and packet["matches"] == 207, "Reader coverage")
    for mode in ("hybrid", "lexical"):
        result = load("verified-" + mode)
        require(
            result["opened"] == sum(result["by_role"].values()) == 18924
            and result["index_size"] == sum(load("integrity")["counts"].values())
            and result["counts"]["targets"] == direct,
            "Library coverage",
        )
    return direct
