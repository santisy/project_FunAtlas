"""Same eight source identities. Each retained review can include one verified neighbouring window per side."""

from random import Random

from .archive import PRIVATE
from .cohort import fingerprint, immutable, read
from .raw_compare import prior
from .raw_panel import grades, summarize


def issue(folder, tasks, arm, context):
    from .archive_context import show

    immutable(
        folder / "arms.json",
        {"expanded_context": {q: [h.key for h in hits] for q, hits in arm.items()}},
    )
    for reader in ("one", "two"):
        rng = Random(fingerprint([reader, "expand"]))
        order = list(arm)
        rng.shuffle(order)
        panel = []
        ids = {}
        for i, q in enumerate(order, 1):
            rows = arm[q][:]
            rng.shuffle(rows)
            code = f"m{i:02}"
            mapping = {chr(65 + j): h.key for j, h in enumerate(rows)}
            ids[code] = dict(q=q, codes=mapping)
            panel.append(
                dict(
                    id=code,
                    question=tasks[q]["question"],
                    passages={label: show(context[k]) for label, k in mapping.items()},
                )
            )
        immutable(folder / f"{reader}-ids.json", ids)
        immutable(folder / reader / "panel.json", panel)
        print(reader, len(panel), fingerprint(panel))


def score():
    before, arms = prior(["initial", "alternative"])
    after = grades("context")
    folder = PRIVATE / "context"
    ctx = read(folder / "sources.json")
    window = read(folder / "arms.json")
    assert window["expanded_context"] == arms["varied"]
    summary = summarize(after, window)
    immutable(folder / "report.json", summary)
    for status in ("useful", "direct"):

        def supported(pair, status=status):
            return "none" not in pair if status == "useful" else pair == ["direct", "direct"]

        for changed in (False, True):
            pairs = [
                (supported(before[q][k]), supported(v))
                for q, values in after.items()
                for k, v in values.items()
                if (len(ctx[k]) > 1) == changed
            ]
            print(
                status,
                changed,
                len(pairs),
                "new",
                pairs.count((False, True)),
                "lost",
                pairs.count((True, False)),
            )


if __name__ == "__main__":
    score()
