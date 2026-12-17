"""Restore bounded neighbouring windows from the same unedited document for private review."""

from collections import Counter, defaultdict
from dataclasses import asdict

from scripts.studio.field.release import SENSITIVE

from .archive import INDEX, PRIVATE, authenticate, eligible, ix
from .archive_search import load
from .cohort import development, immutable, require
from .raw_panel import grades

MAX_CHARS = 900


def restore(h, extras):
    """At most one nearby non-overlapping span on either side. Never fill skipped bytes."""

    def clean(r):
        return (
            r.sha256 == h.sha256
            and r.app == h.app
            and r.span != h.span
            and eligible(r)
            and not SENSITIVE.search(r.text)
        )

    left = [r for r in extras if 0 <= h.start - r.end <= 8 and clean(r)]
    right = [r for r in extras if 0 <= r.start - h.end <= 8 and clean(r)]
    # A single short sentence on each side is preferred to carrying two distant clauses.
    before = min(left, key=lambda r: (h.start - r.end, len(r.text)), default=None)
    after = min(right, key=lambda r: (r.start - h.end, len(r.text)), default=None)
    all_parts = [h]
    for r in (after, before):
        if r and len(r.text) + sum(len(m.text) for m in all_parts) <= MAX_CHARS:
            all_parts.append(r)
    return sorted(all_parts, key=lambda x: x.start)


def materialize(tasks, arm):
    by_genre = defaultdict(dict)
    for q, rows in arm.items():
        for h in rows:
            require(eligible(h) and not SENSITIVE.search(h.text), "Ineligible center")
            by_genre[tasks[q]["genre"]][h.key] = h
    result = {}
    for genre, hits in by_genre.items():
        selected = {(h.app, h.sha256) for h in hits.values()}
        with ix._open(INDEX, genre) as db:
            mapping = {}
            for i, app, sha in db.execute(
                "SELECT rowid,app,sha FROM documents WHERE language='english'"
            ):
                if (app, sha.hex()) in selected:
                    mapping[i] = (app, sha.hex())
            require(len(mapping) == len(selected), "Document identity changed")
            extra = defaultdict(list)
            slots = ",".join("?" for _ in mapping)
            for doc, start, text in db.execute(
                f"SELECT doc,start,text FROM passages WHERE doc IN ({slots})", tuple(mapping)
            ):
                app, sha = mapping[doc]
                extra[(app, sha)].append(ix._hit(app, "english", text, sha, start))
        for h in hits.values():
            group = extra[h.app, h.sha256]
            require(h in group, "Lost center")
            result[h.key] = restore(h, group)
    authenticate(
        (tasks[q]["genre"], part) for q, rows in arm.items() for h in rows for part in result[h.key]
    )
    return result


def show(parts):
    # Keep the visible separation between independently authorised review fragments.
    return " […] ".join(h.text for h in parts)


def run():
    tasks = development()
    rankings = load("development", tasks)
    arm = {q: groups["varied"][:8] for q, groups in rankings.items()}
    ctx = materialize(tasks, arm)
    print("Recovered", Counter(len(parts) for parts in ctx.values()))
    folder = PRIVATE / "context"
    immutable(
        folder / "sources.json", {key: [asdict(h) for h in value] for key, value in ctx.items()}
    )
    prior = grades("alternative")
    print("Compared", sum(h.key in prior[q] for q, hits in arm.items() for h in hits))
    # Repeat a complete display including identical centers to estimate reader variation.
    from .context_panel import issue

    issue(folder, tasks, arm, ctx)


if __name__ == "__main__":
    run()
