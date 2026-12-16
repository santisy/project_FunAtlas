"""Choose public reference questions without using retrieval results or provider output."""

import csv
from hashlib import sha256

from funatlas.studio.fieldwork import Observation, expanded_pack
from funatlas.studio.pack import rows

from .field.audit import require, tsv
from .field.questions import AUDITS, DATA, GROUPS, PILOT_WIKI, channel, exclusions

ORDER = "funatlas-v04-reference-1/"
STYLES = ("brief", "direct", "implicit", "brief", "implicit", "direct")
REQUESTS = ("wiki", "update", "forum", "en", "zh", "update")
QUESTIONS = AUDITS / "reference/questions.tsv"


def targets(pack):
    banned = exclusions(AUDITS)
    games = {pack.apps[r["key"]] for r in tsv(AUDITS / "dialogue/collection.tsv")}
    aliases = {g.key: app for app, g in pack.games.items()}
    aliases.update({f"g{app}": app for app in pack.catalog})
    for row in tsv(AUDITS / "dialogue/holdout.tsv"):
        game = row["key"].rsplit("-", 2)[0]
        games.add(aliases[game])
    by_group = {g: [] for g in GROUPS}
    for path in ["observations.jsonl", "rules.jsonl"]:
        for row in rows(DATA / path, Observation):
            if row.note.key not in banned and not (row.source.wiki and row.app in PILOT_WIKI):
                by_group[pack.genres[row.app]].append(row)
    n = 0
    for group, pool in by_group.items():
        ordered = sorted(
            pool, key=lambda r: (sha256((ORDER + r.note.key).encode()).digest(), r.note.key)
        )
        for style, kind in zip(STYLES, REQUESTS, strict=True):
            eligible = [r for r in ordered if r.app not in games]
            row = next((r for k in (kind, "en") for r in eligible if channel(r) == k), eligible[0])
            games.add(row.app)
            n += 1
            yield (f"r{n:02d}", group, style, channel(row), pack.catalog[row.app].title, row)


def questions(pack, path=QUESTIONS):
    result = []
    for item, (ident, _, style, _, title, target) in zip(tsv(path), targets(pack), strict=True):
        require(list(item) == ["id", "history", "question"], "Unexpected answer-key fields")
        history, question = item["history"], item["question"]
        text = history + " " + question
        require(
            item["id"] == ident
            and 5 <= len(question) <= 600
            and len(history) <= 500
            and ((style == "brief") == bool(history))
            and ((style == "direct") == (title in question))
            and ((style == "brief") == (title in history))
            and target.note.key not in text
            and target.note.statement not in text,
            f"Unexpected reference prompt {ident}",
        )
        result.append(item | dict(key=target.note.key, style=style))
    require(len(result) == 36, "Missing prompts")
    return result


if __name__ == "__main__":
    import sys

    pack = expanded_pack()
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(["id", "genre", "style", "role", "game", "statement"])
    for ident, group, style, role, title, row in targets(pack):
        writer.writerow([ident, group, style, role, title, row.note.statement])
