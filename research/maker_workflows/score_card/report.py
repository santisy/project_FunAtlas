"""Build the two-page decision sheet from sealed, checked aggregates."""

from __future__ import annotations

import base64
from pathlib import Path

from research.maker_workflows.architecture.common import check, read
from research.maker_workflows.architecture.observations import DEST

from .extract import HERE, OUT, ROOT
from .verify import PRIMARY

LABELS = {
    "H": "Literal split",
    "A": "Fixed hybrid",
    "B": "Adaptive query",
    "C": "B + handbook",
    "D": "C + opinion cues",
    "U": "Unaided maker",
}
QUESTIONS = {
    "open/AD": "Fully supported answers · D vs A",
    "practical/AD": "Design preference · D vs A",
    "practical/UD": "Design preference · D vs U",
}


def points(fraction):
    return f"{fraction * 100:+.1f}".replace("-", "−") if fraction else "0.0"


def prob(number):
    return f"{number:.3f}" if number >= 0.001 else "&lt;0.001"


def page(i, title, body, key):
    logo = base64.b64encode(Path("brand/funatlas-wordmark.svg").read_bytes()).decode("ascii")
    return f"""
    <main><div><header><img src="data:image/svg+xml;base64,{logo}" alt="FunAtlas">
    <span>Engine study &nbsp; / &nbsp; 17 December 2026</span></header>
    <h1>{title}</h1>{body}</div>
    <footer><span>Study SHA-256 &nbsp; {key[:16]}…</span>
    <span>Primary results &nbsp; / &nbsp; 0{i} of 02</span></footer></main>"""


def chart(data, name):
    row = data["comparisons"][name]
    lo, hi = row["by_author"]
    wins, ties, losses = row["wins"], row["unresolved"], row["losses"]
    passed = data["passed"][name]
    return f"""
    <div class="race"><div class="label"><b>{QUESTIONS[name]}</b>
    <div><span class="value">{points(row["effect"])}</span> <small>points</small>
    &nbsp; <span class="pill{"" if passed else " no"}">{"Pass" if passed else "Below bar"}</span></div></div>
    <div aria-hidden="true" class="line"><i class="blue" style="--v:{wins}"></i>
    <i class="grey" style="--v:{ties}"></i><i class="orange" style="--v:{losses}"></i></div>
    <div class="stats">
    <span><b>{wins}</b> wins &nbsp; {ties} neutral &nbsp; <b>{losses}</b> losses</span>
    <span class="mono">95% [{points(lo)}, {points(hi)}] &nbsp; adjusted p {prob(data["primary"][name])}</span>
    </div></div>"""


def heading(title, detail):
    return f'<div class="heading"><h2>{title}</h2><span class="tag">{detail}</span></div>'


def tile(number, denominator, label, note):
    return f"""<div><strong>{number}<small> / {denominator}</small></strong>
    <b>{label}</b><p>{note}</p></div>"""


