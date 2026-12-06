"""The backup decision buttons: only what is allowed right now, with matching keys."""
import json
from pathlib import Path

from bjds.app.controls import button_for_key, buttons_for

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
MOVE = json.loads((CONTRACTS / "recommendation.move.example.json").read_text())
BET = json.loads((CONTRACTS / "recommendation.bet.example.json").read_text())
INSURANCE = json.loads((CONTRACTS / "recommendation.insurance.example.json").read_text())


def test_move_buttons_are_the_legal_moves_with_their_keys():
    buttons = buttons_for(MOVE)
    assert [(b.action, b.key, b.label) for b in buttons] == [
        ("hit", "H", "Hit"), ("stand", "S", "Stand"), ("double", "D", "Double")]


def test_the_engines_move_is_marked_as_recommended():
    assert [b.recommended for b in buttons_for(MOVE)] == [False, True, False]


def test_insurance_buttons_are_yes_and_no():
    buttons = buttons_for(INSURANCE)
    assert [(b.action, b.key, b.label, b.recommended) for b in buttons] == [
        ("yes", "Y", "Yes", False), ("no", "N", "No", True)]


def test_betting_has_no_buttons_the_player_bets_on_the_table():
    assert buttons_for(dict(BET, amount=40.0, min_bet=10.0, max_bet=1000.0)) == []


def test_no_recommendation_means_no_buttons():
    assert buttons_for(None) == []


def test_a_key_picks_its_button_in_either_case():
    buttons = buttons_for(MOVE)
    assert button_for_key("s", buttons).action == "stand"
    assert button_for_key("H", buttons).action == "hit"
    assert button_for_key("p", buttons) is None
