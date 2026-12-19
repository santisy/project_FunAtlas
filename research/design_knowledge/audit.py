"""Census and fixed statement sample. All inputs are local and immutable."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from funatlas.studio import interactions, snapshot

HERE = Path(__file__).parent
WORK = Path(".cache/work/knowledge")
REVISION = "c7bce2f3e8ba63bc248030ba3be2e6eb83c536d7f21bf43941cec70f3ced5254"
STRATA = ("paired_fields", "remaining_reviews", "discussion", "wiki", "announcement")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rank(role, key):
    return sha256(f"funatlas-design-01|{role}|{key}".encode()).hexdigest()


def library():
    pack = snapshot.load().pack
    require(pack.revision == REVISION, "Wrong snapshot")
    return pack


def both(note):
    exp = note.experience
    return bool(exp and exp.condition and exp.response)


def strata(pack):
    groups = defaultdict(list)
    for key, note in pack.notes.items():
        channel = pack.sources[note.source].channel
        if channel == "review":
            channel = "paired_fields" if both(note) else "remaining_reviews"
        groups[channel].append(key)
    require(set(groups) == set(STRATA), "Unexpected source types")
    return groups


def sample(groups):
    keys = [
        (key, group)
        for group in STRATA
        for key in sorted(groups[group], key=lambda k: rank("draw", k))[:48]
    ]
    require(len(dict(keys)) == 240, "Short or overlapping samples")
    return dict(sorted(keys, key=lambda pair: rank("read", pair[0])))


def census(pack):
    games = defaultdict(set)
    channels = Counter()
    paired = Counter()
    played = set()
    changes = set()
    for key, note in pack.notes.items():
        source = pack.sources[note.source]
        games[source.channel].add(pack.apps[key])
        channels[source.channel] += 1
        if both(note):
            paired[source.channel] += 1
        subjects = {(pack.apps[key], t) for t in note.topics}
        if source.channel in {"review", "discussion"}:
            played.update(subjects)
        if source.channel == "announcement":
            changes.update(subjects)
    players = games["review"] | games["discussion"]
    updates, rules = games["announcement"], games["wiki"]
    games["listing"] = {s.app for s in pack.proposals.values()}
    channels["listing"] = len(pack.proposals)
    require(channels.total() == len(pack.apps), "Unexpected search volume")
    links = interactions.load(pack)
    return dict(
        snapshot=pack.revision,
        records=channels.total(),
        catalog=len(pack.catalog),
        titles=len(set(pack.apps.values())),
        channels=dict(channels),
        titles_by_channel={k: len(v) for k, v in games.items()},
        player_titles=len(players),
        player_and_change=len(players & updates),
        player_and_rule=len(players & rules),
        rule_change_player=len(players & rules & updates),
        player_change_same_topic=len({app for app, _ in played & changes}),
        player_condition_response=dict(paired),
        highlighted=dict(Counter(h.type for h in links.values())),
        explicit_previous_value=sum(bool(c.prior) for c in pack.changes.values()),
        linked_changes=dict(Counter(t.relation for t in pack.timeline)),
        opposed_views=len(pack.views),
    )


def tabulate(draw, rows):
    require([key for key, _ in rows] == list(draw), "Incomplete or reordered sample")
    counts = {s: Counter(dict.fromkeys("RAMO", 0)) for s in STRATA}
    for key, label in rows:
        require(label in set("RAMO"), "Unexpected grade")
        counts[draw[key]][label] += 1
    return counts


def read_table(path, header):
    with path.open(encoding="utf-8", newline="") as f:
        cols, *rows = csv.reader(f, delimiter="\t")
    require(cols == header and all(len(row) == len(header) for row in rows), f"Invalid {path.name}")
    return rows


def report(pack):
    groups = strata(pack)
    draw = sample(groups)
    rows = read_table(HERE / "readings.tsv", ["key", "label"])
    return dict(
        census=census(pack),
        population={k: len(groups[k]) for k in STRATA},
        sample=tabulate(draw, rows),
        plan_sha256=sha256((HERE / "plan.md").read_bytes()).hexdigest(),
        readings_sha256=sha256((HERE / "readings.tsv").read_bytes()).hexdigest(),
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--draw", action="store_true")
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    pack = library()
    if args.draw:
        WORK.mkdir(exist_ok=True, parents=True)
        draw = sample(strata(pack))
        text = "".join(f"{i}\t{pack.notes[key].statement}\n" for i, key in enumerate(draw, 1))
        (WORK / "read.txt").write_text(text)
        (WORK / "keys.txt").write_text("\n".join(draw) + "\n")
        print(json.dumps(census(pack), indent=2))
        return
    content = json.dumps(report(pack), indent=2, sort_keys=True) + "\n"
    dest = HERE / "counts.json"
    if args.write:
        dest.write_text(content)
    require(dest.read_text() == content, "Snapshot or audit drift")
    print(content)


if __name__ == "__main__":
    main()
