"""Keep archived prompt bytes stable. The new cohorts share an extended vocabulary."""

import re

from funatlas.studio.cohorts import EXTENDED
from funatlas.studio.genres import LABELS

CORE = (
    "draft",
    "draw",
    "synergy",
    "economy",
    "agency",
    "scaling",
    "clarity",
    "loss",
    "variety",
    "position",
)
ADDITIONAL = re.compile(
    r"\b(?:puzzl\w*|hint\w*|clues?|grids?|block\w*|tiles?|match\w*|pattern\w*|logic|"
    r"deduc\w*|solv\w*|solutions?|constraint\w*|undo|rewind|checkpoints?|retries|retry|"
    r"restart\w*|respawn\w*|reset\w*|wait\w*|patience|paus\w*|deadline\w*|timer\w*|"
    r"countdown|precision|hitboxes?|collision\w*|accuracy|beats?|rhythm|miss\w*|tap\w*|"
    r"jump\w*|drag\w*|dodge\w*|steer\w*|click\w*|speed\w*|controls?|input\w*|"
    r"objectives?|goals?|queue\w*|serv\w*|staff\w*|employees?|bottleneck\w*|"
    r"produc\w*|custom\w*|supply|idle|prestige|offline|income|automation|automated|"
    r"passive|multiplier\w*|dice|pawn\w*|roll\w*|pieces?|moves?|suits?|discard\w*)\b|"
    r"\u89e3\u8c1c|\u63d0\u793a|\u64a4\u9500|\u6d88\u9664|\u89c4\u5219|\u5224\u5b9a|"
    r"\u8282\u594f|\u97f3\u7b26|\u53cd\u5e94|\u8ba1\u65f6|\u6392\u961f|\u987e\u5ba2|"
    r"\u7b49\u5f85|\u653e\u7f6e|\u6536\u76ca|\u81ea\u52a8|\u79bb\u7ebf|\u6302\u673a|"
    r"\u4ea7\u51fa|\u56de\u6eaf|\u8d85\u65f6|\u8df3\u8dc3|\u64cd\u63a7|\u9ab0\u5b50|"
    r"\u68cb\u5b50|\u62fc\u56fe|\u91cd\u6765|\u91cd\u7f6e|\u5931\u8bef|\u8ba2\u5355",
    re.I,
)


def choices_for(genre: str) -> tuple[str, ...]:
    if genre not in LABELS:
        raise ValueError("Unknown primary genre")
    return CORE if genre == "deckbuilder" else (*CORE, *EXTENDED)


def extend(system: str, genre: str) -> str:
    if genre == "deckbuilder":
        return system
    labels = ", ".join(choices_for(genre))
    meanings = ". ".join(f"{key}={name.lower()}" for key, (name, _) in EXTENDED.items())
    base = system.replace(", ".join(CORE), labels)
    base = base.replace("Use none when no topic", meanings + ". Use none when no topic")
    if meanings not in base:
        base += "\nAdditional valid topics. " + meanings + "."
    return base
