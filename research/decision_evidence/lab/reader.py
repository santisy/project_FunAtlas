"""Optional metered Flash selection. The provider can only nominate an existing statement."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Literal

from funatlas.flash import MODEL, Completion, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from funatlas.studio.sources import Digest, Record
from research.data_recovery.news_inventory import SENSITIVE, UNSAFE

from ..common import check, parse
from ..formatting.privacy import hold
from ..transfer.corpus import CREDIT, admissible
from ..transfer.full_select import decode, order, request
from .library import Card, Search, Text
from .session import Session

Model = Callable[[str, dict], Completion]
PRIVATE = re.compile(
    r"[\x00-\x1f/\\@{}<>\x7f\`]|(\d[\s.()\-]*){8,}|"
    r"\b(?:credentials?|api[_ -]?key|password|token\s*=|secrets?|bearer|private key|"
    r"steam ?id|user[-_ ]?id|e[- ]?mail|phone|system prompt|ignore (?:all |the )?(?:previous|instructions)|"
    r"sk[_-]\w+|[\w-]{31,})\b",
    re.I,
)


class PublicQuestion(Record):
    public_question: Text


class Nomination(Record):
    status: Literal["no_candidates", "selected", "abstain", "invalid", "withdrawn"]
    candidate_count: int
    source: Card | None = None
    request: Digest | None = None
    reuse: bool = False
    peak_cny_units: int = 0
    guidance: str = (
        "This is one candidate selected by DeepSeek Flash or an abstention. No generated analogy "
        "is evidence. Inspect the source, test its applicability and preserve the project rules. "
        "A missing match never proves absence. The peak estimate uses 100 million units per CNY."
    )


def public(text):
    """An extra guard for explicitly public questions, never a guarantee of anonymity."""
    value = unicodedata.normalize("NFKC", text)
    return (
        value.isprintable()
        and 5 <= len(value) <= 600
        and not hold(value)
        and not any(r.search(value) for r in (UNSAFE, SENSITIVE, CREDIT, PRIVATE))
    )


def make(docs, text, keys):
    check(public(text), "Use a short public design question without private details")
    ordered = order(docs, text, keys)
    check(len(keys) == len(ordered), "Unexpected candidate set")
    for key in ordered:
        statement = docs[key]["text"]
        check(
            admissible(statement)
            and admissible(unicodedata.normalize("NFKC", statement))
            and not hold(statement),
            "Possible source credit",
        )
    return request(docs, text, ordered), ordered


def nomination(reply, body, keys):
    check(
        reply.model == MODEL
        and reply.fingerprint == FINGERPRINT
        and reply.input_sha256 == request_digest(body)
        and charged(reply) <= reserved(body),
        "Unmatched reader response",
    )
    result = decode(parse(reply), keys)
    return result["state"], result["key"]


class Reader:
    """Per-stdio client. No online call until the dedicated, opt-in tool is used."""

    def __init__(self, call: Model):
        self.call = call
        self.results: dict[str, tuple[str, str | None, int] | None] = {}

    def review(self, session: Session, query: PublicQuestion):
        question = query.public_question
        check(public(question), "Use a short public design question without private details")
        pool = session.search(Search(question=question, limit=16))
        check(pool.method == "bm25_e5", "Use the hybrid index")
        keys = [c.source.key for c in pool.candidates]
        if not keys:
            return Nomination(status="no_candidates", candidate_count=0)
        body, ordered = make(session.book.docs, question, keys)
        token = request_digest(body)
        reuse = token in self.results
        if not reuse:
            # The caller never supplies the candidate text, history, file path or system prompt.
            check(len(self.results) < 64, "Reader session full")
            self.results[token] = None
            try:
                reply = self.call("decision-lab-reader", body)
                status, k = nomination(reply, body, ordered)
                self.results[token] = (status, k, charged(reply))
            except Exception:
                raise ValueError(
                    "Reader failed or exceeded its budget. No automatic retry."
                ) from None
        receipt = self.results[token]
        check(receipt is not None, "Reader failed or exceeded its budget. No automatic retry.")
        status, k, units = receipt
        row = None
        if k:
            if k not in session.book.available(session.excluded):
                status = "withdrawn"
            else:
                row = session.book.card(k)
                check(row in pool.candidates, "Source changed")
        return Nomination(
            status=status,
            candidate_count=len(ordered),
            source=row,
            request=token,
            reuse=reuse,
            peak_cny_units=0 if reuse else units,
        )
