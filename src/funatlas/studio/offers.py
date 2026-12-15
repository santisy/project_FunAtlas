"""One shop refresh with locked slots and an explicit definition of novelty."""

from math import comb
from typing import Annotated, Self

from pydantic import Field, model_validator

from .sources import Record

Coins = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]


class Shop(Record):
    """All counts refer to distinct items. Targets are a subset outside the current display."""

    pool: int = Field(strict=True, ge=1, le=5000)
    slots: int = Field(strict=True, ge=1, le=50)
    locked: int = Field(default=0, strict=True, ge=0, le=50)
    targets: int = Field(default=1, strict=True, ge=0, le=5000)
    minimum_new: int = Field(default=0, strict=True, ge=0, le=50)
    cash: Coins
    fee: Coins = 0
    buy_price: Coins = 0

    @model_validator(mode="after")
    def feasible(self) -> Self:
        if self.slots > self.pool or self.locked >= self.slots:
            raise ValueError("Show distinct items and leave at least one unlocked slot")
        if self.targets > self.pool - self.slots:
            raise ValueError("Targets must be absent from this display")
        if self.minimum_new > min(self.slots - self.locked, self.pool - self.slots):
            raise ValueError("The requested novelty guarantee is impossible")
        return self


class Novelty(Record):
    new_items: int
    displays: str
    with_target: str


class Refresh(Record):
    spec: Shop
    legal_refresh: bool
    allowed_displays: str
    target_displays: str
    probability_new_if_refreshed: float
    probability_target_if_refreshed: float
    probability_can_buy_target: float
    guaranteed_target_if_refreshed: bool
    possible_novelty: list[Novelty]
    interpretation: str
    assumptions: str


def refresh(shop: Shop) -> Refresh:
    available = shop.pool - shop.slots
    open_slots = shop.slots - shop.locked
    displays = hits = changed = 0
    rows = []
    for k in range(shop.minimum_new, min(available, open_slots) + 1):
        # Choose the other visible items from the old, unlocked slots.
        repeats = comb(open_slots, open_slots - k)
        count = comb(available, k) * repeats
        target = count - comb(available - shop.targets, k) * repeats
        displays += count
        hits += target
        if k:
            changed += count
        rows.append(Novelty(new_items=k, displays=str(count), with_target=str(target)))
    legal = shop.cash >= shop.fee
    funded = shop.cash >= shop.fee + shop.buy_price
    if not legal:
        explanation = "A refresh cannot be initiated with this balance. Display probabilities describe a hypothetical funded refresh."
    elif not funded:
        explanation = "The fee leaves too little currency to buy a target, even if one appears."
    elif hits == displays:
        explanation = (
            "Every allowed display contains a target. Check whether that certainty is intentional."
        )
    elif changed == displays:
        explanation = (
            "Every display contains something new. Some of those displays miss all targets."
        )
    else:
        explanation = "Repeating the original set is possible. Slot order plays no role here."
    return Refresh(
        spec=shop,
        legal_refresh=legal,
        allowed_displays=str(displays),
        target_displays=str(hits),
        probability_new_if_refreshed=changed / displays,
        probability_target_if_refreshed=hits / displays,
        probability_can_buy_target=hits / displays if funded else 0,
        guaranteed_target_if_refreshed=hits == displays,
        possible_novelty=rows,
        interpretation=explanation,
        assumptions="One refresh. New means absent from the immediately preceding display. Locks stay visible. Sample uniformly among unordered, distinct allowed displays after enforcing the minimum. All targets have the same price. No weights, pity counter, repeat purchases, stock depletion or player preferences.",
    )
