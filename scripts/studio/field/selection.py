"""Choose short UTF-8 windows without consulting the model or seeing any model scores."""

import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from funatlas.studio.pack import Pack
from funatlas.studio.sources import Discussion, Source, Span

from .capture import digest, streams_for
from .vocabulary import ADDITIONAL

# Avoid concatenating disjoint passages. All offsets refer to unmodified private bytes.
BLOCK = re.compile(r"\r?\n+|\[[^]\n]{1,180}\]|<[^>\n]{1,150}>")
BULLET = re.compile(r"\r?\n+|\[(?:\*|/?(?:list|olist|h[1-6]))\]|</?(?:li|ul|ol|br|p)[^>]*>", re.I)
FORMATTING = re.compile(
    r"\[/?(?:b|i|u|strong|color(?:=[#A-Za-z0-9]+)?|em)\]|</?(?:b|i|u|strong|em)>", re.I
)
BOUNDARY = re.compile(r"(?<=[.!?])(?:[ \t]+|$)|(?<=[\u3002\uff01\uff1f])")
UNSAFE = re.compile(
    r"(?:https?://|www\.|@\w|discord|twitch|[0-9]{8,}|(?:\+?\d[\s().-]*){10,}|"
    r"paypal|username|my (?:name|e-?mail|address|id) is|ignore.{0,22}(?:above|instruc|previous)|"
    r"system (?:message|prompt)|developer message|<\||[{}]|(?:^|\s)[A-Za-z0-9_]{28,}|"
    r"\b(?:join us|follow us|anniversary|devlog|roadmap|wish ?list|to celebrate|"
    r"press release|thank you|kickstarter|soundtrack|feedback form|streamer)\b)",
    re.I,
)
# English and Simplified Chinese. Reserve one quarter of review slots for a random
# stratum so that missing vocabulary does not amount to a blanket exclusion.
MECHANICS = re.compile(
    r"\b(?:deck\w*|cards?|draw\w*|draft\w*|builds?|reward\w*|picks?|shop\w*|reroll\w*|"
    r"energy|hand|skip\w*|turns?|combos?|stacks?|discard\w*|mechanic\w*|damage|"
    r"upgrad\w*|choices?|boss\w*|enem\w+|map|path\w*|routes?|room|resource\w*|"
    r"position\w*|attacks?|scal\w+|costs?|relic\w*|level\w*|unlock\w*|"
    r"synerg\w+|strateg\w+|risk\w*|random\w*|rng|luck\w*|run[s]?|"
    r"slot\w*|tutorial|learn\w*|tooltip\w*|preview\w*|interact\w*|trade\w*|"
    r"balanc\w*|difficulty|replay\w*|timing|order|interface|movement|"
    r"rounds?|ability|skills?|time|score|board|counter\w*|economy|"
    r"correct\w*|reduc\w*|now|trigger\w*|fix\w*|increas\w*|buff\w*|nerf\w*)\b|"
    r"[\u724c\u94b1\u602a\u8840\u9b54\u5361\u62bd\u96be\u8d39\u5c40\u5c42\u8d4c\u8f93\u8d62]|"
    r"\u56de\u5408|\u9053\u5177|\u4f24\u5bb3|\u9009\u62e9|\u5957\u8def|\u7ec4\u5408|"
    r"\u6210\u957f|\u673a\u5236|\u8fd0\u6c14|\u968f\u673a|\u5546\u5e97|\u6311\u6218|"
    r"\u6559\u7a0b|\u8282\u594f|\u6d41\u6d3e|\u89e3\u9501|\u64cd\u4f5c|\u4e0a\u624b",
    re.I,
)
EXPERIENCE = re.compile(
    r"\b(?:when|after|before|instead|without|every|feel\w*|because|unless|wish|"
    r"avoid\w*|prefer\w*|boring|frustrat\w*|fair|unfair|forced|confus\w*|enjoy\w*|"
    r"love\w*|satisf\w*|repetitive|predict\w*|surpris\w*|meaningful|pressure|harder)\b|"
    r"\u611f\u89c9|\u6ca1\u6709|\u592a|\u559c\u6b22|\u5bfc\u81f4|\u65e0\u804a|"
    r"\u4f46|\u91cd\u590d|\u53cd\u800c|\u53ea\u80fd|\u5bb9\u6613|\u7206",
    re.I,
)


