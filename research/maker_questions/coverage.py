"""Join original acquisition counts to per-title coverage in both evaluation editions."""

import argparse
import csv
import io
from collections import Counter
from pathlib import Path

from scripts.studio.field.audit import PUBLIC, document_counts, require, tsv
from scripts.studio.field.depth_search import editions


def detailed(experience):
    return bool(experience and experience.condition and experience.response)


def rows(base, combined):
    seen = set()
    for old in tsv(PUBLIC / "by-game.tsv"):
        app = int(old["app"])
        require(
            app not in seen
            and combined.catalog[app].title == old["title"]
            and not old["title"].lstrip().startswith(("=", "+", "-", "@"))
            and combined.genres[app] == old["genre"],
            "Unexpected title",
        )
        seen.add(app)
        before, after = (document_counts(p, app) for p in (base, combined))
        require(all(v == int(old[k]) for k, v in before.items()), "Base counts changed")
        notes = [combined.notes[k] for k in combined.anchors.get(app, ())]
        channels = Counter(combined.sources[n.source].channel for n in notes)
        require(
            all(
                channels[k] == int(old[c])
                for k, c in (
                    ("wiki", "wiki_rules"),
                    ("discussion", "discussions"),
                    ("announcement", "dated_changes"),
                )
            ),
            "Unexpected non-review change",
        )
        players = channels["review"] + channels["discussion"]
        yield dict(
            app=app,
            title=old["title"],
            genre=old["genre"],
            sample=old["design_sample"],
            listing_loop=old["listing_loop"],
            review_inputs=int(old["review_inputs"]),
            news_inputs=int(old["news_inputs"]),
            discussion_inputs=int(old["forum_inputs"]),
            base_player_notes=int(old["player_notes"]),
            added_reviews=players - int(old["player_notes"]),
            player_notes=players,
            steam_notes=channels["review"],
            discussion_notes=channels["discussion"],
            **after,
            base_at_target=int(before["review_documents"] >= 10 and before["review_topics"] >= 3),
            at_target=int(after["review_documents"] >= 10 and after["review_topics"] >= 3),
            condition_and_response=sum(detailed(n.experience) for n in notes),
            developer_changes=channels["announcement"],
            wiki_rules=channels["wiki"],
            store_leads=int(old["store_leads"]),
        )
    require(seen == set(combined.catalog), "Missing games")


def summarize(items):
    return dict(
        games=len(items),
        with_players=sum(r["player_notes"] > 0 for r in items),
        with_one=sum(r["player_notes"] == 1 for r in items),
        with_added_reviews=sum(r["added_reviews"] > 0 for r in items),
        with_condition_and_response=sum(r["condition_and_response"] > 0 for r in items),
        **{
            k: sum(r[k] for r in items)
            for k in (
                "review_inputs",
                "news_inputs",
                "discussion_inputs",
                "base_player_notes",
                "added_reviews",
                "player_notes",
                "steam_notes",
                "discussion_notes",
                "base_at_target",
                "at_target",
                "condition_and_response",
                "developer_changes",
                "wiki_rules",
                "store_leads",
            )
        },
    )


def encode_csv(items):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(items[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(items)
    return out.getvalue().encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    items = list(rows(*editions()))
    for genre in sorted({r["genre"] for r in items}):
        print(genre, summarize([r for r in items if r["genre"] == genre]))
    print("all", summarize(items))
    with args.output.open("xb") as out:
        out.write(encode_csv(items))


if __name__ == "__main__":
    main()
