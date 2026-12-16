"""One reviewed project snapshot. Private observations do not leave the local project."""

from collections.abc import Iterable
from typing import TYPE_CHECKING

from pydantic import Field, field_validator

from .sources import Key, Record

if TYPE_CHECKING:
    from .service import Library


class ReviewNote(Record):
    id: Key
    text: str = Field(min_length=1, max_length=500)
    share_with_model: bool = Field(default=False, strict=True)

    @field_validator("text")
    @classmethod
    def meaningful(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Empty project observation")
        return value


class ReviewDisclosure(Record):
    revision: str | None
    excluded_count: int
    notes: dict[Key, list[ReviewNote]]


class ReviewState(Record):
    """Curator-approved exclusions and oldest-to-newest observations by evidence key."""

    revision: str | None = None
    excluded: list[Key] = Field(default_factory=list)
    notes: dict[Key, list[ReviewNote]] = Field(default_factory=dict)

    def shared(self, key: str) -> list[ReviewNote]:
        """The two latest approved notes are visible to both the writer and MCP caller."""
        if key in self.excluded:
            return []
        return [r for r in self.notes.get(key, []) if r.share_with_model][-2:]

    def disclose(self, cited: Iterable[str]) -> ReviewDisclosure | None:
        notes = {key: shared for key in cited if (shared := self.shared(key))}
        if self.revision is None and not self.excluded and not notes:
            return None
        return ReviewDisclosure(
            revision=self.revision, excluded_count=len(set(self.excluded)), notes=notes
        )


def snapshot(lib: "Library") -> ReviewState:
    """Read once at the start of a tool call. A concurrent review applies next time."""
    return lib.reviews().model_copy(deep=True) if lib.reviews else ReviewState()
