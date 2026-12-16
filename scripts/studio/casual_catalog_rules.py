"""English, release, product and gameplay eligibility for casual Steam discovery."""

import re
import unicodedata
from datetime import UTC, datetime
from hashlib import sha256

from funatlas.studio.catalog import Listing

from .discover import normalize, text_of

CUTOFF = int(datetime(2026, 12, 15, tzinfo=UTC).timestamp())
CASUAL = {597, 1654, 5350, 97376, 552282}
EXCLUDE = {6650, 9130, 12095, 40500, 16250, 1091588}
ANCHORS = {
    "puzzle": {1664, 1665, 1730, 6129, 24003},
    "management": {12472, 16689, 91114, 3920},
    "idle": {615955, 560542, 379975},
    "arcade": {1773, 5154, 1752, 6621, 8666},
    "tabletop": {1770, 17389, 1666, 7556, 13070, 33572, 4184},
}
ENGLISH = re.compile(
    r"\b(?:the|a|as|an|and|in|with|to|from|your|you|game|of|is|are|for|by|on|will|through|their|can|where|this|that|play|it|into|or)\b",
    re.I,
)
NON_LATIN = re.compile(r"[\u0370-\u052f\u0600-\u06ff\u0900-\u0e7f\u3040-\u9fff\uac00-\ud7ff]")
NON_GAME = re.compile(
    r"\b(?:demo|playtest|prologue|trial version|test server|public test|benchmark|soundtrack|artbook|dedicated server|hentai|adult only|nsfw|uncensored|free sample|beta test|first chapter|chapter 0)\b",
    re.I,
)


def words(s: str) -> re.Pattern:
    return re.compile(r"\b(?:" + s + r")\b", re.I)


# Tag membership and contextual description evidence are both necessary. Ordered rules
# resolve genuine overlaps consistently, favoring narrower loops over generic puzzles.
RULES = {
    "idle": words(
        r"idle(?:r|rs)?|incremental(?:s)?|clicker(?:s)?|passive income|offline (?:income|progress\w*|rewards?)|while (?:you(?:'re| are)? )?(?:away|offline)"
    ),
    "management": words(
        r"time[- ]management|manag\w*|run(?:ning)?|operat\w*|serve|serving|fill orders|sell\w*|payroll|hire|hiring|expand|cook(?:ing)?|build|trade|rent|buy|restock\w*|supervis\w*|deliver\w*|process orders|take orders|schedul\w*|staff\w*|business|tycoon"
    ),
    "tabletop": words(
        r"board[- ]games?|tabletop|chess\w*|gomoku|reversi|mahjong\w*|mah-jongg?|solitaire|card[- ]games?|playing cards|deck of cards|cards? (?:from|in) (?:a|the|your) (?:deck|hand)|dice[- ](?:game|roll\w*|based|placement)|roll(?:ing)? (?:the |your |a )?(?:dice|die)|place(?:ment)? (?:of )?(?:the |your )?tiles|tile[- ](?:laying|placement)|dominoe?s?|checkers|backgammon|turn[- ]based|pass[- ]and[- ]play|trick[- ]taking"
    ),
    "arcade": words(
        r"arcade[- ](?:style|action|games?|fun|classic|experience)|reflex\w*|reaction(?:s| time)?|timing|dodge|dodging|avoid(?:ing)? (?:the |deadly )?(?:enemy|enemies|obstacles?|hazards?|traps?|bullets?)|high[- ]?scores?|score[- ]attack|pinball|endless runner|rhythm(?:ic)?|to the beat|on the beat|fast[- ]paced|one[- ]button|bullet hell|shoot.?em.?up|breakout|bounce|bouncing|precision (?:jump\w*|platform\w*)|jump(?:ing)? over|beat your (?:score|record)|flippers|(?:survive|last) as long as|tap (?:the |to )"
    ),
    "puzzle": words(
        r"puzzl\w*|sokoban|jigsaws?|match[- ]?(?:3|three)|match(?:ing)? (?:the |pairs of )?(?:cards|tiles|colors?|colours?|gems|blocks|shapes|objects)|crosswords?|sudoku|nonograms?|picross|brain[- ]teasers?|word[- ]games?|logic[- ]game|anagrams?|word search|push(?:ing)? (?:the )?(?:boxes|blocks)"
    ),
}
OPERATIONS = words(
    r"time[- ]management|shops?|store(?:s|front|keeper)?|storekeeper|retail|merchant\w*|markets?|business\w*|repair enterprise|restaurant\w*|diner|diners|customers?|clients?|guests?|kitchen\w*|caf[eé]s?|bakery|bakeries|hotel\w*|inn|tavern\w*|factory|factories|company|companies|tycoon|farms?|farming|ranches?|ranch|resort\w*|salon|mall|theme park|amusement park|food truck|barista|pizzeria|supermarket|delivery service|deliveries|staff|employees?|orders?|hospital|airport|traffic|passengers"
)
IDLE_PROGRESS = words(
    r"upgrad\w*|automat\w*|earn\w*|income|generat\w*|prestige|unlocks?|level(?:ing)? up|grow\w*|progress\w*|resources?|production|multipl\w*|research|skills?|reinvest\w*|optimis\w*|optimiz\w*|faster|expand\w*|improve\w*|stronger|gain (?:more |extra )?(?:experience|power|currency|gold|coins|money)|ascend|income"
)
TABLE = {1770, 17389, 13070, 33572, 4184}
STRONG_TABLE = words(
    r"board[- ]games?|tabletop|chess\w*|gomoku|reversi|mahjong\w*|mah-jongg?|solitaire|trick[- ]taking|backgammon|checkers|dominoe?s?"
)


