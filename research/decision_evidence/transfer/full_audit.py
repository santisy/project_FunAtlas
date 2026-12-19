"""Independent check of material relevance and attributed analogies."""

from __future__ import annotations

from ..author import TASKS
from ..common import check, digest, fingerprint, read, save, seal, sort_key
from ..masked import choose
from . import fit_audit
from .corpus import HERE, ROOT
from .full_fit import data
from .full_select import SELECTIONS

FIT = HERE / "full-labels.tsv"
BRIDGES = HERE / "analogies.tsv"


def unused():
    tasks = {k: dict(v, group="primary") for k, v in read(TASKS).items()}
    seen = set(fit_audit.sample()) | {q for q, _, _ in choose(tasks)}
    return [q for q, t in tasks.items() if t["status"] == "ok" and q not in seen]


def prepare():
    docs, tasks, picks = data()
    review = read(SELECTIONS)
    free = unused()
    selected = []
    for b in sorted({t["batch"] for t in tasks.values()}):
        avail = [q for q in free if tasks[q]["batch"] == b]
        selected += sorted(avail, key=lambda q: sort_key("take-full", q))[:2]
    selected.sort(key=lambda q: sort_key("mix-full", q))
    labels = []
    project = []
    for i, q in enumerate(selected, 1):
        keys = sorted(set(picks[q].values()) - {None}, key=lambda k: sort_key("show", [k, q]))
        labels.append((q, keys))
        statements = " | ".join(docs[k]["role"] + " " + docs[k]["text"] for k in keys) or "-"
        project.append(f"{i} {tasks[q]['question']} || {statements}")
    bridges = {
        (q, v["key"], v["bridge"])
        for q, choices in review.items()
        for v in choices.values()
        if v["key"]
    }
    anchors = sorted(bridges, key=lambda t: sort_key("check-bridge", list(t)))[:72]
    material = [
        f"{i} {tasks[q]['question']} || {docs[k]['role']} {docs[k]['text']} >>> {b}"
        for i, (q, k, b) in enumerate(anchors, 1)
    ]
    seal(
        "f-read-01",
        method=fingerprint(HERE / "full-audit.md"),
        program=fingerprint(HERE / "full_audit.py"),
        samples=digest([project, material]),
    )
    save(ROOT / "blind-all.json", project)
    save(ROOT / "blind-bridge.json", material)
    return labels, anchors


def read_marks(path, choices, n):
    marks = path.read_text().strip().splitlines()
    check(len(marks) == n, "Short reading")
    out = []
    for i, line in enumerate(marks, 1):
        j, code, why = line.split("\t")
        check(i == int(j) and code and len(why) > 8 and set(code) <= set(choices), "Invalid label")
        out.append(code)
    return out


def ratings():
    labels, anchors = prepare()
    paper = read_marks(FIT, "DPW-", len(labels))
    bridges = read_marks(BRIDGES, "SRUN", len(anchors))
    seal("f-read-02", fit=fingerprint(FIT), judgments=fingerprint(BRIDGES))
    out = {}
    for (q, keys), code in zip(labels, paper, strict=True):
        check((not keys) == (code == "-") and (not keys or "-" not in code), "Unexpected blank")
        out[q] = dict(zip(keys, code if keys else "", strict=True))
    check(all(len(c) == 1 for c in bridges), "Duplicate analogy code")
    return out, dict(zip(anchors, bridges, strict=True))


if __name__ == "__main__":
    groups = prepare()
    print("Intact, not previously read", len(unused()), "sampled", list(map(len, groups)))
