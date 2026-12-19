"""Assemble the illustrated, printable summary from local receipts."""

from __future__ import annotations

import argparse
import re
from html import escape
from pathlib import Path

from ..replay import load
from .build import BRAND, HERE, b64

SECTIONS = (
    ("Decision", "results.json  /  decision-ballots.json"),
    ("Sources", "integrity.json  /  context-sample.json  /  format-counts.json"),
    ("Experiments", "components.json  /  followup.json  /  contribution.json"),
    ("Casebook", "connections.json  /  link-review.json  /  triads.json"),
    ("A design check", "mcp-linked.json  /  examples.json"),
    ("Playtest", "browser.json  /  paths.json  /  history.json"),
    ("Outcomes", "outcomes.json  /  outcome-traces.json  /  mcp-outcomes.json"),
    ("Loss report", "timing.json  /  conflicts.json  /  mcp-timing.json"),
    ("Limited replays", "probe-costs.json  /  probe-browser.json  /  mcp-probes.json"),
    ("Replay history", "repeat-questions.json  /  series-browser.json  /  series-check.json"),
    ("Recheck a claim", "proof-audit.json  /  proof-switch.json  /  proof-stress.json"),
    ("Review audit", "review-results.json  /  review-scope.json  /  review-examples.json"),
    ("Reproduction", "usage.json  /  retrospective.json  /  SHA256SUMS"),
)


def signed(value):
    return f"{100 * value:+.2f}".replace("-", "−")


def interval(values):
    return " to ".join(signed(v) for v in values)


def table(rows):
    return "".join(
        "<tr>" + "".join("<td>" + escape(str(x)) + "</td>" for x in r) + "</tr>" for r in rows
    )


def bars(rows, n):
    result = ""
    for key, value, color in rows:
        result += f"""<div class="bar"><span>{escape(key)}</span>
          <div class="track"><i style="background:{color};width:{100 * value / n:.4f}%"></i></div>
          <b>{value:,} / {n:,}</b></div>"""
    return result


def stacked(nums, colors):
    n = sum(nums)
    return (
        '<div class="segments">'
        + "".join(
            f'<i style="width:{100 * v / n:.4f}%;background:{c}"></i>'
            for v, c in zip(nums, colors, strict=True)
        )
        + "</div>"
    )


def review_table():
    matched = load("review-results")["results"]["gap"]["summary"]
    scope = load("review-scope")["groups"]["gap"]
    measures = [matched, scope["part_or_focus"], scope["focus"]]
    return table(
        [
            (name, *(m["methods"][key]["alone" if key == "first" else "at_two"] for m in measures))
            for key, name in [
                ("first", "Nothing further"),
                ("second_core", "Next review’s cited excerpt"),
                ("random", "Random in the same review"),
                ("sibling", "Search the same review"),
                ("lexical", "All reviews for the game · BM25"),
                ("dense", "All reviews for the game · E5"),
                ("wide", "All reviews for the game · fusion"),
            ]
        ]
    )


def playtest_tables():
    result = load("outcomes")["all"]
    probes = result["probes"]
    compare = [
        (title, probes[k]["statuses"].get("split", 0), color)
        for title, k, color in [
            ("Every ending", "all", "#888fb0"),
            ("Every ending · distance capped", "all_cap", "#756bde"),
            ("Deliveries only", "delivered", "#5146d9"),
            ("Deliveries · distance capped", "delivered_cap", "#00757c"),
        ]
    ]
    report = load("timing")["tables"]
    conflict = load("conflicts")["tables"]
    rows = []
    failed = report["neighbors"]["failures"]
    early = failed - report["neighbors"]["closing_move"]["5"]
    for name, title in [("neighbors", "Neighbors"), ("spoon", "Spoon")]:
        game = report[name]
        n = [game["closing_move"].get(str(k), 0) for k in range(1, 6)]
        assert sum(n) == failed and failed - n[-1] == early
        rows.append([title, *n, sum(game["same_suffix"].values())])
    return {
        "compare": bars(compare, result["decisions"]),
        "raw": f"{compare[0][1]:,}",
        "closed": probes["all"]["split_live"]["0"],
        "only": probes["all"]["split_live"]["1"],
        "failed": failed,
        "early": early,
        "lastMoves": table(rows),
        "joint": conflict["neighbors"]["losses"]["together"],
        "spoonJoint": conflict["spoon"]["losses"]["together"],
    }


