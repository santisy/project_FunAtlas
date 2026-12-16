"""Version and locate sources without storing original bodies, review IDs or accounts."""

from datetime import UTC, date, datetime, time
from hashlib import sha256
from typing import Annotated, Literal, Self
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..steam import ENDPOINT, AppId, ReviewQuery
from .wiki import WikiReference

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,59}$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Language = Literal["english", "schinese"]
Channel = Literal["listing", "announcement", "review", "discussion", "wiki"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Game(Record):
    key: Key
    app_id: AppId
    name: str = Field(min_length=1, max_length=100)
    alias: str = Field(min_length=1, max_length=50)
    news_before: date

    @property
    def news_cutoff(self) -> int:
        return int(datetime.combine(self.news_before, time(), tzinfo=UTC).timestamp())


class Plan(Record):
    pack: Key
    cutoff: datetime
    languages: list[Language] = Field(min_length=1, max_length=2)
    reviews_per_language: int = Field(ge=1, le=300)
    announcements_per_game: int = Field(ge=1, le=60)
    games: list[Game] = Field(min_length=1, max_length=8000)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.pack != "deckbuilding-v04" and (
            self.reviews_per_language > 50
            or self.announcements_per_game > 20
            or len(self.games) > 40
        ):
            raise ValueError("Legacy acquisition bounds exceeded")
        if self.cutoff.tzinfo is None or any(
            game.news_cutoff > self.cutoff.timestamp() for game in self.games
        ):
            raise ValueError("Use UTC cutoffs and keep announcements inside the study window")
        if (
            len(set(self.languages)) != len(self.languages)
            or len({g.app_id for g in self.games}) != len(self.games)
            or len({g.key for g in self.games}) != len(self.games)
        ):
            raise ValueError("Duplicate game or language in acquisition plan")
        return self


class Span(Record):
    start: int = Field(ge=0, strict=True)
    end: int = Field(gt=0, strict=True)
    sha256: Digest

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.start >= self.end:
            raise ValueError("Empty or reversed span")
        return self

    def check(self, body: bytes) -> bool:
        fragment = body[self.start : self.end]
        try:
            return (
                self.end <= len(body)
                and bool(fragment.decode().strip())
                and sha256(fragment).hexdigest() == self.sha256
            )
        except UnicodeDecodeError:
            return False


class Discussion(Record):
    site: Literal["itch", "lemmy"]
    post: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    thread: Key
    build: Literal["demo_or_prototype", "unverified"]

    @property
    def url(self) -> str:
        base = "https://itch.io/post/" if self.site == "itch" else "https://lemmy.world/comment/"
        return base + self.post


class Source(Record):
    key: Key
    game: Key
    channel: Channel
    language: Language | Literal["unknown"]
    created: int | None = Field(default=None, ge=1)
    updated: int | None = Field(default=None, ge=1)
    gid: str | None = Field(default=None, pattern=r"^[0-9]{1,20}$")
    sha256: Digest
    nbytes: int = Field(gt=0)
    fetched: datetime
    wiki: WikiReference | None = Field(default=None, exclude_if=lambda v: v is None)
    discussion: Discussion | None = None
    recommended: bool | None = Field(default=None, strict=True)
    early_access: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def metadata(self) -> Self:
        if self.fetched.tzinfo is None:
            raise ValueError("Source needs a retrieval timezone")
        if (self.channel == "discussion") != (self.discussion is not None):
            raise ValueError("Only a discussion has a post locator")
        if self.channel != "review" and (
            self.recommended is not None or self.early_access is not None
        ):
            raise ValueError("Only a Steam review can have recommendation metadata")
        if (self.channel == "wiki") != (self.wiki is not None):
            raise ValueError("Only a rule source can carry article attribution")
        if self.wiki:
            valid = (
                self.language == "english"
                and self.created == int(self.wiki.timestamp.timestamp())
                and self.gid is None
                and self.updated is None
                and self.fetched == self.wiki.fetched
                and self.nbytes == self.wiki.nbytes
                and self.sha256 == self.wiki.sha256
            )
        elif self.channel == "discussion":
            valid = self.gid is None and self.updated is None
        elif self.channel == "listing":
            valid = (
                self.created is None
                and self.updated is None
                and self.gid is None
                and self.language == "english"
            )
        elif self.channel == "announcement":
            valid = (
                self.created is not None
                and self.gid is not None
                and self.updated is None
                and self.language == "unknown"
            )
        else:
            valid = (
                self.language != "unknown"
                and self.created is not None
                and self.updated is not None
                and self.updated >= self.created
                and self.gid is None
            )
        if not valid or self.fetched.timestamp() < (self.updated or self.created or 0):
            raise ValueError("Channel metadata mismatch")
        return self

    def link(self, app_id: int) -> str:
        if self.wiki:
            if app_id != self.wiki.app:
                raise ValueError("Wrong Wikipedia game identity")
            return self.wiki.url
        if self.discussion:
            return self.discussion.url
        if self.channel == "listing":
            return f"https://store.steampowered.com/app/{app_id}/?l=english"
        if self.channel == "announcement":
            return f"https://store.steampowered.com/news/app/{app_id}/view/{self.gid}"
        return ENDPOINT + "?" + urlencode(self.review_query(app_id).params())

    def review_query(self, app_id: int) -> ReviewQuery:
        if self.channel != "review" or self.created is None:
            raise ValueError("Expected review")
        return ReviewQuery(
            app_id=app_id,
            language=self.language,
            start=max(0, self.created - 1),
            end=self.created + 1,
            filter_offtopic=False,
            page_size=100,
        )

    def resolves(self, body: bytes) -> bool:
        return len(body) == self.nbytes and sha256(body).hexdigest() == self.sha256


class Batch(Record):
    game: Key
    stream: Literal["listing", "announcement", "english", "schinese"]
    received: int = Field(ge=0)
    rejected: dict[Key, int]
    sources: list[Source]

    @model_validator(mode="after")
    def reconcile(self) -> Self:
        if any(n <= 0 for n in self.rejected.values()) or self.received != len(self.sources) + sum(
            self.rejected.values()
        ):
            raise ValueError("Inconsistent collection denominator")
        for s in self.sources:
            expected = s.language if s.channel == "review" else s.channel
            if s.game != self.game or expected != self.stream:
                raise ValueError("Wrong page for source")
        return self
