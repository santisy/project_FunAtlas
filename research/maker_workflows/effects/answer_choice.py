"""Explore a second route when a checked answer falls short. No generation or synthesis."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Answer:
    status: str
    offered: tuple[str, ...]
    cited: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.status not in {"explanation", "insufficient", "clarify"}:
            raise ValueError("Unexpected answer status")
        if len(self.cited) > 3 or len(set(self.cited)) != len(self.cited):
            raise ValueError("Invalid citations")
        if not set(self.cited) <= set(self.offered):
            raise ValueError("Citation outside the writer's input")

    @property
    def claims_match(self) -> bool:
        return self.status == "explanation" and bool(self.cited)


@dataclass(frozen=True, slots=True)
class Choice:
    use: str
    read: tuple[str, ...]


def choose(fixed: Answer, standard: Answer, supplement: Answer | None = None) -> Choice:
    """Use exactly one intact response. Never upgrade a partial or combine players.

    The caller verifies public question and edition bindings. Standard can make
    a second search. An optional targeted supplement is a separate experiment.
    In a live pipeline the extra branches would require additional inference.
    """
    if fixed.claims_match:
        return Choice("fixed", ("fixed",))
    read = ("fixed", "standard")
    if standard.claims_match and set(standard.cited).difference(fixed.cited):
        return Choice("standard", read)
    if supplement is not None:
        read += ("expanded",)
        if supplement.claims_match and set(supplement.cited).difference(fixed.cited):
            return Choice("expanded", read)
    if fixed.cited:
        return Choice("fixed", read)
    if supplement is not None and supplement.cited:
        return Choice("expanded", read)
    return Choice("standard" if standard.cited else "fixed", read)
