"""Render a single offline HTML reading of the verified, decoded answers and source panels."""

import argparse
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path

from funatlas.studio.discovery import cite
from scripts.studio.field.audit import lines, require, tsv
from scripts.studio.field.depth_search import editions
from scripts.studio.field.replay import read
from scripts.studio.isolation import ROOT

from .run import ARMS, HERE, questions
from .score import ANSWER, ROUTES, SOURCE, evaluate, mask, ratings, replay

TITLES = (
    "Undo and experimentation",
    "A hint after a pause",
    "Skipping a puzzle",
    "A rule learned later",
    "Giving orders on pause",
    "A camera jump during construction",
    "An idle worker",
    "Borrowing for payroll",
    "A recap after time away",
    "Previewing a reset reward",
    "Tapping for a boost",
    "An overnight earnings cap",
    "Instant retry",
    "Correcting a jump",
    "One miss breaks a combo",
    "A rematch without upgrades",
    "A turn reference card",
    "Secret goals in co-op",
    "Risking points on another roll",
    "Watching after elimination",
)
ROUTE_NAMES = dict(
    anchored="Default search",
    semantic="Semantic search",
    window="Writer input",
    citations="Citations",
)
TAGS = dict(direct="Direct", partial="Partial", none="No match", warning="Check claim")


def encode(data):
    return b64encode(data).decode("ascii")


def tag(level, label=None):
    return f'<span class="tag {level}">{escape(label or TAGS[level])}</span>'


def verdict(result):
    if not result["delivered"]:
        return tag("warning", "No reply")
    if not result["grounded"]:
        return tag("warning")
    if result["passed"]:
        return tag("direct", "Full match")
    return tag("partial", "Analogy") if result["useful"] else tag("none", "No example")


def record(source, note=""):
    return f"""<div class="item">
        <strong>{escape(source["game"])}</strong>
        <p>{escape(source["statement"])}</p>
        <p class="fine">{escape(source["limit"])}</p>{note}
        <code>{escape(source["key"])}</code></div>"""


def extra_fields(origin):
    exp = origin.get("experience") or {}
    fields = [
        ("Genre", origin.get("genre")),
        ("Mechanic", exp.get("mechanic")),
        ("Condition", exp.get("condition")),
        ("Response", exp.get("response")),
        ("Stance", exp.get("stance")),
    ]
    labels = " · ".join(f"{name} → {escape(value)}" for name, value in fields if value)
    if not labels:
        return ""
    return f'<p class="fine"><b>Fields hidden during grading</b><br>{labels}</p>'


def response(arm, row, mark, result):
    body = row.get("response", {})
    title = "Original collection" if arm == "base" else "With 737 additions"
    citations = body.get("sources", [])
    answer = escape(body.get("answer") or "No answer returned.")
    follow = escape(body.get("question") or "")
    origins = {o["key"]: o for o in body.get("grounding", {}).get("origins", [])}
    details = "".join(record(x, extra_fields(origins[x["key"]])) for x in citations)
    proof = (
        f"<details><summary>Cited accounts ({len(citations)})</summary>{details}</details>"
        if details
        else '<p class="fine">No cited account.</p>'
    )
    facts = "Supported by citation text" if result["grounded"] else "Check against full record"
    boundary = "Gap acknowledged" if result["boundary"] else "No explicit gap"
    return f"""<article>
    <div class="line"><h3>{title}</h3>{verdict(result)}</div>
    <p class="copy">{answer}</p>
    {f'<p class="fine">{follow}</p>' if follow else ""}
    <p class="reading"><strong>Answer reviewer</strong> · {facts} · {boundary}<br>{escape(mark["reason"])}</p>
    {proof}</article>"""