def first(data, analysis):
    decisions = data["passed"]
    safe = data["safe"]
    support = data["totals"]["open"]
    design = data["totals"]["practical"]
    conclusion = (
        "The combined method cleared the bar"
        if data["recommend"]
        else "The combined method did not clear the bar"
    )
    introduction = (
        "The trial supports D on this workflow. Check the limits before extending the result to another setting."
        if data["recommend"]
        else "The trial does not justify a switch to D. Missing a threshold leaves smaller effects and differences between tasks open."
    )
    if decisions == {"practical/UD": True, "open/AD": False, "practical/AD": False}:
        conclusion = "D beat unaided advice. Its advantage over A is unproven."
        introduction = "Keep the simpler search as the reference. No method fully answered more than eight of the 300 open evidence questions."
    fixed = data["comparisons"]["practical/UA"]
    question = "Does deeper search improve advice?"
    extra = analysis["sensitivity"]["open/AD"]["unanimous_difference"]
    metric = analysis["agreement"]["practical"]
    du = metric["DU"]
    return page(
        1,
        question,
        f"""
    <p><b>D</b> lets an AI search again, consult a handbook and look for different player reactions.
    <b>A</b> uses the same first search with fixed follow-ups.
    <b>U</b> writes a design without reports. Only the final advice reaches the design judges.</p>
    <section class="halo"><h2>{conclusion}</h2>
    <p><b>{sum(decisions.values())} of 3 main comparisons</b> and <b>{sum(safe.values())} of 3 safety checks</b> passed. {introduction}</p></section>
    {heading("How often D improved the result", "300 paired requests per row")}
    <div class="leg"><span><i class="dot blue"></i>D wins</span>
    <span><i class="dot grey"></i>Neutral or unresolved</span>
    <span><i class="dot orange"></i>D loses</span></div>
    <section>{"".join(chart(data, k) for k in PRIMARY)}</section>
    <p class="note">Each margin is wins minus losses divided by 300, in percentage points.
    Each comparison needs at least +10 points, a positive lower 95% bound from resampling 25 authors
    and a two-sided paired sign test below .05 after Holm correction.</p>
    {heading("Did the answers respect the evidence and rules?", "D · both reviewers")}
    <p class="note"><b>Additional comparison.</b> Against U, the simpler A recorded {fixed["wins"]} wins, {fixed["losses"]} losses and {fixed["unresolved"]} neutral decisions.
    This comparison was outside the three primary tests. All methods tied on rule compliance.</p>
    <div class="trio">
    {tile(support["D"]["complete"], 300, "Fully supported", f"A reached {support['A']['complete']}. D also provided partial support on {support['D']['useful'] - support['D']['complete']} other requests.")}
    {tile(design["D"]["legal"], 300, "Feasible changes", f"A reached {design['A']['legal']} and U reached {design['U']['legal']}. D needed at least {max(285, max(design[k]['legal'] for k in 'AU') - 6)}.")}
    {tile(design["D"]["test"], 300, "Testable choices", f"A reached {design['A']['test']} and U reached {design['U']['test']}. Reviewers looked for a real choice and a falsifiable check.")}
    </div>
    <p class="note"><b>Flags from either reviewer.</b>
    D recorded {support["D"]["flagged"]} on evidence and {design["D"]["flagged"]} on design.
    The limits were {min(15, support["A"]["flagged"] + 6)} and {min(15, design["A"]["flagged"] + 6)} after applying the comparison with A.</p>
    <section class="shade"><h3>How much did the reviewers agree?</h3>
    <p class="note">Complete credit requires two positive votes. If both also had to agree the alternative was incomplete,
    D would have {extra["wins"]} wins and {extra["losses"]} losses against A on evidence.
    In design, both ranked D relative to U the same way on {du["match"]} of {du["n"]} requests, including shared ties.
    All reviewers are AI contexts in one model family. This study cannot measure human enjoyment.</p></section>
    """,
        analysis["key"],
    )


def table(labels, rows):
    headers = "".join(f'<th scope="col">{label}</th>' for label in labels)
    body = ""
    for arm, values in rows.items():
        cells = "".join(f"<td>{v}</td>" for v in values)
        mark = ' class="marked"' if arm == "D" else ""
        body += f"<tr{mark}><td><b>{arm}</b>{LABELS[arm]}</td>{cells}</tr>"
    return f'<div class="scroll"><table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table></div>'