AUXILIARY = words(
    r"(?:a |the |this |free )?(?:demo|prologue)(?: of| version| chapter| for| to| from| contains)"
    r"|(?:is|play|download|try|experience) (?:a |the |our |this )?(?:free )?(?:demo|prologue)"
    r"|(?:official )?companion (?:app|application|program)|requires? the physical (?:card|board) game"
    r"|virtual table ?top|mapmaking software|tabletop simulator|vtt|board game editor"
    r"|playable teaser|standalone prologue|the prologue|demo version|trial edition|prelude to"
    r"|porn\w*|erotic\w*|hentai|nsfw|strip game|sexual\w*|sex|libido|adults only|adult content"
    r"|adult shop|casino|dungeons? editor|first store|first journey|free sample|trial version"
    r"|(?:is a|is the|is an) (?:free )?(?:tool|editor|simulator) for"
    r"|steam (?:inventory|item) drops?"
    r"|steam inventory|drops? every|new drops|trading platform|earn skins"
)
FAST_ARCADE = words(
    r"speed|run(?:ner|ning)?|dodge|dodging|avoid|bounce|tap|beat|timing|aim|score"
    r"|jump(?:ing)?|race|racing|chase|surviv\w*|reflex\w*|precision|flippers|reaction\w*"
    r"|rhythm|puck|volleyball|hockey|obstacles?|control|pinball|endless|fly|flying|paddle"
    r"|platformer|hit|swing|steer|collect|break|destroy|shoot|shooter|bullet hell|press|swipe|reaction|initiate|play|move"
)
SPECIFIC_PUZZLE = words(
    r"puzzle[- ](?:games?|adventure|platform\w*|solving|box|mechanic\w*|experience|challenges?)"
    r"|puzzler\w*|match[- ]?(?:3|three)|sokoban|logic game|nonograms?|jigsaws?"
)
SERVICE = words(
    r"(?:time|restaurant|business|shop|store|hotel|cafe|farm|kitchen)[- ]management"
    r"|shop(?:s|keeping|keep\w*)?|store(?:s|front|keeper)?|retail|restaurant\w*|diner|customer\w*"
    r"|kitchen\w*|caf[eé]s?|bakery|bakeries|hotel\w*|inn|tavern\w*|resort\w*|salon"
    r"|food truck|barista|pizzeria|supermarket|repair (?:shop|enterprise)|orders?|serve|serving|clients?"
    r"|tycoon|business|company|theme park|amusement park|employees?|hospital"
)
INDIRECT_TABLE = words(
    r"ttrpg|tabletop role.?playing|tabletop rpg|game master|dungeon master|character sheets?"
    r"|sandbox virtual|chess.?shaped|chess takes a back|chess pieces? (?:chase|attack)"
    r"|dungeon crawl\w*|tactical rpg|pen and paper|grand strategy|4x (?:game|genre)"
)
WAR_GAME = words(r"world war|WWII|WWI|WW2|war ?games?|tactical combat|warhammer")
HEAVY_TABLE = {4364, 4684, 21725, 17305, 4474, 3978}
NON_TABLE = {32322, 791774, 9271, 1716, 3959}
MATCH = words(r"match[- ]?(?:3|three)|matching (?:tiles|colors?|colours?|gems|blocks)")
GAMEPLAY = words(
    r"rules?|board|turns?|roll|tile\w*|dice|rounds?|cards?|pieces?|tokens?|hand|chess|move|solitaire|mahjong|games? of go|monopoly|spin"
)
# The first discovery pass surfaced several recurring subtitles that are not
# separated by punctuation. These are series checks, never eligibility boosts.
FRANCHISE = re.compile(
    r"^(?:jewel match|pixel puzzles|mystery solitaire|pinball fx|zup|two point|overcooked"
    r"|papa s|sokochess|pretty girls|classic card game|farm frenzy|hexcells|pico park"
    r"|faerie solitaire|the room (?:two|three|four|old sins)|100 [a-z]+ cats)\b"
)
SERIES = re.compile(
    r"(?:\s+(?:ii|iii|iv|v|vi|vii|viii|ix|x|two|three|four|deluxe|classic|edition|remaster(?:ed)?|hd|ultimate|collection|definitive|anniversary)|\s*\d+)+$"
)


