"""A final attachment check, independent of the frozen span extraction experiments."""

import re
from collections.abc import Iterable

from funatlas.studio.records import Note

# Test boundaries inside a numeric expression. A period after a number is
# punctuation unless another digit follows. Keep the adjacent percent sign.
NUMBER = re.compile(r"[+±−$€¥£#×≤≥<>-]?\d+(?:[.,/:–-]\d+)*(?:[%‰％]|°[CF]?)?")


def intact(statement: str, cue: str) -> bool:
    """Match an exact excerpt with neither edge inside a numeric expression."""
    if not cue or cue not in statement:
        return False
    if not any(c.isdigit() for c in cue):
        return True
    cuts = {i for m in NUMBER.finditer(statement) for i in range(m.start() + 1, m.end())}
    start = statement.find(cue)
    while start >= 0:
        if start in cuts or start + len(cue) in cuts:
            return False
        start = statement.find(cue, start + 1)
    return True


def check(notes: Iterable[Note]) -> dict[str, int]:
    counts = {"fields": 0, "with_digits": 0}
    for note in notes:
        if x := note.experience:
            for cue in (x.condition, x.response):
                if cue:
                    if not intact(note.statement, cue):
                        raise ValueError(f"Unaligned phrase or truncated quantity in {note.key}")
                    counts["fields"] += 1
                    counts["with_digits"] += int(any(c.isdigit() for c in cue))
    return counts
