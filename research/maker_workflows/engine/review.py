"""Build the local reading room from stored public prompts, answers and scored statements."""

import argparse
import csv
import json
from functools import cache
from pathlib import Path

from funatlas.studio import snapshot
from funatlas.studio.design_evidence import channel_of
from funatlas.studio.discovery import cite

from . import agent_cases, agent_panel, semantic
from .bench import HERE, ROOT
from .grades import NAMES, read, read_panel, require
from .prompt_seal import read_verified

# Keep labels independent from the words displayed by the answer model.
LABELS = {
    "semantic-source": "Final comparison · Semantic or anchored",
    "agent-source": "Clients · Three-list fusion or anchored",
    "bridge-source": "Round 3 · Short passage writer",
    "replicate-source": "Round 2 · Additional verification",
    "confirm-source": "Round 1 · Staged reader",
    "original-qa": "Earlier 20 · Full consultation",
    "dev-source": "Development · Four readers and wiki pages",
    "support-dev-source": "Development · Compact check",
    "answer-dev-source": "Development · Short answer check",
    "dev-design": "Development · Four proposal writers",
    "confirm-design": "Round 1 · Initial design",
    "confirm-followup": "Round 1 · Revised design",
    "replicate-design": "Round 2 · Initial design",
    "replicate-followup": "Round 2 · Revised design",
    "correction-followup": "Fixed history · Revision writer",
    "decision-initial": "Client review · Initial proposal",
    "decision-revision": "Client review · New observation",
    "decision-earlier": "Client review · Earlier follow-ups",
}
CANDIDATES = {
    "original": "Staged reader",
    "confirm": "Staged reader",
    "replicate": "Stricter verifier",
    "bridge": "Passage writer",
    "confirm-design": "Literal proposal",
    "confirm-followup": "Literal proposal",
    "replicate-design": "Split proposal",
    "replicate-followup": "Split proposal",
}
METHODS = {
    "published": "Original consultation",
    "anchored": "Anchored search",
    "hybrid": "Three-list search",
    "semantic": "Semantic only",
    "hosted": "Hosted reference",
    "writer": "Original writer",
    "pages": "Wiki-assisted",
    "single": "Single read",
    "staged": "Staged reader",
    "verified": "Earlier verifier",
    "standard": "Standard",
    "typed": "Structured",
    "empty": "Without examples",
    "literal": "Literal rules",
    "base": "Maker alone",
    "review": "With review prompt",
    "revision": "Revision writer",
}


@cache
def data(name):
    return read(ROOT / (name + ".json"))


def method(name, arm):
    if arm == "candidate":
        return CANDIDATES.get(name) or CANDIDATES[name.split("-")[0]]
    if arm == "single" and name != "dev-source":
        return "Compact check" if name.startswith("support") else "Short answer check"
    return METHODS[arm]


def keylist(result):
    return [r["key"] for r in (result or {}).get("references", [])]


def hosted(lab, q, a, i):
    raw = data(lab + "/results")[q][a]
    turn = raw["turns"][i]
    r = turn["result"] or {}
    trace = r.get("assessment") or {}
    out = dict(
        keys=r.get("retrieved", []),
        selected=keylist(r),
        queries=r.get("searches", []),
        stages=[x["stage"] for x in r.get("receipts", [])],
        error=turn.get("error"),
        fallback=r.get("format_fallback", False),
    )
    if trace:
        out.update(
            candidates=trace.get("candidates", []),
            shortlist=trace.get("shortlist", []),
            verification=trace.get("verification"),
        )
    return out


def trace(name, q, a, clients):
    if name.startswith("decision-"):
        return {}
    if name == "dev-source":
        source = "components" if a == "writer" else "calibration"
        row = next(t for t in data(source) if (t["arm"], t["question"]) == (a, q))
        return dict(keys=row["visible"], selected=keylist(row["result"]), error=row["error"])
    if name == "dev-design":
        row = data("literal")[q] if a == "literal" else data("writer-comparison")[q]["arms"][a]
        return dict(
            keys=row.get("visible", []), selected=keylist(row["result"]), error=row.get("error")
        )
    if name in ("agent-source", "semantic-source"):
        if a == "hosted":
            return hosted(clients["free"][q]["study"], q, "published", 0)
        study = name.split("-")[0]
        key = clients[study][q][a]["record" if study == "semantic" else "key"]
        r = data(study + "/results")[q][a]
        return dict(keys=r["keys"], selected=[key] if key else [], ranks=r.get("ranks"))
    lab = name.rsplit("-", 1)[0]
    return hosted(lab, q, a, int(name.endswith("followup")))


def record_votes(folder, sides, size):
    """Bind each masked comment to a question and all duplicate keys for that statement."""
    mapping = data(folder + ("/map" if folder == "exposure" else "/records"))
    grades = {}
    for side in sides:
        for i in range(size):
            path = ROOT / folder / (side + str(i)) / "grades.tsv"
            with path.open(encoding="utf8", newline="") as f:
                for row in csv.DictReader(f, delimiter="\t"):
                    ident = mapping[row["id"]]
                    require(ident.get("side", side) == side, "Reader mismatch")
                    for key in ident["keys"]:
                        ballots = grades.setdefault(ident["q"], {}).setdefault(key, [])
                        require(len(ballots) == sides.index(side), "Unpaired record")
                        ballots.append([row["fit"], row["reason"]])
    return grades