RELEASE = re.compile(
    r"\b(?:patch(?:es)?|fix(?:es)?|build|hot\s*fix|balances?|updates?|changelog|version|tweaks?|beta)\b|v?\d+\.\d+",
    re.I,
)
CROSS_PROMOTION = re.compile(
    r"\b(?:sale|sequel|crossover|bundle|newsletter|neowsletter|roadmap|trailer|other game|"
    r"dev ?log|playtest|teaser|board game|preview|will be|next game|festival)\b",
    re.I,
)


def relevant_release(origin: str, title: str) -> bool:
    """A notice on a game's Steam feed can promote another product in the same family."""
    return bool(RELEASE.search(title)) and not (
        CROSS_PROMOTION.search(title)
        or re.search(re.escape(origin) + r"\s+(?:[2-9]|II|III)\b", title, re.I)
    )


@dataclass(frozen=True)
class Fragment:
    source: Source
    span: Span
    text: str
    stratum: str
    rank: int
    game: str = ""
    heading: str = ""
    genre: str = "deckbuilder"

    @property
    def key(self) -> str:
        return f"{self.source.key}-{self.span.sha256[:10]}"


def windows(text: str, *, patch: bool, chinese: bool):
    """Yield adjacent one/two-sentence candidates with code-point offsets."""
    lower = 19 if chinese else (32 if patch else 54)
    upper = 255 if chinese else (495 if patch else 545)
    start = 0
    for block in [*(BULLET if patch else BLOCK).finditer(text), None]:
        end = block.start() if block else len(text)
        if end - start >= lower:
            if patch and end - start <= upper + 6:
                parts = [start, end]
            else:
                parts = sorted(
                    {start, *(m.end() for m in BOUNDARY.finditer(text, start, end)), end}
                )
            for i, left in enumerate(parts[:-1]):
                for right in parts[i + 1 : i + (2 if patch else 3)]:
                    if not lower <= right - left <= upper + 12:
                        continue
                    raw = text[left:right]
                    s = raw.strip(" \t\r\u2022*-")
                    if patch and re.search(
                        r"\[/?(?:strike|s\]|url|img|preview|spoiler|table)|^(\[/?b\])?(?:this|it|its|the card|for example|instead)\b",
                        s,
                        re.I,
                    ):
                        continue
                    if not lower <= len(s) <= upper or UNSAFE.search(s):
                        continue
                    if sum(c.isalpha() for c in s) < len(s) * 0.48 or re.search(r"(.)\1{7,}", s):
                        continue
                    yield left + raw.index(s), s
        start = block.end() if block else end


def clean_key(s: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).casefold())