def family(title: str) -> str:
    """Conservative exact stems for subtitles, sequels and remaster editions."""
    folded = "".join(
        c
        for c in unicodedata.normalize("NFKD", title.replace("™", "").replace("®", ""))
        if not unicodedata.combining(c)
    ).lower()
    name = re.split(r"\s*(?:[:|]| [–—-] )\s*", folded, maxsplit=1)[0]
    name = re.sub(r"\b(?:part|episode|chapter|season|vol(?:ume)?)\s*\d+.*$", "", name)
    root = re.sub(r"[^a-z0-9]+", " ", name).strip()
    if matched := FRANCHISE.match(root):
        key = matched.group()
        if key.startswith("100 "):
            return "100cats"
        if key.startswith("the room "):
            return "theroom"
        return key.replace(" ", "")
    stem = SERIES.sub("", root).replace(" ", "")
    return stem if len(stem) >= 3 else root.replace(" ", "") or folded


def valid(item: dict, excluded: set[int]) -> str | None:
    if item["id"] in excluded:
        return "previous_catalog"
    if (
        item.get("success") != 1
        or not item.get("visible")
        or item.get("type") != 0
        or item.get("item_type") != 0
        or item.get("appid") != item["id"]
    ):
        return "product"
    date = item.get("release", {})
    if date.get("is_coming_soon") or not 0 < (date.get("steam_release_date") or 0) <= CUTOFF:
        return "release"
    title = item.get("name", "").strip()
    if not title or NON_LATIN.search(title) or NON_GAME.search(title):
        return "title"
    if EXCLUDE.intersection(item.get("tagids", [])):
        return "excluded_tag"
    count = item.get("reviews", {}).get("summary_filtered", {}).get("review_count")
    if not isinstance(count, int) or count < 1:
        return "no_reviews"
    return None


def safe_title(title: str) -> bool:
    """Only publish display titles safe for plain-text and spreadsheet readers."""
    name = " ".join(title.split())
    return (
        1 <= len(name) <= 100
        and title.isprintable()
        and unicodedata.normalize("NFKC", name)[0] not in "=+-@"
    )


def management(tags: set[int], rank: int, text: str) -> bool:
    if not (tags & CASUAL or tags & {91114, 16689, 3920}):
        return False
    if not OPERATIONS.search(text):
        return False
    if tags & {4364, 4684} or (tags & {1770, 17389} and rank > 4):
        return False
    if not SERVICE.search(text[:1000]) and not (tags & {91114, 16689, 3920} and rank < 7):
        return False
    if rank > 7 and not SERVICE.search(text[:370]):
        return False
    return any(
        OPERATIONS.search(text[max(0, h.start() - 160) : h.end() + 160])
        for h in RULES["management"].finditer(text)
    )


