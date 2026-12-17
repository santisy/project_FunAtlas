"""Fix legacy question fingerprints before the new authors start. No answer labels enter the index."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict

from .common import BASE, digest, read, save
from .requests import OLD, normalized

ARCHIVE = BASE / "edition/legacy-trigrams.json"


def hashes(query):
    key = normalized(query)
    words = key.split()
    triples = sorted({digest(words[i : i + 3])[:24] for i in range(len(words) - 2)})
    return digest(key), triples


def build():
    engine = OLD.parent / "engine"
    files = (
        list(engine.glob("*/*/cases.tsv"))
        + list(engine.glob("blind/*/prompts.tsv"))
        + list(OLD.glob("targets/*/questions.tsv"))
        + list(OLD.glob("mapping/author/*/questions.tsv"))
        + list(OLD.glob("*/cases.tsv"))
    )
    prompts = {}
    counts = Counter()

    def add(query, study):
        if query and query != "-":
            key, grams = hashes(query)
            if len(grams) >= 2:
                counts[study] += 1
                prompts[key] = grams

    for r in read(BASE / "dev/full/inputs.json").values():
        add(r["query"], "development")
    for tasks in read(OLD / "published/evidence.json")["tasks"].values():
        for r in tasks.values():
            add(r["question"], "published")
    for path in sorted(files):
        with path.open(encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                for field in ("question", "altered", "followup"):
                    add(row.get(field), "engine" if engine in path.parents else "synthesis")
    save(ARCHIVE, dict(histogram=dict(counts), hashes=prompts))
    print("Earlier prompts", len(prompts), counts, digest(prompts))


def matches(tasks, earlier):
    postings = defaultdict(set)
    sizes = {}
    lookup = defaultdict(set)
    batch = {}
    for key, tokens in earlier.items():
        for g in tokens:
            postings[g].add(("dev", key))
        sizes["dev", key] = len(tokens)
        lookup[key].add(("dev", key))
    for q, t in tasks.items():
        if not t["question"]:
            continue
        key, tokens = hashes(t["question"])
        batch[q] = key, tokens
        for g in tokens:
            postings[g].add(("new", q))
        sizes["new", q] = len(tokens)
        lookup[key].add(("new", q))
    out = {}
    for q, (key, grams) in batch.items():
        counts = Counter(c for g in grams for c in postings[g] if c != ("new", q))
        exact = lookup[key] - {("new", q)}
        result = {}
        for where in ("dev", "new"):
            near = []
            peak = 0.0
            for match, n in counts.items():
                if match[0] != where:
                    continue
                other = sizes[match]
                jaccard = n / (other + len(grams) - n)
                peak = max(peak, jaccard)
                if jaccard >= 0.5 or (n >= 8 and n / min(other, len(grams)) >= 0.8):
                    near.append(match[1])
            result[where] = dict(
                exact=sorted(m for w, m in exact if w == where),
                near=sorted(near),
                peak=round(peak, 6),
            )
        out[q] = result
    return out


if __name__ == "__main__":
    build()