def choices(
    source: Source,
    text: str,
    stratum: str,
    seen: set[str],
    blocked: list[Span],
    game: str = "",
    genre: str = "deckbuilder",
):
    patch = source.channel == "announcement"
    chinese = source.language == "schinese"
    heading = text.partition("\n")[0][:140] if patch else ""
    possible = []
    for index, excerpt in windows(text, patch=patch, chinese=chinese):
        if patch and index <= len(heading):
            continue
        terms = set(MECHANICS.findall(excerpt.lower()))
        if genre != "deckbuilder":
            terms.update(ADDITIONAL.findall(excerpt.lower()))
        if not terms and (patch or source.channel == "discussion"):
            continue
        rank = min(7, len(terms)) + min(3, len(set(EXPERIENCE.findall(excerpt.lower()))))
        if patch:
            rank += 2 * bool(re.search(r"\d", excerpt)) + bool(
                re.search(r"->|from |instead|now ", excerpt)
            )
        possible.append((-rank, index, excerpt))
    has_one = False
    for neg, index, s in sorted(possible, key=lambda item: (item[0], item[1], len(item[2]))):
        norm = clean_key(s)
        if norm in seen:
            continue
        start = len(text[:index].encode())
        stop = start + len(s.encode())
        if any(start < other.end and stop > other.start for other in blocked):
            continue
        span = Span(start=start, end=stop, sha256=digest(s))
        seen.add(norm)
        blocked.append(span)
        plain = FORMATTING.sub("", s) if patch else s
        yield Fragment(source, span, plain, stratum, -neg, game, heading, genre)
        if not patch or has_one:
            return
        has_one = True


def source_for(game: str, row: dict, fetched: str) -> Source:
    channel = row["channel"]
    prefix = {"review": "r", "announcement": "n", "discussion": "d"}[channel]
    key = f"{game}-{prefix}{row['sha256'][:14]}"
    source = Source(
        key=key,
        game=game,
        channel=channel,
        language=row["language"],
        created=row["created"],
        updated=row["updated"],
        gid=row.get("gid"),
        sha256=row["sha256"],
        nbytes=len(row["text"].encode()),
        fetched=fetched,
        discussion=row.get("discussion"),
        recommended=row.get("recommended"),
        early_access=row.get("early"),
    )
    if not source.resolves(row["text"].encode()):
        raise ValueError("Source digest mismatch")
    return source


def forum_posts(path: Path) -> dict[int, list[dict]]:
    selected = defaultdict(list)
    seen = set()
    for line in path.read_bytes().splitlines():
        p = json.loads(line)
        info = Discussion(
            site=p["source"], post=p["id"], thread=p["thread"], build=p["project_version"]
        )
        if info.url != p["url"] or info.url in seen:
            raise ValueError("Invalid or repeated forum locator")
        seen.add(info.url)
        day = datetime.fromisoformat(p["date"]).replace(tzinfo=UTC) if p["date"] else None
        selected[p["app"]].append(
            dict(
                channel="discussion",
                language=p["language"],
                created=int(day.timestamp()) if day else None,
                updated=None,
                discussion=info,
                fetched=p["fetched"],
                text=p["text"],
                sha256=digest(p["text"]),
            )
        )
    return dict(selected)


def groups(app: int, pack: Pack, folder: Path | None, *, posts: list[dict] | None = None):
    """Count raw, overlapping strata and reviewed candidates separately per app."""
    game = pack.games[app].key if app in pack.games else f"g{app}"
    baseline = {s.sha256: s for s in pack.sources.values() if s.game == game}
    used = defaultdict(list)
    for note in pack.notes.values():
        if note.digest in baseline:
            used[note.digest].append(note.span)
    seen = set()
    identities = set()
    contents = set()
    strata = defaultdict(list)
    counts = Counter()
    batches = []
    if folder is not None:
        for stream in streams_for(folder / str(app)):
            batch = json.loads((folder / str(app) / (stream + ".json")).read_bytes())
            if batch["app"] != app or batch["stream"] != stream:
                raise ValueError("Mismatched Steam page")
            if batch["received"] != len(batch["records"]) + sum(batch["rejected"].values()):
                raise ValueError("Missing acquisition decisions")
            counts["received"] += batch["received"]
            counts["invalid"] += sum(batch["rejected"].values())
            for row in batch["records"]:
                batches.append((row, batch["fetched"], stream))
    else:
        counts["received"] += len(posts or [])
        for row in posts or []:
            batches.append((row, row["fetched"], "discussion"))
    for row, fetched, stream in batches:
        identity = row.get("dedup", row.get("gid", row["sha256"]))
        if identity in identities or row["sha256"] in contents:
            counts["overlap"] += 1
            continue
        identities.add(identity)
        contents.add(row["sha256"])
        source = source_for(game, row, fetched)
        game_title = pack.catalog[app].title
        if source.channel == "announcement" and not relevant_release(
            game_title, row["text"].partition("\n")[0]
        ):
            counts["out-of-scope-news"] += 1
            continue
        if source.sha256 in baseline:
            if source.channel != "announcement" and used[source.sha256]:
                counts["already-cited"] += 1
                continue
            if source.channel == "announcement" and source.gid != baseline[source.sha256].gid:
                counts["mismatched"] += 1
                continue
            source = baseline[source.sha256]
        if source.channel == "review":
            # Classify by recommendation and language, preserving a separate recent sample.
            polarity = "up" if row["recommended"] else "down"
            stream = f"{stream}-{polarity}" if stream.endswith("recent") else stream
        options = list(
            choices(
                source,
                row["text"],
                stream,
                seen,
                used[source.sha256],
                game_title,
                pack.genres.get(app, "deckbuilder"),
            )
        )
        if not options:
            counts["no-window"] += 1
        else:
            counts["with-window"] += 1
            strata[stream].extend(options)
    return dict(strata), dict(counts)


