"""Bind a blind compilation to the original player records. Structural checks precede reading."""

import argparse
import re
from collections import Counter

from .common import HERE, INDEX, REVISION, check, digest, fingerprint, read, save, save_bytes, table
from .compile import BRIEF, EDIT, HOME


def edition():
    info = read(HOME / "clusters.json")
    check(
        info["edition"] == REVISION
        and info["source"] == fingerprint(HERE / "compile.py")
        and info["index"] == fingerprint(INDEX)
        and info["brief"] == digest(BRIEF)
        and info["statements"] == digest(read(HOME / "public.json")),
        "Changed collection",
    )
    return info


def inspect(info, name):
    folder = EDIT / name
    assignment = info["packets"][name]
    check(
        fingerprint(folder / "notes.json") == assignment["sha"]
        and (folder / "brief.txt").read_text() == BRIEF,
        name + " changed assignment",
    )
    expected = {
        (g, i) for g in assignment["groups"] for i, _ in enumerate(info["blocks"][g]["keys"], 1)
    }
    rows = table(
        folder / "pages.psv", "group title members anchor observation other comparison", sep="|"
    )
    seen = set()
    titles = set()
    result = []
    for rownum, r in enumerate(rows, 2):
        g = r["group"]
        prefix = f"{name} line {rownum} "
        check(g in assignment["groups"], prefix + "group")
        block = info["blocks"][g]
        title = r["title"]
        check(
            3 <= len(title.split()) <= 10 and (g, title.casefold()) not in titles, prefix + "title"
        )
        titles.add((g, title.casefold()))
        ids = {}
        for token in r["members"].split():
            check(re.fullmatch(r"[1-9]\d?[+?=~-]", token), prefix + "stance")
            i = int(token[:-1])
            check((g, i) in expected and (g, i) not in seen, prefix + "membership " + token)
            seen.add((g, i))
            ids[i] = token[-1]
        check(1 <= len(ids) <= 20, prefix + "size")
        keys = block["keys"]
        page = dict(
            title=title,
            genre=block["genre"],
            entries=[dict(key=keys[i - 1], attitude=code) for i, code in sorted(ids.items())],
            headings=[],
        )
        for index, obs in (("anchor", "observation"), ("other", "comparison")):
            if len(ids) == 1 and index == "other":
                check(r[index] == r[obs] == "-", prefix + "single")
                continue
            check(
                r[index].isdigit()
                and int(r[index]) in ids
                and (index == "anchor" or r[index] != r["anchor"]),
                prefix + "unbound heading",
            )
            check(
                6 <= len(r[obs].split()) <= 22 and len(r[obs]) <= 260, prefix + "text length " + obs
            )
            page["headings"].append(dict(key=keys[int(r[index]) - 1], summary=r[obs]))
        result.append(page)
    check(seen == expected, name + " coverage " + str(sorted(expected - seen)[:4]))
    return sorted(result, key=lambda x: x["entries"][0]["key"])


def collect(info, names):
    pages = []
    for name in names:
        pages += inspect(info, name)
    signs = Counter(e["attitude"] for p in pages for e in p["entries"])
    print(
        "Bound",
        len(names),
        "packets",
        len(pages),
        "pages",
        sum(len(p["headings"]) for p in pages),
        "headings",
        sum(signs.values()),
        "members",
        dict(signs),
        flush=True,
    )
    return dict(format="FunAtlasHandbook/1", dataset=REVISION, pages=pages)


def mount(bundle, home, *, exhaustive=True):
    from funatlas.config import Settings
    from funatlas.embedding import Encoder
    from funatlas.studio import handbook, snapshot

    book = handbook.Book.model_validate(bundle)
    book.validate_pack(snapshot.load().pack, exhaustive=exhaustive)
    save(home / "book.json", bundle)
    print("Book revision", book.revision, flush=True)
    matrix = home / "book.f32"
    if not matrix.exists():
        save_bytes(matrix, handbook.vectors(book, Encoder(Settings().cache)))
    handbook.load_vectors(book, matrix)
    save(home / "index.json", dict(revision=book.revision, index=fingerprint(matrix)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["inspect", "dev", "mount"])
    ap.add_argument("packets", nargs="*")
    cfg = ap.parse_args()
    info = edition()
    if cfg.action == "inspect":
        for name in cfg.packets or info["packets"]:
            try:
                inspect(info, name)
            except ValueError as e:
                if (EDIT / name / "pages.psv").exists() or cfg.packets:
                    print(name, str(e))
        return
    if cfg.action == "dev":
        check(cfg.packets, "Specify packet numbers for a partial development book")
        target = HOME / ("dev-" + digest(cfg.packets)[:10])
        print("Partial development only", target)
        mount(collect(info, cfg.packets), target, exhaustive=False)
        return
    check(not cfg.packets, "Release must use the entire frozen population")

    def inputs():
        return {name: fingerprint(EDIT / name / "pages.psv") for name in info["packets"]}

    sealed = inputs()
    save(HOME / "bindings.json", sealed)
    bundle = collect(info, info["packets"])
    check(sealed == inputs(), "An editor changed the input during compilation")
    mount(bundle, HOME)
    check(sealed == inputs(), "An editor changed the input during indexing")
    check(read(HOME / "book.json") == bundle, "Book changed during indexing")


if __name__ == "__main__":
    main()
