"""Rank one public player statement at a time. Matches are clues, never evidence grades."""

import math
import re
import sqlite3
from collections import Counter
from collections.abc import Iterable, Mapping
from contextlib import closing
from dataclasses import dataclass
from itertools import combinations, pairwise

from funatlas.studio.account_rank import NOISE, rank_rows
from funatlas.studio.account_terms import Language

_GENERIC = NOISE | {
    "account",
    "anyone",
    "another",
    "example",
    "actual",
    "actually",
    "reaction",
    "find",
    "describe",
    "report",
    "someone",
    "somebody",
    "experience",
    "question",
    "decision",
    "deciding",
    "considering",
    "weighing",
    "testing",
    "design",
    "see",
    "seen",
    "via",
    "able",
    "anything",
    "looking",
    "say",
    "said",
    "person",
    "maker",
    "one",
    "use",
    "may",
    "way",
    "trying",
    "tried",
    "felt",
    "feels",
    "being",
    "also",
    "still",
    "really",
    "might",
    "something",
    "possible",
    "things",
    "you",
    "such",
    "his",
    "her",
    "them",
    "here",
    "whether",
    "where",
    "let",
    "else",
    "give",
    "same",
    "somewhere",
    "again",
}
_REQUESTED = re.compile(
    r"\b(?:wish(?:ed|es)?|(?:would|could) (?:have )?(?:like|love|prefer)|suggest(?:s|ed)?|"
    r"request(?:ed|s)?|hope(?:s|d)? for|wanted)\b",
    re.I,
)
_EVALUATIVE = re.compile(
    r"\b(?:enjoy(?:s|ed)?|disliked?|loved?|liked?|appreciat(?:ed|es)|felt|frustrat\w*|"
    r"annoy\w*|hated?|prais\w*|prefer(?:s|red)?|criticiz\w*|tedious|bored|boring|"
    r"satisfying|confus\w*|reliev\w*|rewarding|stress\w*|fun)\b",
    re.I,
)


def tokenize(texts: Iterable[str]) -> list[tuple[str, ...]]:
    """Use the reference ranker's exact stemmer for both sides, without parsing query syntax."""
    values = list(texts)
    rows: list[list[str]] = [[] for _ in values]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE corpus USING fts5(text,tokenize='porter unicode61')")
        db.execute("CREATE VIRTUAL TABLE tokens USING fts5vocab(corpus,instance)")
        db.executemany("INSERT INTO corpus VALUES (?)", ((v,) for v in values))
        for doc, word in db.execute("SELECT doc,term FROM tokens ORDER BY doc,offset"):
            rows[doc - 1].append(word)
    return [tuple(row) for row in rows]


_IGNORED = frozenset(tokenize([" ".join(sorted(_GENERIC))])[0])


def content(words: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(w for w in words if w not in _IGNORED and (len(w) >= 3 or w.isdigit()))


@dataclass(frozen=True)
class Query:
    roles: tuple[tuple[tuple[str, ...], ...], ...]
    question: frozenset[str]
    adjacent: frozenset[tuple[str, str]]

    @classmethod
    def parse(cls, question: str, terms: Language) -> "Query":
        groups = (terms.interaction, terms.moment, terms.response)
        tokens = iter(tokenize([question, *(term for group in groups for term in group)]))
        original = frozenset(content(next(tokens)))
        phrases = tuple(tuple(content(next(tokens)) for _ in group) for group in groups)
        # Two adjacent slots can use synonyms from different alternatives. Keep
        # cross-products inside one role and restrict them to two-word expressions.
        pairs = [p for p in phrases[0] if len(p) == 2]
        adjacent = frozenset((a[0], b[1]) for a in pairs for b in pairs if a[0] != b[1])
        return cls(phrases, original, adjacent)


@dataclass(frozen=True)
class Match:
    key: str
    score: float
    # Lexical traces for debugging. None of these confer direct-match status.
    cues: tuple[tuple[str, ...], ...]


class Statements:
    """Filter scope and exclusions before construction. Statistics never cross editions."""

    def __init__(self, texts: Mapping[str, str]) -> None:
        self.texts = dict(sorted(texts.items()))
        self.words = dict(zip(self.texts, tokenize(self.texts.values()), strict=True))
        self.unique = {k: set(v) for k, v in self.words.items()}
        df = Counter(w for words in self.unique.values() for w in words)
        self.idf = {w: min(7.0, math.log((1 + len(texts)) / (0.5 + n))) for w, n in df.items()}

    def reference(self, terms: Language) -> list[str]:
        keys = list(self.texts)
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(
                "CREATE VIRTUAL TABLE english USING fts5(tokens, tokenize='porter unicode61')"
            )
            db.executemany("INSERT INTO english VALUES (?)", ((s,) for s in self.texts.values()))
            return [keys[i - 1] for i in rank_rows(db, terms)]

    def _role(self, words, present, phrases, query, used):
        """Credit a stem to at most one role. Prefer a whole expression to a fragment."""
        best, selected = 0.0, ()
        for phrase in phrases:
            hits = tuple(dict.fromkeys(w for w in phrase if w in present and w not in used))
            if not hits:
                continue
            weights = sorted(
                (self.idf[w] * (1.25 if w in query.question else 1.0) for w in hits), reverse=True
            )
            score = (weights[0] + 0.6 * sum(weights[1:])) / math.sqrt(len(set(phrase)))
            if (
                len(hits) > 1
                and len(hits) == len(phrase)
                and any(
                    words[i : i + len(phrase)] == phrase
                    for i in range(len(words) - len(phrase) + 1)
                )
            ):
                score *= 1.4
            elif len(hits) < len(set(phrase)):
                score *= 0.6
            if score > best:
                best, selected = score, hits
        return best, selected

    def rank(self, query: Query, candidates: Iterable[str] | None = None) -> list[Match]:
        keys = list(self.texts if candidates is None else candidates)
        if len(keys) != len(set(keys)) or any(k not in self.texts for k in keys):
            raise ValueError("A candidate is repeated or outside the indexed scope")
        matches = []
        anchors = {w for phrase in query.roles[0] for w in phrase}
        for key in keys:
            present = self.unique[key]
            if candidates is None and not anchors.intersection(present):
                continue
            used: set[str] = set()
            cues, weights = [], []
            # Never infer a new phrase from words on opposite sides of a sentence.
            pairs = tuple(p for p in pairwise(self.words[key]) if p in query.adjacent)
            for phrases in (query.roles[0] + pairs, *query.roles[1:]):
                score, hits = self._role(self.words[key], present, phrases, query, used)
                used.update(hits)
                cues.append(hits)
                weights.append(score)
            action, context, response = weights
            literal = sorted((self.idf[w] for w in query.question & present), reverse=True)
            overlap = sum(math.sqrt(a * b) for a, b in combinations(weights, 2))
            score = 1.5 * action + context + 0.6 * response + 0.5 * overlap + 0.6 * sum(literal[:4])
            if not action:
                score *= 0.5
            if _REQUESTED.search(self.texts[key]):
                score *= 0.65
            elif _EVALUATIVE.search(self.texts[key]):
                score *= 1.08
            matches.append(Match(key, round(score, 8), tuple(cues)))
        return sorted(matches, key=lambda m: (-m.score, m.key))