def replay_table():
    experiment = load("probe-costs")
    cohort = experiment["all"]
    j = experiment["budgets"].index(16)
    labels = [
        "Latest first",
        "Fewest first",
        "Button order",
        "Random 1702",
        "Random 1703",
        "Random 1704",
    ]
    rows = []
    for title, key in zip(labels, experiment["policies"], strict=True):
        counts = cohort["policies"][key]["counts"]
        rows.append([title, *(f"{counts[k][j]:,}" for k in experiment["objectives"])])
    return {
        "replayTable": table(rows),
        "replayN": f"{cohort['failures']:,}",
        "apart": cohort["conflict"],
        "resets": sum(len(x["observations"]) for x in load("probe-browser")["runs"]),
    }


def repeat_table():
    data = load("repeat-questions")
    rows = []
    totals = []
    for title, key in (("Fewest edits", "fewest"), ("Latest change", "latest")):
        main = data["series"]["1702-" + key]
        supplied = sum(r["incoming"] for r in main["games"].values())
        for cohort, name in (("unseen", "New"), ("all", "All")):
            group = main["counts"][cohort]
            counts = [group[arm]["proofs"][-1] for arm in ("isolated", "retained")]
            delta = (counts[1] - counts[0]) / group["losses"]
            rows.append(
                [title, name, f"{group['losses']:,}", *(f"{n:,}" for n in counts), signed(delta)]
            )
        totals.append(
            " → ".join(f"{supplied + group[arm]['cost']:,}" for arm in ("isolated", "retained"))
        )
    return {"historyTable": table(rows), "fewestBudget": totals[0], "latestBudget": totals[1]}


def proof_table():
    groups = load("proof-audit")["studies"]
    rows = []
    for name, label in (("latest", "Latest change"), ("fewest", "Fewest edits")):
        data = groups[name]["all"]
        rows.append(
            [
                label,
                f"{data['proofs']:,}",
                data["stable_pair"],
                data["retest"]["better_alternative"],
                f"{data['known']['median']} → {data['needed']['median']}",
            ]
        )
    return {
        "proofTable": table(rows),
        "removeN": f"{sum(g['all']['needed']['total'] for g in groups.values()):,}",
    }