def evidence(keys):
    out = {}
    for lab, sides, size, tasks in [
        ("local", ("left", "right"), 4, read_verified()),
        ("exposure", ("a", "b"), 6, agent_cases.cases()),
    ]:
        ratings = record_votes(lab, sides, size)
        lists = data(lab + "/lists")
        for q in sorted(ratings):
            if lab == "local":
                orders = {name: lists[name][q]["keys"] for name in ("published", "candidate")}
            else:
                orders = lists[q]["windows"]
            require(set(ratings[q]) == set().union(*orders.values()), "Incomplete pool")
            require(all(len(v) == 2 for v in ratings[q].values()), "Missing votes")
            keys.update(ratings[q])
            info = tasks[q]
            out[q] = dict(
                study=lab,
                question=info["question"],
                genre=info["genre"],
                criterion=info["criterion"],
                ratings=ratings[q],
                orders=orders,
            )
    require(len(out) == 90, "Study pool size changed")
    return out


def payload():
    require(set(NAMES) == set(LABELS), "Missing panels")
    clients = dict(
        free=agent_cases.cases(),
        agent=agent_panel.solutions(),
        semantic=semantic.submissions(semantic.tasks()),
    )
    pack = snapshot.load().pack
    report = read(HERE / "results.json")
    reports = {}
    keys = set()
    for name, label in LABELS.items():
        p = read_panel(ROOT / name)
        preferred = NAMES[name]
        arms = list(dict.fromkeys([*preferred, *sorted(p["summary"])]))
        cases = {}
        for q in sorted(p["prompts"]):
            responses = {}
            for a in arms:
                tr = trace(name, q, a, clients)
                for field in ("keys", "selected", "candidates", "shortlist"):
                    keys.update(tr.get(field, []))
                responses[a] = dict(
                    answer=p["responses"][q][a],
                    score=p["grades"][q][a],
                    readers=[
                        dict(votes=v[q][a], reason=r[q][a])
                        for v, r in zip(p["individual"], p["reasons"], strict=True)
                    ],
                    trace=tr,
                )
            cases[q] = dict(prompt=p["prompts"][q], responses=responses)
            if name in ("bridge-source", "replicate-source") and q.startswith("t"):
                audit = data(name.split("-")[0] + "/retrieval")["cases"][q]
                cases[q]["rankAudit"] = dict(**audit, inputs=data("orders")[name.split("-")[0]][q])
                keys.add(audit["target"])
                for lane, window in audit["candidates"].items():
                    keys.update(window)
                    pos = window.index(audit["target"]) + 1 if audit["target"] in window else None
                    require(pos == audit["ranks"][lane], "Changed target position")
            if name == "agent-source" and q in data("exposure/score")["cases"]:
                audit = data("exposure/score")["cases"][q]
                if "accepted" in audit:
                    cases[q]["available"] = audit["accepted"]
                    keys.update(audit["accepted"])
                    if audit["accepted"]:
                        history = report["free_orders"]["cases"][q]
                        for attempt in history["attempts"]:
                            keys.add(attempt["last"]["key"])
                            require(
                                [r["key"] for r in attempt["records"]] == audit["accepted"],
                                "Ranking trace drift",
                            )
                        cases[q]["freeOrder"] = history
        reports[name] = dict(
            name=label, group=p["group"], methods={a: method(name, a) for a in arms}, cases=cases
        )
    pools = evidence(keys)
    docs = {}
    for key in sorted(keys):
        note = cite(pack, key)
        docs[key] = dict(
            game=note.game,
            statement=note.statement,
            limit=note.limit,
            channel=channel_of(pack, key),
        )
    pages = [
        dict(
            title=p["title"],
            question=p["question"],
            rows=[
                {k: d[k] for k in ("key", "game", "cue", "outcome", "statement", "limit")}
                for d in p["entries"]
            ],
        )
        for p in data("pages/research-shelf")["pages"]
    ]
    require(
        sum(len(p["cases"]) for p in reports.values()) == report["review"]["questions_by_panel"],
        "Case count",
    )
    return dict(panels=reports, records=docs, pages=pages, pools=pools)


def build(out):
    template = (HERE / "review.html").read_text()
    text = json.dumps(payload(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    for token, value in [
        ("STYLES", (HERE / "review.css").read_text()),
        ("MARK", Path("brand/funatlas.svg").read_text()),
        ("SCRIPT", (HERE / "review.js").read_text()),
        ("PAYLOAD", text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")),
    ]:
        marker = "%%" + token + "%%"
        require(template.count(marker) == 1, "Bad template marker")
        template = template.replace(marker, value)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template, encoding="utf8")
    print(out, out.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "out", type=Path, nargs="?", default=Path("dist/FunAtlas-Engine-Review.html")
    )
    build(parser.parse_args().out)