def panel(q, title, case, answers, marks, paths, sources, pack, n):
    label = q["id"]
    sides = "".join(
        response(arm, answers[label, arm], marks[label, arm], case[arm]) for arm in ARMS
    )
    metrics = "".join(
        f"<div>{ROUTE_NAMES[r]} ({len(paths[r])})<br>{tag(case['routes'][r])}</div>" for r in ROUTES
    )
    observations = []
    for key in dict.fromkeys(k for r in ROUTES for k in paths[r]):
        ranks = " · ".join(
            f"{ROUTE_NAMES[r]} {paths[r].index(key) + 1}" for r in ROUTES if key in paths[r]
        )
        reading = sources[label, key]
        note = f'<p class="fine">{ranks}</p><p>{tag(reading["support"])} {escape(reading["reason"])}</p>'
        observations.append(record(cite(pack, key).model_dump(), note))
    prev = f'<a href="#m{n - 1:02}">Previous</a>' if n > 1 else ""
    nxt = f'<a href="#m{n + 1:02}">Next question</a>' if n < len(TITLES) else ""
    return f"""<section id="{label}">
    <div class="line"><span class="genre">{n:02} / 20 · {q["genre"]} · {case["scope"]}</span><a href="#index">All questions</a></div>
    <h2>{title}</h2><p class="question">{escape(q["question"])}</p>
    <p class="criterion"><b>What would count?</b> {escape(q["criterion"])}</p>
    <div class="sides">{sides}</div>
    <div class="routes">{metrics}</div>
    <details><summary>Independent source review · {len(observations)} accounts</summary>
    <p class="fine">Updated collection only. Each label describes the strongest individual match for that route. The source reviewer saw the question and the accounts without their ranks or answers. Positions are shown here after grading.</p>
    {"".join(observations)}</details>
    <div class="back">{prev}<a href="#index">All questions</a>{nxt}</div></section>"""


def followup():
    """Keep exploratory results out of the registered denominators."""
    root = HERE / "followup"
    data = list(lines(root / "writer.jsonl"))
    groups = read(root / "selection.json")["groups"]
    summary = read(root / "summary.json")
    require(len(data) == 12 and summary["admitted"] == 4, "Check the complete follow-up")
    index = []
    for key, row in groups.items():
        name = TITLES[int(key[1:]) - 1]
        index.append(
            f'<li><a href="#{key}">{name}</a> · {row.get("direct", 0)} direct, {row.get("partial", 0)} partial, {row.get("none", 0)} unrelated</li>'
        )
    groups = []
    for key in ("m01", "m13"):
        columns = []
        for arm, title in (("before", "With 737 additions"), ("after", "After four more reviews")):
            cases = [r for r in data if r["arm"] == arm and r["id"] == key]
            require([r["round"] for r in cases] == [1, 2, 3], "Missing replay")
            replies = []
            for row in cases:
                answer = row["answer"]
                keys = " · ".join(escape(r["key"]) for r in answer["references"])
                replies.append(
                    f'<div class="item"><b>Run {row["round"]}</b><p>{escape(answer["answer"])}</p><code>{keys}</code></div>'
                )
            columns.append(f"<div><h3>{title}</h3>{''.join(replies)}</div>")
        groups.append(
            f'<details><summary>{TITLES[int(key[1:]) - 1]} · six responses</summary><div class="sides">{"".join(columns)}</div></details>'
        )
    return f"""<details class="follow"><summary>What changed when we went back to the original reviews?</summary>
<h3>Follow-up · Outside the 20-question score</h3>
<p>We searched previously saved English Steam reviews for the first question in each group. A separate assistant read 12 excerpts per question. This small, targeted sample overrepresents likely matches.</p>
<ul>{"".join(index)}</ul>
<p>Of 11 direct excerpts, four came from unsampled reviews, six from different passages of sampled reviews and one had previously been checked. We kept that earlier decision and sent ten new passages through the existing checks. Four passed. This optional experiment left the original game trials and the serving index untouched.</p>
<p><strong>Undo and experimentation.</strong> In three fresh trials with the earlier evidence the writer cited unrestricted movement. With the extra reviews, it picked Qbik all three times. The new account connects unlimited undo to trying other ideas.</p>
<p><strong>Instant retry.</strong> None of the new accounts reached the writer for this question. All six replies used the same existing Positron account.</p>
<p class="fine">Each pair used the frozen search terms, writer and maker question. We repeated only the answer step for the two questions with changed evidence. These runs test a targeted repair. They supply no new estimate for unseen questions.</p>
{"".join(groups)}</details>"""