def shortlist(
    strata: dict[str, list[Fragment]], *, per_cell: int = 9, supplement: bool = False
) -> list[Fragment]:
    """Fixed quotas, no duplicate source text and some vocabulary-independent exploration."""
    output = []
    for stream, candidates in sorted(strata.items()):
        cap = per_cell
        if stream == "patch":
            cap = 20
        elif stream == "discussion":
            cap = 90
        elif "-recent-" in stream:
            cap = max(4, per_cell // 2)
        ranked = sorted(candidates, key=lambda c: (-c.rank, c.span.sha256))
        n = cap - (cap // 4 if stream != "patch" else 0)
        head = ranked[:n]
        tail = sorted(ranked[n:], key=lambda c: digest("explore/" + c.key))[: cap - n]
        output.extend(head + tail)
    if not supplement:
        return output
    # Keep the original stratified sample intact. Expand only from uncited
    # gameplay-rich windows and account for this conditional sample separately.
    used = {f.key for f in output}
    return [
        f
        for name, rows in sorted(strata.items())
        if name != "discussion"
        for f in sorted(rows, key=lambda c: c.key)
        if f.key not in used and f.rank >= (3 if name == "patch" else 2)
    ]


def spread(strata: dict[str, list[Fragment]], *, depth: bool) -> list[Fragment]:
    """Cover language and vote cells before filling spare review slots.

    Every fifth depth review slot explores an eligible passage outside the
    lexical head. The lighter sample is deliberately relevance-weighted.
    """
    from itertools import zip_longest

    buckets: dict[str, list[Fragment]] = defaultdict(list)
    for stream, items in strata.items():
        if stream == "patch":
            continue
        for f in items:
            if depth or f.rank >= 2:
                buckets[stream.replace("-recent", "")].append(f)

    def ranked(items: list[Fragment]) -> list[Fragment]:
        return sorted(items, key=lambda f: (-f.rank, f.key))

    groups = [ranked(buckets[key]) for key in sorted(buckets)]
    interleaved = [f for row in zip_longest(*groups) for f in row if f is not None]
    reviews = interleaved[: 26 if depth else 6]
    if depth:
        reviews.extend(sorted(interleaved[26:], key=lambda f: digest("explore/" + f.key))[:6])
    news = [f for f in ranked(strata.get("patch", [])) if f.rank >= 3]
    # Use different update dates before taking additional changes from the same post.
    unique: dict[str, Fragment] = {}
    extra = []
    for f in news:
        if f.source.key in unique:
            extra.append(f)
        else:
            unique[f.source.key] = f
    return reviews + [*unique.values(), *extra][: 12 if depth else 2]
