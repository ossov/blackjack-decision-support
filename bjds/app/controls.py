"""The backup decision buttons: only what is allowed right now, each with its keyboard key.
Betting has no buttons: the player places the bet on the table (the suggested bet is on the card)."""
from __future__ import annotations

from dataclasses import dataclass

MOVE_KEYS = {"hit": "H", "stand": "S", "double": "D", "split": "P"}


@dataclass(frozen=True)
class Button:
    action: str                 # "hit", "stand", "double", "split", "yes", "no" or "bet"
    key: str
    label: str
    recommended: bool = False
    amount: float | None = None


def buttons_for(rec: dict | None) -> list[Button]:
    if rec is None:
        return []
    if rec["kind"] == "insurance":
        return [Button(a, a[0].upper(), a.capitalize(), rec["action"] == a) for a in ("yes", "no")]
    if rec["kind"] == "bet":
        return []
    return [Button(m, MOVE_KEYS[m], m.capitalize(), m == rec["action"])
            for m in rec["legal_moves"] if m in MOVE_KEYS]


def button_for_key(key: str, buttons: list[Button]) -> Button | None:
    return next((b for b in buttons if b.key == key.upper()), None)
