"""Build one offline file from the frozen requests, replies and grades. Never issue requests."""

from __future__ import annotations

import argparse
from pathlib import Path

from scripts.companion.demo.build import checksum, embed
from scripts.companion.knowledge import load
from scripts.companion.precedent import transport

from .. import comparison, conditional, protocol, run
from ..conditional import unpack
from ..meter import HERE, read
from ..recheck import replies

ASSETS = Path(__file__).parent


def require(ok):
    if not ok:
        raise ValueError("An archived question, answer, source or grade has changed.")


def ref_keys(c):
    return c.get("arms", {"library": {"keys": c.get("keys", []), "rows": c.get("notes", [])}})


def record(answer):
    return dict(
        original=answer.content,
        request=answer.input_sha256,
        milliseconds=round(answer.ms),
        usage=answer.usage.model_dump(),
    )


def main_panel(doc, summary, kind):
    facts = kind == "fact"
    design = kind == "design"
    scores = summary["per_item"]
    if kind != "player":
        scores = scores["facts" if facts else "design"]
    cases = [c for c in doc["inputs"]["cases"] if c.get("test", "player") == kind]
    received = replies(doc)
    panel = []
    for c, s in zip(cases, scores, strict=True):
        t = c["task"]
        i = t["id"]
        require(i == s["id"])
        results = {}
        for name, context in c["arms"].items():
            a = received[kind + "-" + name, i]
            results[name] = dict(
                **record(a), keys=context["keys"], score=None if design else s["arms"][name]
            )
        votes = {}
        if design:
            for j, pair in enumerate(protocol.PAIRS):
                key = "-".join(pair)
                votes[key] = dict(
                    **s["pairs"][key],
                    orders=[
                        dict(
                            first=protocol.pair_names(t, pair, m)[0],
                            decision=protocol.ballot(
                                t, pair, m, received.get((f"judge-{j}-{m}", i))
                            ),
                        )
                        for m in range(2)
                    ]
                    if t["text"]
                    else [],
                )
            outcome = votes["companion-unaided"]["result"]
        elif facts:
            outcome = results["unaided"]["score"]["status"]
        else:
            before = results["unaided"]["score"]
            outcome = (
                "matched"
                if before["match"]
                else "unknown"
                if before["status"] == "unknown"
                else "other"
            )
        panel.append(dict(task=t, arms=results, category=outcome, votes=votes))
    return panel


def analogy_panel(doc, scores):
    panel = []
    received = replies(doc)
    for c, s in zip(doc["inputs"]["rows"], scores["items"], strict=True):
        i = c["id"]
        require(s["id"] == i)
        results = {}
        for name in ("memory", "library"):
            a = received["cm-" + name, i]
            status, example = comparison.candidate(c, name, transport(a))
            normalized = example if status == "answered" else None
            results[name] = dict(
                **record(a),
                keys=c["keys"] if name == "library" else [],
                score=s[name],
                decoded=normalized,
            )
        panel.append(
            dict(
                task={k: c[k] for k in ("id", "text", "genre")},
                arms=results,
                category="missing"
                if any(s[name]["status"] != "answered" for name in results)
                else "supported"
                if s["library"]["useful"] and s["library"]["supported"]
                else "other",
            )
        )
    return panel


def data():
    k = load()
    sources = {}
    studies = {}
    for file, result, verify in [
        ("study", "results", run.verify),
        ("players", "player-results", conditional.verify),
        ("comparison", "comparison-results", comparison.verify),
    ]:
        doc = unpack(HERE / (file + ".json.gz"))
        scores = read(HERE / (result + ".json"))
        require(doc["inputs"]["edition"] == k.revision and verify(doc) == scores)
        items = doc["inputs"].get("cases", doc["inputs"].get("rows"))
        for c in items:
            for row in ref_keys(c).values():
                for key, ref in zip(row["keys"], row["rows"], strict=True):
                    if key not in sources:
                        n = k.inspect(key)["evidence"]
                        sources[key] = {
                            field: n.get(field)
                            for field in (
                                "app",
                                "game",
                                "recorded",
                                "version",
                                "statement",
                                "limit",
                                "digest",
                                "source",
                                "url",
                                "wiki",
                            )
                        }
                    require(
                        sources[key]["statement"] == ref["text"]
                        and sources[key]["game"] == ref["game"]
                    )
        if file == "comparison":
            studies["comparison"] = analogy_panel(doc, scores)
        else:
            for kind in ("fact", "design") if file == "study" else ("player",):
                studies[kind] = main_panel(doc, scores, kind)
    for kind in ("fact", "player"):
        for item in studies[kind]:
            t = item["task"]
            require(sources[t["key"]]["digest"] == t["document"])
    require(all(len(v) == len({x["task"]["id"] for x in v}) == 120 for v in studies.values()))
    return dict(edition=k.revision, studies=studies, sources=sources)


def render(payload):
    script = '"use strict";\nconst lab=' + embed(payload) + ";\n" + (ASSETS / "app.js").read_text()
    css = (ASSETS / "style.css").read_text()
    policy = f"default-src 'none'; script-src {checksum(script)}; style-src {checksum(css)}; base-uri 'none'; form-action 'none'"
    return (
        (ASSETS / "index.html")
        .read_text()
        .replace("POLICY", policy)
        .replace("STYLE", css)
        .replace("SCRIPT", script)
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("dist/FunAtlas-Experiments.html"))
    args = p.parse_args()
    payload = data()
    html = render(payload)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as file:
        file.write(html)
    print(
        f"Verified 480 assignments and {len(payload['sources'])} unique references. Open {args.out}."
    )


if __name__ == "__main__":
    main()
