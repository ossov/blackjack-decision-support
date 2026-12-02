"""A late bubble: on the live table two cards sometimes land before a bubble updates.
A shoe file's "late_bubble" lists cards (by their place in "first") whose bubble does not
update when they land; it catches up when the hand's next card lands or the hand finishes."""
import json

import pytest

from sim.cards import Shoe
from sim.table import Table

# you 2, dealer 10, you 3, dealer hole 7; your hits: 10 (late bubble), then 4
FIRST = ["2", "10", "3", "7", "10", "4"]


def late_table(tmp_path, late=(4,), history=None):
    path = tmp_path / "late.json"
    path.write_text(json.dumps({"seed": 9, "first": FIRST, "late_bubble": list(late)}))
    return Table(shoe=Shoe.from_file(path), other_players=False, player_seat=4,
                 balance=1000, history_path=history)


def to_decision(t):
    t.run_until("betting")
    t.act("bet", amount=10)
    t.act("deal")
    assert t.run_until("player_turn", "insurance", "round_over") == "player_turn"


def my_bubble(t):
    return t.snapshot()["seats"][3]["hands"][0]["bubble"]


def test_shoe_file_late_bubble_gives_the_cards_places_in_the_shoe(tmp_path):
    assert late_table(tmp_path).shoe.late_bubble == {4}


def test_shoe_without_late_bubble_has_none(tmp_path):
    assert Shoe(seed=1).late_bubble == set()


def test_late_bubble_place_beyond_the_listed_cards_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        late_table(tmp_path, late=(6,))


def test_late_bubble_keeps_showing_the_old_total_when_the_card_lands(tmp_path):
    t = late_table(tmp_path)
    to_decision(t)
    assert my_bubble(t) == "5"
    t.act("hit")
    assert [c["rank"] for c in t.snapshot()["seats"][3]["hands"][0]["cards"]] == ["2", "3", "10"]
    assert my_bubble(t) == "5"


def test_late_bubble_catches_up_when_the_next_card_lands(tmp_path):
    t = late_table(tmp_path)
    to_decision(t)
    t.act("hit")
    t.act("hit")
    assert my_bubble(t) == "19"


def test_late_bubble_catches_up_when_the_hand_stands(tmp_path):
    t = late_table(tmp_path)
    to_decision(t)
    t.act("hit")
    t.act("stand")
    assert my_bubble(t) == "15"


def test_late_bubble_is_written_to_the_simulator_history(tmp_path):
    history = tmp_path / "h.jsonl"
    t = late_table(tmp_path, history=history)
    to_decision(t)
    t.act("hit")
    events = [json.loads(line) for line in history.read_text().splitlines()]
    late = [e for e in events if e["event"] == "bubble_late"]
    assert len(late) == 1 and late[0]["seat"] == 4 and late[0]["shoe_index"] == 4