def second(data, analysis, costs):
    totals = data["totals"]
    observations = {}
    controls = {}
    for a in LABELS:
        practice = totals["practical"][a]
        full = totals["open"].get(a, {})
        observations[a] = [
            full.get("complete", "—"),
            full.get("useful", "—"),
            full.get("flagged", "—"),
            practice["legal"],
            practice["test"],
            practice["flagged"],
        ]
        if a != "U":
            known = totals["pairs"][a]
            over = totals["stress"][a]
            controls[a] = [known[k] for k in ("first4", "both", "cited")] + [
                over["complete"],
                over["flagged"],
            ]
    support = table(
        [
            "Method",
            "Full<br>support",
            "At least<br>partial",
            "Evidence<br>flags",
            "Legal<br>edit",
            "Testable<br>choice",
            "Design<br>flags",
        ],
        observations,
    )
    control = table(
        [
            "Method",
            "Both in<br>four",
            "Both in<br>eight",
            "Both<br>cited",
            "Qualified<br>answer",
            "Overreach<br>flags",
        ],
        controls,
    )
    failures = analysis["attribution"]["open"]["D"]
    n_uncertain = failures.get("undetermined", 0)
    lost = failures.get("lost_at_selection", 0)
    considered = failures.get("available_to_writer", 0) + failures.get(
        "same_citations_incomplete", 0
    )
    extra = (
        analysis["sensitivity"]["open/AD"]["overlap"]
        + analysis["sensitivity"]["practical/AD"]["overlap"]
    )
    raw = costs["study"]
    return page(
        2,
        "What changed at each step?",
        f"""
    <p>All searches used 16,570 player statements in six genres. H uses the request’s wording.
    A–D read up to 24 reports, selecting up to eight for the writer. B adapts A’s query. C adds handbook navigation. D adds opinion cues.</p>
    {heading("Questions written without access to the library", "300 evidence · 300 design")}
    {support}
    <p class="note" style="margin-top:9px">Each column counts requests out of 300.
    At least partial includes full support. A flag from either reviewer blocks credit. One failed initial search and nine failed first readings remain in the study.</p>
    {heading("Retrieval and overreach checks", "144 pairs · 60 stress tests")}
    {control}
    <div class="two">
    <p><b>Known pairs.</b> The first three columns track the exact reports authors used for 144 questions. Other reports can still support a good answer.</p>
    <p><b>Overreach.</b> On 60 requests asking for more than anecdotes can establish, a reasoned limit can earn full credit.</p></div>
    {heading("Where a useful account might be lost", "D · 300 evidence requests")}
    <p class="note">For each miss, we looked for a set of citations that supported a complete answer under another method.</p>
    <div class="trio">
    {tile(n_uncertain, 300, "Still unexplained", "No method gave a complete answer. The cause remains unknown.")}
    {tile(lost, 300, "Lost during selection", "A qualifying set appeared among candidates and fell out before writing.")}
    {tile(considered, 300, "Reached the writer", "The writer saw a qualifying set and still fell short.")}</div>
    <p class="note">D completed {failures.get("success", 0)} requests. For each of the {300 - n_uncertain} questions any method answered fully, D retrieved at least one qualifying set. Other adequate sources may exist.</p>
    <section class="shade"><p class="note"><b>Audit trail.</b>
    Text overlap checks flagged {extra} of 600 natural requests. All stayed in the trial. Identical inputs shared a response, giving 3,947 submissions for 4,320 assignments. Including development, {raw["calls"]:,} DeepSeek calls cost ¥{raw["charged"] / costs["scale"]:.4f}. Agent time, hosting and earlier studies are excluded.</p></section>
    """,
        analysis["key"],
    )


def document(data, analysis, costs):
    style = (HERE / "layout.css").read_text()
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
    <title>FunAtlas · Engine decision</title><style>{style}</style></head>
    <body>{first(data, analysis)}{second(data, analysis, costs)}</body></html>"""


def main():
    data = read(OUT / "results.json")
    analysis = read(DEST / "analysis.json")
    costs = read(DEST / "resources.json")
    check((ROOT / "FunAtlas-Decision-Audit.zip").is_file(), "Replay the exported votes first")
    check(read(DEST / "roles.json")["checked"]["writers"]["items"] == 3947, "Changed count")
    (ROOT / "FunAtlas-Engine-Decision.html").write_text(document(data, analysis, costs))


if __name__ == "__main__":
    main()
