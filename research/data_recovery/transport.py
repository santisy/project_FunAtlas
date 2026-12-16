"""Isolate a failed provider request without resending it or confusing a hold with a grade."""

import re

from funatlas.flash import FlashHTTPError, request_digest
from scripts.studio.field.decision_cloud import CloudError

from . import constraints
from .receipts import digest
from .verified_account import read_screened


class Unresolved(RuntimeError):
    def __init__(self, stage, key, status):
        super().__init__("Recorded provider failure")
        self.info = dict(stage=stage, request=key, status=status)


class ReservedFlash:
    """Only a matching, durable, unresolved receipt can produce a transport hold."""

    def __init__(self, cache):
        self.cache = cache

    def get(self, stage, body):
        try:
            return self.cache.get(stage, body)
        except RuntimeError as error:
            if not (
                str(error) == "Prior reservation requires reconciliation"
                or re.fullmatch(r"DeepSeek network failure \([A-Za-z]+\)", str(error))
                or (
                    isinstance(error, FlashHTTPError)
                    and error.status in (408, 429, 500, 502, 503, 504)
                )
            ):
                raise
            key = request_digest(body)
            with self.cache.db() as db:
                receipt = db.execute("SELECT * FROM calls WHERE key=?", (key,)).fetchone()
            if (
                not receipt
                or receipt["body"] != key
                or receipt["stage"] != stage
                or receipt["raw"] is not None
                or receipt["status"]
                not in {
                    "unsettled",
                    "http-408",
                    "http-429",
                    "http-500",
                    "http-502",
                    "http-503",
                    "http-504",
                }
            ):
                raise
            raise Unresolved(stage, key, receipt["status"]) from None


class ReservedDecision:
    def __init__(self, ledger):
        self.ledger = ledger

    def call(self, stage, body, client=None):
        try:
            return self.ledger.call(stage, body, client)
        except RuntimeError as error:
            if not (
                (
                    isinstance(error, CloudError)
                    and error.code == 0
                    and error.reason == "TRANSPORT_UNRESOLVED"
                )
                or str(error) == "Unresolved prior call requires reconciliation"
            ):
                raise
            key = digest(body)
            with self.ledger.db() as db:
                receipt = db.execute(
                    "SELECT * FROM calls WHERE digest=? ORDER BY id DESC LIMIT 1", (key,)
                ).fetchone()
            if not receipt or receipt["stage"] != stage or receipt["status"] != "unsettled":
                raise
            raise Unresolved(stage, key, "unsettled") from None


def assess(ledger, client, cache, ref, *, first_only=False):
    """Verify the original source first. A partial grade is never eligible."""
    item = read_screened(ledger, ref)
    first = None
    try:
        first = constraints.verify(cache, item)
        result = first if first_only else constraints.finish(ledger, client, cache, item, first)
    except Unresolved as failure:
        if failure.info["stage"] == "literal-claim":
            first = dict(key=item.key, draft="transport", request=failure.info["request"])
        elif failure.info["stage"] == "clause-review":
            first = constraints.draft(cache, item)
        if first is None:
            raise
        result = dict(first, outcome="transport", hold=failure.info)
    return dict(screen=ref["request"], **result)
