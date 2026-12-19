"""Recompute original byte and passage digests. Emit identifiers and aggregated counts only."""

from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256

from funatlas.studio.reader import no_duplicates
from funatlas.studio.wiki import WikiReference
from research.design_knowledge.audit import library
from scripts.studio.field.capture import STREAMS
from scripts.studio.field.pagination_frame import ARCHIVE, archive_path

from .common import WORK, check, digest, read, save
from .transfer.corpus import admissible

LOCAL = WORK / "integrity.json"


def match(source, note, payload):
    return bool(
        note.digest == source.sha256 and source.resolves(payload) and note.span.check(payload)
    )


def validate(pack):
    required = defaultdict(lambda: defaultdict(list))
    kinds = {}
    for key, note in pack.notes.items():
        source = pack.sources[note.source]
        kinds[key] = source.channel
        required[pack.apps[key], source.channel][note.digest].append(key)
    verified = {}

    def accept(app, role, row):
        wanted = required.get((app, role))
        if not wanted:
            return
        encoded = row["text"].encode()
        sha = row.get("sha256") or sha256(encoded).hexdigest()
        todo = wanted.get(sha)
        if not todo:
            return
        for key in todo:
            n = pack.notes[key]
            s = pack.sources[n.source]
            if role == "announcement" and s.gid != row["gid"]:
                continue
            if role == "discussion" and s.discussion.url != row["url"]:
                continue
            if role == "wiki":
                ref = WikiReference.model_validate({k: v for k, v in row.items() if k != "text"})
                check(ref == s.wiki, "Wiki identity changed")
            check(match(s, n, encoded), "Matching source identity with invalid bytes")
            verified[key] = role
        if all(k in verified for k in todo):
            del wanted[sha]

    for role, leaf in [("discussion", "forums.jsonl"), ("wiki", "wiki/import.jsonl")]:
        path = ARCHIVE / leaf
        check(path.is_file() and not path.is_symlink(), "Missing local collection")
        import json

        with path.open("rb") as f:
            for line in f:
                row = json.loads(line, object_pairs_hook=no_duplicates)
                accept(row["app"], role, row)
    for i, app in enumerate(sorted({app for app, _ in required}), 1):
        if i % 1000 == 0:
            print(i, "games", len(verified), "matched", flush=True)
        for name in STREAMS:
            channel = "announcement" if name == "patch" else "review"
            if not required.get((app, channel)):
                continue
            path = archive_path(app) / (name + ".json")
            if not path.exists():
                continue
            check(not path.is_symlink() and path.is_file(), "Unexpected archive type")
            page = read(path)
            check(page["app"] == app and page["stream"] == name, "Unexpected archive identity")
            for row in page["records"]:
                accept(app, channel, row)
    missing = sorted(set(kinds) - set(verified))
    summary = dict(
        edition=pack.revision,
        counts=dict(Counter(kinds.values())),
        matched=dict(Counter(verified.values())),
        matched_keys=digest(sorted(verified)),
        unmatched=missing,
        unmatched_exposed=[k for k in missing if admissible(pack.notes[k].statement)],
    )
    return summary


if __name__ == "__main__":
    summary = validate(library())
    print({k: len(v) if type(v) is list else v for k, v in summary.items()})
    save(LOCAL, summary)
