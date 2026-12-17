"""Check every judgment against the prompts and responses from the actual study."""

import csv
from collections import Counter

from . import agent_panel, confirmation, decision_client, panels, semantic, sessions
from .bench import ROOT, read
from .grades import NAMES, fp, pair, read_panel, require, summary
from .prompt_seal import digest, read_verified


def inputs():
    data = {"original": sessions.development(), "confirm": {}}
    for who in ("north", "south"):
        with (ROOT / "hosted" / who / "cases.tsv").open(encoding="utf8") as f:
            for i, r in enumerate(csv.DictReader(f, delimiter="\t"), 1):
                data["confirm"][who[0] + f"{i:02}"] = r
    for k in ("replicate", "bridge"):
        data[k] = read(ROOT / k / "tasks.json")
    return data


def restored(name, docs, studies, final):
    if name in ("dev-design", "dev-source"):
        return panels.development(name.split("-")[1])
    if name == "agent-source":
        return agent_panel.outputs()
    if name == "semantic-source":
        for i in range(6):
            folder = ROOT / "semantic" / str(i)
            require(
                (folder / "answers.tsv").read_bytes() == (folder / "cases.tsv").read_bytes(),
                "Changed client answer",
            )
        return semantic.display(semantic.tasks())
    if name.startswith("decision-"):
        items = decision_client.tasks()
        return decision_client.display(items, decision_client.responses(items), name.split("-")[-1])
    lab = name.rsplit("-", 1)[0]
    group = final["group"]
    rows = read(ROOT / lab / "results.json")
    origin = lab if lab in studies else "replicate"
    prompts = {}
    answers = {}
    for q, t in studies[origin].items():
        if (t.get("kind") == "design") != (group != "source"):
            continue
        fields = {k: v for k, v in t.items() if v and k not in {"genre", "kind"}}
        if group == "design":
            fields = {k: v for k, v in fields.items() if k not in {"followup", "observation"}}
        prompts[q] = fields
        answers[q] = {}
        for arm, reply in rows[q].items():
            turns = reply["turns"]
            first = panels.present(turns[0]["result"], docs)
            answers[q][arm] = (
                dict(first=first, second=panels.present(turns[1]["result"], docs))
                if group == "followup"
                else first
            )
    return prompts, answers


def all_grades():
    docs = panels.documents()
    studies = inputs()
    reports = {}
    repeats = {}
    for name in NAMES:
        data = read_panel(ROOT / name)
        raw = restored(name, docs, studies, data)
        require(
            raw == (data["prompts"], data["responses"]),
            "Presentation differs from original " + name,
        )
        require(
            panels.ballots(ROOT / name, data["group"]) == data["individual"], "Unexpected votes"
        )
        reports[name] = summary(name, data)
        if name in ("replicate-source", "support-dev-source", "answer-dev-source"):
            frozen = fp(
                {q: (data["prompts"][q], r["published"]) for q, r in data["responses"].items()}
            )
            repeats[name] = frozen
        print("Reconstructed", name, data["n"], flush=True)
    require(len(set(repeats.values())) == 1, "Different comparator in re-read")
    return reports


def local():
    confirmation.verify()
    path = ROOT / "local"
    for name, value in read(path / "proof.json")["files"].items():
        require(digest((path / name).read_bytes()) == value, "Changed text index results")
    ids = read(path / "records.json")
    lists = read(path / "lists.json")
    votes = [
        {k: v for i in range(4) for k, v in confirmation.read_grades(path / (s + str(i))).items()}
        for s in ("left", "right")
    ]
    require(all(set(v) == set(ids) for v in votes), "Incomplete record votes")
    prompts = read_verified()
    index = {(r["q"], key): code for code, r in ids.items() for key in r["keys"]}
    output = {}
    for measure in ("direct", "first", "useful"):
        supported = {
            c
            for c in ids
            if {
                "direct": votes[0][c] == votes[1][c] == "direct",
                "useful": all(v[c] != "none" for v in votes),
                "first": votes[0][c] == "direct",
            }[measure]
        }
        for n in (1, 3, 8):
            output[measure + "@" + str(n)] = pair(
                *(
                    [
                        any(index[q, k] in supported for k in lists[a][q]["keys"][:n])
                        for q in prompts
                    ]
                    for a in confirmation.ARMS
                )
            )
    output.update(
        judgments=len(ids),
        agreement=sum(votes[0][k] == votes[1][k] for k in ids),
        list_lengths={
            a: dict(Counter(str(len(row["keys"])) for row in rows.values()))
            for a, rows in lists.items()
        },
    )
    require(output == read(path / "score.json"), "Study readout mismatch")
    return output