def render(summary, cases, items, appendix=""):
    icon = encode((ROOT / "brand/favicon.svg").read_bytes())
    logo = encode((ROOT / "brand/funatlas-wordmark.svg").read_bytes())
    style = (HERE / "reader.css").read_text()
    checksum = encode(sha256(style.encode()).digest())
    policy = f"default-src 'none'; img-src data:; style-src 'sha256-{checksum}'; form-action 'none'; base-uri 'none'"
    t = summary["all"]
    a, b = t["base"], t["update"]
    stats = [
        (a["passed"], "Full answers with the original collection"),
        (b["passed"], "Full answers with the added reviews"),
        (b["useful"] - b["passed"], "Partial answers supported by the updated citations"),
    ]
    metrics = "".join(f"<p><strong>{value}/{t['n']}</strong>{text}</p>" for value, text in stats)
    links = "".join(
        f'<a href="#{q["id"]}"><span><span class="num">{i:02}</span>{title}</span>{verdict(c["update"])}</a>'
        for i, (q, title, c) in enumerate(zip(items, TITLES, summary["cases"], strict=True), 1)
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="referrer" content="no-referrer">
<title>FunAtlas · Twenty questions from a game maker</title>
<link rel="icon" href="data:image/svg+xml;base64,{icon}">
<style>{style}</style></head>
<body><header id="top"><img src="data:image/svg+xml;base64,{logo}" alt="FunAtlas">
<span>Research note · 16 Dec 2026</span></header>
<main><p class="eyebrow">Evidence study &nbsp; / &nbsp; v0.4</p>
<h1>Can a maker find a player who actually tried it?</h1>
<p class="lead">An independent AI wrote 20 game design questions without seeing the library. We asked each twice, once before and once after adding 737 Steam reviews. Neither version saw the grading criteria.</p>
<div class="metrics">{metrics}</div>
<p>For a full answer, one inspected account had to describe the requested circumstances and reaction. The answer also had to stay within the evidence. A partial analogy can be useful even when a detail is missing.</p>
<details><summary>How we checked the answers</summary>
<p>Each question went through the live FunAtlas MCP service with a fresh project, the specified genre and player accounts only. One AI reviewer assessed the responses in shuffled pairs. A different AI reviewer separately read {summary["unique_sources"]} question and source pairs, without seeing the answers. Neither reader saw which edition or route produced the material.</p>
<p>Each local search could return three records. The updated writer could rewrite a query and see up to ten observations. The source labels below show the closest match on each route. The two readers could disagree.</p>
<p>Among the {b["nondirect"]} updated replies rated partial or absent, {b["boundaries"]} explicitly described a gap. The original collection also yielded {a["useful"] - a["passed"]} supported partial answers.</p>
<p>One reviewer flagged claims that went beyond the visible citation text in {b["ungrounded"]} updated and {a["ungrounded"]} original answers. The writer also saw structured fields. For example, the reviewer could not see the genre tag in <a href="#m06">question 6</a> or the positive stance label in <a href="#m09">question 9</a>. Expand the cited accounts to inspect those fields now. A tag is a classification and can itself be wrong.</p>
<p>We used one generation per condition. These questions test narrow factual requests across five genres. They do not estimate typical demand, effects on design quality or player enjoyment. Missing results tell us about the inspected material only.</p>
</details>
{appendix}
<div class="line overview" id="index"><h2>Choose a question</h2><span class="fine">Labels show the updated answer</span></div>
<nav class="register" aria-label="Questions">{links}</nav>
<p class="fine">Each question opens both answers, the acceptance criterion and the independent source assessments. “Check claim” flags a grounding issue, even if some details match.</p>
{"".join(cases)}</main>
<footer class="fine">FunAtlas v0.4 · All content is embedded in this file. <a href="#top">Back to top</a></footer>
</body></html>
"""


def build(root, *, packs=None):
    packs, items = packs or editions(), questions()
    seed, paths, answers, proof = replay(root, packs, items)
    panels, mapping = mask(items, seed, paths, answers, packs[1])
    summary = evaluate(root, panels, mapping, answers, paths, proof)
    require(summary == read(root / "summary.json"), "Regenerate audited results first")
    marks = ratings(tsv(root / "answers.tsv"), mapping["answers"], ANSWER)
    sources = ratings(tsv(root / "sources.tsv"), mapping["sources"], SOURCE)
    cases = [
        panel(q, title, case, answers, marks, paths[q["id"]], sources, packs[1], n)
        for n, (q, title, case) in enumerate(zip(items, TITLES, summary["cases"], strict=True), 1)
    ]
    return render(summary, cases, items, followup() if root.resolve() == HERE else "")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--root", type=Path, default=HERE)
    args = cli.parse_args()
    page = build(args.root)
    with args.output.open("x", encoding="utf-8") as f:
        f.write(page)


if __name__ == "__main__":
    main()
