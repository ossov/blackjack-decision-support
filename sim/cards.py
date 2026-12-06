"""Cards, the 8-deck shoe and the Hi-Lo count value of each card."""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = ["S", "H", "D", "C"]


@dataclass(frozen=True)
class Card:
    rank: str
    suit: str

    @property
    def value(self) -> int:
        """Blackjack value with an ace counted as 1."""
        if self.rank == "A":
            return 1
        if self.rank in ("10", "J", "Q", "K"):
            return 10
        return int(self.rank)

    @property
    def label(self) -> str:
        """The card-value class used by the card detector: 2-9, 10 (10/J/Q/K) or A."""
        return "A" if self.rank == "A" else str(self.value)

    def to_dict(self) -> dict:
        return {"rank": self.rank, "suit": self.suit}


def hilo(card: Card) -> int:
    v = card.value
    if 2 <= v <= 6:
        return 1
    if v in (1, 10):
        return -1
    return 0


class Shoe:
    """A shuffled shoe with a cut card. The same seed always gives the same shoe."""

    def __init__(self, seed: int = 0, decks: int = 8, penetration: float = 0.5):
        self.seed = seed
        self.decks = decks
        self.penetration = penetration
        self.cards = [Card(r, s) for _ in range(decks) for s in SUITS for r in RANKS]
        random.Random(seed).shuffle(self.cards)
        self.position = 0
        self.cut_index = round(len(self.cards) * penetration)
        self.late_bubble: set[int] = set()   # shoe places whose bubble updates late

    @classmethod
    def stacked(cls, ranks: list[str], suit: str = "S") -> "Shoe":
        """A shoe that deals exactly these ranks in order (for tests and scripted demos)."""
        shoe = cls.__new__(cls)
        shoe.seed = None
        shoe.decks = 0
        shoe.penetration = 1.0
        shoe.cards = [Card(r, suit) for r in ranks]
        shoe.position = 0
        shoe.cut_index = len(shoe.cards) + 1
        shoe.late_bubble = set()
        return shoe

    @classmethod
    def from_file(cls, path, decks: int = 8, penetration: float = 0.5) -> "Shoe":
        """A seeded shoe whose first cards are the ranks listed in a JSON shoe file
        ({"seed": n, "first": ["10", "6", ...]}). The listed cards are taken out of the
        shuffled shoe and put on top, so it still holds every card and counts back to 0."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        shoe = cls(seed=data["seed"], decks=decks, penetration=penetration)
        top = []
        for rank in data["first"]:
            i = next((i for i, c in enumerate(shoe.cards) if c.rank == rank), None)
            if i is None:
                raise ValueError(f"{path}: no {rank!r} left in the shoe for the listed cards")
            top.append(shoe.cards.pop(i))
        shoe.cards = top + shoe.cards
        # "late_bubble": places in "first" (from 0) whose bubble does not update when they land
        for place in data.get("late_bubble", []):
            if not 0 <= place < len(top):
                raise ValueError(f"{path}: late_bubble place {place} is not one of the listed cards")
            shoe.late_bubble.add(place)
        return shoe

    def draw(self) -> Card:
        if self.position >= len(self.cards):
            raise RuntimeError("the shoe is empty")
        card = self.cards[self.position]
        self.position += 1
        return card

    @property
    def cut_card_out(self) -> bool:
        return self.position >= self.cut_index

    @property
    def remaining(self) -> int:
        return len(self.cards) - self.position

    def reshuffled(self) -> "Shoe":
        """A new shoe for the next shuffle, still reproducible from the first seed."""
        if self.seed is None:
            return self
        return Shoe(seed=self.seed * 1000 + 1, decks=self.decks, penetration=self.penetration)
