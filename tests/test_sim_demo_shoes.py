"""Each demo shoe in sim/shoes/ reaches the hand the demonstration needs, at the count it needs.
The demos run alone at the table (--no-others); warm-up rounds stand on 17."""
import math
from pathlib import Path

from sim.cards import Shoe
from sim.table import Table

SHOES = Path(__file__).resolve().parent.parent / "sim" / "shoes"


def demo_table(name):
    return Table(shoe=Shoe.from_file(SHOES / name), other_players=False, player_seat=4, balance=1000)


def next_decision(t, bet=10):
    t.run_until("betting")
    t.act("bet", amount=bet)
    t.act("deal")
    return t.run_until("player_turn", "insurance", "round_over")


def my_hand(t):
    return [c["rank"] for c in t.snapshot()["seats"][3]["hands"][0]["cards"]]


def warm_up(t, rounds):
    """Play the warm-up rounds: you hold 17 and stand, the dealer draws small cards and busts."""
    for _ in range(rounds):
        assert next_decision(t) == "player_turn"
        assert sum(int(r) for r in my_hand(t)) == 17
        t.act("stand")
        t.run_until("round_over")
        assert t.dealer.total > 21


def test_16v10_low_demo_gives_16_against_10_below_zero():
    t = demo_table("16v10_low.json")
    assert next_decision(t) == "player_turn"
    assert my_hand(t) == ["10", "6"] and t.snapshot()["dealer"]["cards"][0]["rank"] == "10"
    assert math.floor(t.true_count) < 0


def test_16v10_high_demo_gives_16_against_10_at_zero_or_above():
    t = demo_table("16v10_high.json")
    warm_up(t, 1)
    assert next_decision(t) == "player_turn"
    assert my_hand(t) == ["10", "6"] and t.snapshot()["dealer"]["cards"][0]["rank"] == "10"
    assert math.floor(t.true_count) >= 0


def test_insurance_demo_offers_insurance_at_plus_3_or_more():
    t = demo_table("insurance_tc3.json")
    warm_up(t, 5)
    assert next_decision(t) == "insurance"
    assert t.snapshot()["dealer"]["cards"][0]["rank"] == "A"
    assert math.floor(t.true_count) >= 3
