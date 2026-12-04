"""Simulator only: the game stage, cut card and discard tray, taken from the simulator's state.

Recognition does not read these from the screen yet, so in the simulator the App fills them in
from `GET /api/state`. Bubbles, cards and the hand being played always come from the screen.
On a real table this is never used: those fields stay as Recognition sent them.
"""
from __future__ import annotations

import json
import urllib.request

CARDS_PER_DECK = 52
_STAGES = {"betting", "dealing", "player_turn", "dealer_turn", "round_over"}


def _stage(state: dict) -> str:
    phase = state.get("phase")
    if phase == "insurance":
        return "insurance" if state.get("insurance_offered") else "dealing"
    return phase if phase in _STAGES else "round_over"      # shuffle, starting


def with_sim_hints(reading: dict, state: dict | None) -> dict:
    if state is None:
        return reading
    hinted = {**reading, "stage": _stage(state),
              "cut_card_out": bool(state.get("shoe", {}).get("cut_card_out")),
              "discard_tray_height": state.get("discard", {}).get("count", 0) / CARDS_PER_DECK}
    if hinted["stage"] == "betting":     # no cards are dealt while bets are open: these are leftovers
        hinted.update(hands=[], dealer=None, active_hand=None)
    return hinted


def fetch_state(url: str, timeout: float = 0.3) -> dict | None:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/state", timeout=timeout) as r:
            return json.loads(r.read())
    except Exception:
        return None


def fetch_view(url: str, timeout: float = 0.3) -> dict | None:
    """Where the simulator page's table is on screen (GET /api/view), or None."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/view", timeout=timeout) as r:
            return json.loads(r.read()).get("view")
    except Exception:
        return None