def tokens():
    result = load("results")
    study = result["context"]["extraction"]["samples"]["study"]
    primary = result["context"]["comparison"]["primary"]["arms"]
    both = result["decisions"]["arms"]
    decision = both["unaided"]
    recheck = result["followup"]["secondary"]["reader"]
    tests = {**result["components"]["tests"], **result["followup"]["tests"]}
    channels = load("census")["channels"]
    connections = load("connections")
    player_games = {r["app"] for r in connections["cards"].values() if r["role"] == "player"}
    totals = load("usage")["totals"]
    signatures = load("retrospective")["archive"]
    checks = sum(sum(t["checked"] for t in row["checks"].values()) for row in load("browser"))
    graph = load("paths")
    trial = graph["5"]["positions"][graph["5"]["first_unique"]]
    assert trial["furthest"] == 23
    stakes = [
        ("Same note", primary["original"]),
        ("Matched extra note", primary["control"]),
        ("Unaided maker", primary["unaided"]),
        ("Unaided maker", decision),
        ("First hit", both["first"]),
    ]
    labels = {
        "R": "Target note in first eight",
        "N": "Direct match among updates",
        "C": "Three claims right",
        "A": "Three claims right, fresh titles",
        "B": "No false conflict with open claim",
        "F": "Planned query after rereading",
    }
    stories = load("questions")["tables"]
    n = sum(x["states"] for x in stories.values())
    assert n == 1976
    question_rows = [
        (label, sum(r["visible"][field]["resolved"] for r in stories.values()), color)
        for label, field, color in [
            ("Menu only", "menu", "#929cb7"),
            ("Add distance and fuel", "distance+fuel", "#7c71df"),
            ("Add flights left", "distance+fuel+left", "#5146d9"),
        ]
    ]
    with_history = sum(r["counts"]["1"]["resolved"] for r in load("history")["tables"].values())
    question_rows.append(("Also the last action", with_history, "#00757c"))
    sky = (HERE / "findings.js").read_text()
    drawing = sky[sky.index("<svg") : sky.index("</svg>") + 6].replace("$" + "{x}", "261")
    return {
        **playtest_tables(),
        **replay_table(),
        **repeat_table(),
        **proof_table(),
        "reviewTable": review_table(),
        "questions": bars(question_rows, n),
        "sky": drawing,
        "direct": bars(
            [
                ("First hit", recheck["previous"], "#939cb6"),
                ("Read up to 16", recheck["candidate"], "#5146d9"),
            ],
            recheck["n"],
        ),
        "winbar": stacked(
            [decision[k] for k in ("wins", "losses", "unresolved")],
            ["#5347db", "#ff9668", "#dce0ef"],
        ),
        "delta": signed(recheck["net"]),
        "range": interval(recheck["interval"]),
        "net": signed(decision["net"]),
        "netRange": interval(decision["by_author"]),
        "wins": decision["wins"],
        "losses": decision["losses"],
        "others": decision["unresolved"],
        "channels": stacked(
            [channels[k] for k in ("review", "discussion", "announcement", "wiki", "listing")],
            ["#5146d9", "#36abca", "#ff9262", "#dfb036", "#9aa4bf"],
        ),
        "span": study["span"]["eligible"],
        "context": study["window"]["eligible"],
        "comparisons": table(
            [
                (
                    "Context" if i < 3 else "Selector",
                    label,
                    x["wins"],
                    x["losses"],
                    x["unresolved"],
                    signed(x["net"]),
                )
                for i, (label, x) in enumerate(stakes)
            ]
        ),
        "parts": table(
            [
                (
                    labels[k],
                    t["n"],
                    t["previous"],
                    t["candidate"],
                    signed(t["net"]),
                    f"{t['corrected']:.4f}".rstrip("0").rstrip("."),
                )
                for k in "RN CABF"
                if k != " "
                for t in [tests[k]]
            ]
        ),
        "links": len(connections["links"]),
        "games": len(player_games),
        "admitted": load("triads")["totals"]["admitted"],
        "checks": f"{checks:,}",
        "tickets": f"{totals['tickets']:,}",
        "price": f"{totals['receipt_off_peak'] / 100000000:.3f}",
        "reserve": f"{totals['pending_ceiling'] / 100000000:.6f}",
        "privacy": signatures["flagged_records"],
    }


def render():
    def asset(name):
        return (HERE / name).read_text(encoding="utf8")

    styles = asset("brief.css").replace("INTERDATA", b64((HERE / "inter.woff2").read_bytes()))
    logo = b64(BRAND.read_bytes())
    pieces = asset("brief.html").strip().split("<!-- page -->")
    values = tokens()
    pages = []
    used = set()

    def replace(m):
        used.add(m[1])
        return str(values[m[1]])

    for i, ((name, source), part) in enumerate(zip(SECTIONS, pieces, strict=True), 1):
        text = re.sub(r"\{\{(\w+)\}\}", replace, part)
        pages.append(f"""<article id="page-{i}">
          <header><img alt="" src="data:image/svg+xml;base64,{logo}"><b>FunAtlas</b>
          <span>Decision Lab</span><div></div><small>{name} &nbsp; / &nbsp; {i:02d}</small></header>
          <main>{text}</main><footer><span>{source}</span><span>17 DEC 2026 &nbsp; / &nbsp; {i} OF {len(SECTIONS)}</span></footer>
          </article>""")
    if used != values.keys():
        raise ValueError("Missing brief figure")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
       <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:">
       <title>FunAtlas Decision Lab — Evidence for AI game makers</title>
       <style>{styles}</style></head><body>{"".join(pages)}</body></html>"""


if __name__ == "__main__":
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--out", required=True, type=Path)
    path = command.parse_args().out
    if path.suffix != ".html" or path.is_symlink():
        command.error("Supply an HTML file")
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(render(), encoding="utf8")
