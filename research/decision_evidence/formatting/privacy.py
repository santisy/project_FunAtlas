"""Extra checks for author credits around private, locally inspected source passages."""

from __future__ import annotations

import re
import unicodedata

SIGNATURE = re.compile(
    r"~\s*[A-Za-z]|\b[A-Z][a-z]+\s+&\s+[A-Z][a-z]+\b|[-–—]\s?[A-Z][a-z]{1,18}[.!]?$"
    r"|(?i:\b(?:cheers|yours|kind regards|sincerely|dev team|with love)\b|"
    r"\b(?:supplied|helped|posted|written|translated|found|suggested|coded|tested|created|sent|made|fixed|reported|developed|requested) by\b)"
)


def hold(text):
    return bool(SIGNATURE.search(unicodedata.normalize("NFKC", text)))


def preview():
    from ..common import check, fingerprint, read, save
    from .audit import SLOTS, SRC, TEMP, allowed

    check(fingerprint(SLOTS) == read(SRC / "lock.json")["sheet"], "Changed selection")
    blocked = []
    lines = []
    for i, row in enumerate(read(SLOTS), 1):
        texts = [row["note"], *row["visible"]]
        if any(hold(t) or not allowed(t) for t in texts):
            blocked.append(i)
            lines.extend([f"{i} WITHHOLD", "", "", ""])
        else:
            lines.extend([f"{i} {texts[0]}", " < " + texts[1], " = " + texts[2], " > " + texts[3]])
    save(
        SRC / "privacy.json",
        dict(
            plan=fingerprint(SRC / "privacy.md"),
            method=fingerprint(SRC / "privacy.py"),
            initial=fingerprint(SRC / "lock.json"),
            blocked=blocked,
        ),
    )
    print("Held locally", blocked)
    path = TEMP / "filtered.txt"
    check(not path.is_symlink(), "Invalid local destination")
    path.write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    preview()
