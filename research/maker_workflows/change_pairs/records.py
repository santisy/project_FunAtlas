"""Enumerate the same-game product without looking at a design question."""

from collections import Counter, defaultdict
from pathlib import Path

from funatlas.studio import snapshot, timeline
from research.maker_workflows.architecture.common import REVISION, check, digest, save

HERE = Path("research/maker_workflows/change_pairs")
OUT = Path(".cache/work/change_pairs")
INPUT = OUT / "universe.json"


def census(pack):
    check(pack.revision == REVISION, "Changed release")
    sides = defaultdict(list)
    for k, n in sorted(pack.notes.items()):
        if pack.sources[n.source].channel in {"review", "discussion"}:
            sides[pack.apps[k]].append(k)
    groups = {}
    texts = {}
    facts = {}
    dates = Counter()
    for change in sorted(pack.changes):
        title = pack.apps[change]
        if title not in sides:
            continue
        groups[change] = dict(game=title, genre=pack.genres[title], players=sides[title])
        for key in [change, *sides[title]]:
            n = pack.notes[key]
            s = pack.sources[n.source]
            texts[key] = n.statement
            facts[key] = dict(
                game=title,
                genre=pack.genres[title],
                channel=s.channel,
                span=n.span.sha256,
                document=s.sha256,
            )
        for player in sides[title]:
            try:
                signed = timeline.gap(pack, player, change)
            except ValueError:
                timing = "unknown"
            else:
                timing = "earlier" if signed < 0 else "later"
            dates[timing] += 1
    return dict(edition=pack.revision, groups=groups, texts=texts, facts=facts, dates=dict(dates))


def main():
    stats = census(snapshot.load().pack)
    groups = stats["groups"]
    facts = stats["facts"]
    check(len({t["game"] for t in groups.values()}) == 949, "Game universe")
    check(sum(len(t["players"]) for t in groups.values()) == 14991, "Wrong size")
    check(
        stats["dates"].get("earlier") == 2790 and stats["dates"].get("later") == 3334,
        "Timing rule differs",
    )
    save(INPUT, stats)
    print("Universe", digest(stats))
    print("Records", len(groups), len(facts), len({v["document"] for v in facts.values()}))
    print("By channel", Counter(t["channel"] for t in facts.values()))
    print("By dates", stats["dates"])


if __name__ == "__main__":
    main()
