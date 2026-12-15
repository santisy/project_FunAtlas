"""Bounded reads from Valve. The transport is the only place we see an author object."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Annotated, Literal
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

ENDPOINT = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
AppId = Annotated[int, Field(gt=0, le=2**32 - 1)]
Language = Annotated[str, Field(pattern=r"^[a-z_]{2,24}$")]
Timestamp = Annotated[int, Field(ge=0, le=2**32 - 1)]
ReviewId = Annotated[str, Field(pattern=r"^[0-9]{1,20}$")]


class ReviewQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    app_id: AppId
    language: Language = "all"
    sort: Literal["recent", "updated"] = "recent"
    purchase: Literal["all", "steam", "other"] = "all"
    filter_offtopic: bool = True
    page_size: int = Field(default=50, ge=1, le=100)
    start: Timestamp | None = None
    end: Timestamp | None = None

    @model_validator(mode="after")
    def check_range(self) -> ReviewQuery:
        if (self.start is None) != (self.end is None):
            raise ValueError("Supply both start and end")
        if self.start is not None and self.end is not None and self.start > self.end:
            raise ValueError("start must precede end")
        return self

    def params(self, cursor: str = "*") -> dict[str, str]:
        query = {
            "appid": self.app_id,
            "languages": [self.language],
            "filter": {"recent": 1, "updated": 2}[self.sort],
            "purchase_type": {"steam": 0, "all": 1, "other": 2}[self.purchase],
            "filter_offtopic_activity": self.filter_offtopic,
            "review_type": 0,
            "num_per_page": self.page_size,
            "cursor": cursor,
        }
        if self.start is not None:
            query.update(date_range_start=self.start, date_range_end=self.end)
        return {"input_json": json.dumps(query, separators=(",", ":"))}


class Playtime(BaseModel):
    # An explicit allowlist excludes Steam IDs, profiles and hardware.
    playtime_at_review: int | None = Field(default=None, ge=0)
    playtime_forever: int | None = Field(default=None, ge=0)


class Review(BaseModel):
    recommendationid: ReviewId
    author: Playtime = Field(default_factory=Playtime)
    language: Language
    review: str = Field(default="", repr=False, exclude=True)
    timestamp_created: Timestamp
    timestamp_updated: Timestamp
    voted_up: bool = False
    steam_purchase: bool = False
    received_for_free: bool = False
    written_during_early_access: bool = False

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.review.encode()).hexdigest()

    @property
    def followup_minutes(self) -> int | None:
        then, now = self.author.playtime_at_review, self.author.playtime_forever
        return None if then is None or now is None or now < then else now - then

    def reference(self, start: int, end: int) -> ReviewRef:
        return ReviewRef(
            review_id=self.recommendationid,
            sha256=self.digest,
            start=start,
            end=end,
            language=self.language,
            created=self.timestamp_created,
            updated=self.timestamp_updated,
            at_review_minutes=self.author.playtime_at_review,
            recommended=self.voted_up,
        )


class ReviewRef(BaseModel):
    """Offsets are half-open UTF-8 byte positions, never character offsets."""

    model_config = ConfigDict(extra="forbid")
    review_id: ReviewId
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    language: Language
    created: Timestamp
    updated: Timestamp
    at_review_minutes: int | None = Field(ge=0)
    recommended: bool

    @model_validator(mode="after")
    def check_span(self) -> ReviewRef:
        if self.start >= self.end:
            raise ValueError("Empty or reversed source span")
        return self

    def query(self, app_id: int) -> ReviewQuery:
        return ReviewQuery(
            app_id=app_id,
            language=self.language,
            start=max(0, self.created - 1),
            end=min(2**32 - 1, self.created + 1),
            filter_offtopic=False,
            page_size=100,
        )

    def url(self, app_id: int) -> str:
        return ENDPOINT + "?" + urlencode(self.query(app_id).params())

    def resolve(self, review: Review | None) -> str | None:
        if (
            review is None
            or review.recommendationid != self.review_id
            or review.language != self.language
            or review.timestamp_created != self.created
            or review.timestamp_updated != self.updated
            or review.voted_up != self.recommended
            or review.digest != self.sha256
        ):
            return None
        data = review.review.encode()
        if len(data) < self.end:
            return None
        try:
            return data[self.start : self.end].decode()
        except UnicodeDecodeError:
            return None


class ReviewPage(BaseModel):
    reviews: list[Review] = Field(default_factory=list)
    cursor: str | None = None
    total_matching: int | None = None


@dataclass(frozen=True)
class ObservedPage:
    query: ReviewQuery
    fetched_at: datetime
    data: ReviewPage


class SteamError(Exception):
    """An upstream or protocol failure, never a negative opinion or a missing review."""


def retry_delay(header: str | None, attempt: int) -> float:
    if header:
        if header.isdigit():
            return float(header)
        try:
            return max(0, (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            pass
    return float(2**attempt)


class Steam:
    def __init__(self, http: httpx.Client, sleep: Callable[[float], None] = time.sleep):
        self.http = http
        self.sleep = sleep

    def page(self, query: ReviewQuery, cursor: str = "*") -> ObservedPage:
        for attempt in range(3):
            try:
                response = self.http.get(ENDPOINT, params=query.params(cursor), timeout=12)
            except httpx.TransportError:
                delay = retry_delay(None, attempt)
            else:
                if response.status_code == 200:
                    try:
                        payload = response.json()["response"]
                        if not isinstance(payload, dict) or not payload.keys() & {
                            "reviews",
                            "query_summary",
                            "total_matching",
                            "cursor",
                        }:
                            raise ValueError("Missing review envelope")
                        page = ReviewPage.model_validate(payload)
                    except (ValidationError, ValueError, KeyError, TypeError):
                        raise SteamError("Invalid response from Steam") from None
                    return ObservedPage(query, datetime.now(UTC), page)
                if response.status_code != 429 and response.status_code < 500:
                    raise SteamError(f"Steam HTTP {response.status_code}")
                delay = retry_delay(response.headers.get("Retry-After"), attempt)
            # Never retry earlier than Valve requests, or block an interactive tool indefinitely.
            if attempt == 2 or delay > 8:
                break
            self.sleep(delay)
        raise SteamError("Steam busy or unavailable. Retry later.")

    def pages(self, query: ReviewQuery, limit: int = 1) -> Iterator[ObservedPage]:
        if not 1 <= limit <= 20:
            raise ValueError("Choose between 1 and 20 pages")
        cursor = "*"
        seen: set[str] = set()
        for index in range(limit):
            if index:
                self.sleep(1)
            seen.add(cursor)
            page = self.page(query, cursor)
            yield page
            if not page.data.reviews or not page.data.cursor or page.data.cursor in seen:
                break
            cursor = page.data.cursor

    def find(self, app_id: int, ref: ReviewRef) -> Review | None:
        for page in self.pages(ref.query(app_id), limit=2):
            for review in page.data.reviews:
                if review.recommendationid == ref.review_id:
                    return review
        return None