def tabletop(tags: set[int], leading: set[int], rank: int, text: str) -> bool:
    if INDIRECT_TABLE.search(text) or (not tags & CASUAL and WAR_GAME.search(text)):
        return False
    if tags & NON_TABLE or leading & HEAVY_TABLE or rank >= 10:
        return False
    if not (tags & CASUAL or (tags & TABLE and STRONG_TABLE.search(text[:850]))):
        return False
    if not (tags & CASUAL) and (rank > 4 or not tags & {1770, 4184, 33572, 13070}):
        return False
    if not GAMEPLAY.search(text):
        return False
    if not (STRONG_TABLE.search(text) or tags & {1666, 7556, 1770}):
        return False
    if not tags & {1770, 17389} and not RULES["tabletop"].search(text[:900]):
        return False
    if {1664, 1665} & tags and MATCH.search(text) and not STRONG_TABLE.search(text):
        return False
    return not re.search(r"\bturn[- ]based\b", text, re.I) or bool(
        STRONG_TABLE.search(text) or tags & {1770, 17389} == {1770, 17389} or tags & {1666, 7556}
    )


def match_genre(item: dict, text: str) -> str | None:
    """Require independently verified tag order and English gameplay language."""
    ordered = item["tagids"]
    tags = set(ordered)
    light = bool(CASUAL & tags)
    # The digest still covers only text_of(item). Keep short cues and full text
    # from the same verified API response, never from a different query page.
    short = normalize(item.get("basic_info", {}).get("short_description", ""))
    if AUXILIARY.search(item["name"]) or AUXILIARY.search(short) or AUXILIARY.search(text[:1100]):
        return None
    context = (short + "\n" + text[:2200]) if short and short != text else text[:2200]
    for genre, pattern in RULES.items():
        anchors = ANCHORS[genre] & tags
        if not anchors or not pattern.search(context):
            continue
        rank = min(ordered.index(tag) for tag in anchors)
        if genre == "idle":
            if not (tags & {615955, 560542}) or not IDLE_PROGRESS.search(context):
                continue
            if re.search(r"\bsteam (?:community )?market(?:place)?\b", context, re.I):
                continue
            if rank > 6 and not pattern.search(context[:420]):
                continue
        elif genre == "management":
            if not management(tags, rank, context):
                continue
        elif genre == "tabletop":
            if not tabletop(tags, set(ordered[:5]), rank, context):
                continue
        elif genre == "arcade":
            if not (light or 6621 in tags) or 1738 in tags or not FAST_ARCADE.search(context):
                continue
            if rank > 7 and not (pattern.search(context[:580]) or len(anchors) >= 2):
                continue
            if tags & {1665, 1730} and MATCH.search(context):
                continue
            if (
                1664 in tags
                and ordered.index(1664) < rank
                and SPECIFIC_PUZZLE.search(context[:500])
            ):
                continue
        else:
            if not (light or tags & {1665, 1730, 24003}):
                continue
            if rank >= 7 and not SPECIFIC_PUZZLE.search(context):
                continue
            if not pattern.search(context[:850]) and not SPECIFIC_PUZZLE.search(context):
                continue
        return genre
    return None


def english(text: str) -> bool:
    return (
        len(text) >= 45
        and not any(c.isalpha() for c in NON_LATIN.findall(text[:100]))
        and len({s.lower() for s in ENGLISH.findall(text[:1200])}) >= 3
    )


def listing(item: dict) -> Listing:
    raw = text_of(item).encode()
    return Listing(
        app=item["id"],
        status="released",
        title=" ".join(item["name"].split()),
        release=item["release"]["steam_release_date"],
        early=bool(item["release"].get("is_early_access")),
        tags=item["tagids"],
        reviews=item["reviews"]["summary_filtered"]["review_count"],
        nbytes=len(raw),
        sha256=sha256(raw).hexdigest(),
        cues={},
    )
