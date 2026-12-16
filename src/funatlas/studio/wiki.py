"""Attribution for a selected passage from one revision of English Wikipedia."""

from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .genres import Genre

PositiveID = Annotated[int, Field(strict=True, gt=0)]
CUTOFF = datetime(2026, 12, 15, tzinfo=UTC)
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
CHANGES = (
    "FunAtlas selected and normalized gameplay prose. "
    "Related FunAtlas paraphrases are adaptations under CC BY-SA 4.0."
)


def revision_url(revision: int) -> str:
    return f"https://en.wikipedia.org/w/index.php?oldid={revision}"


def history_url(pageid: int) -> str:
    return f"https://en.wikipedia.org/w/index.php?curid={pageid}&action=history"


def identity_url(revision: int) -> str:
    return f"https://www.wikidata.org/w/index.php?oldid={revision}"


def attribution(title: str, revision: int) -> str:
    return f"Wikipedia contributors, “{title}”, English Wikipedia, revision {revision}."


class WikiIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    method: Literal["P1733"]
    revision: PositiveID
    url: str

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.url != identity_url(self.revision):
            raise ValueError("Identity URL must cite the Wikidata revision")
        return self


class WikiReference(BaseModel):
    """Public attribution, keyed by Steam app and bound to the private import bytes."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    app: PositiveID
    game: str = Field(min_length=1, max_length=255)
    genre: Genre
    qid: str = Field(pattern=r"^Q[1-9][0-9]*$")
    pageid: PositiveID
    title: str = Field(min_length=1, max_length=255)
    revision: PositiveID
    timestamp: datetime
    fetched: datetime
    url: str
    history: str
    credit: str
    license: Literal["CC-BY-SA-4.0"]
    license_url: str
    changes: str
    identity: WikiIdentity
    section: str = Field(min_length=1, max_length=100)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    nbytes: PositiveID

    @model_validator(mode="after")
    def valid(self) -> Self:
        if (
            not self.timestamp.tzinfo
            or not self.fetched.tzinfo
            or self.timestamp > min(CUTOFF, self.fetched)
        ):
            raise ValueError("Wikipedia revision exceeds the cutoff or retrieval time")
        if (
            self.url != revision_url(self.revision)
            or self.history != history_url(self.pageid)
            or self.credit != attribution(self.title, self.revision)
            or self.license_url != LICENSE_URL
            or self.changes != CHANGES
        ):
            raise ValueError("Incomplete or incorrect article attribution")
        return self

    def resolves(self, body: bytes) -> bool:
        return len(body) == self.nbytes and sha256(body).hexdigest() == self.sha256
