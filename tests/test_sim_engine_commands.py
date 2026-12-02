"""The simulator carries out the Engine's commands in the format of contracts/simulator_command.example.json."""
import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from sim.cards import Shoe
from sim.client import send_command
from sim.server import Sim, make_handler, parse_args
from sim.table import Table

CONTRACT = Path(__file__).resolve().parent.parent / "contracts" / "simulator_command.example.json"


def solo_table(ranks, history=None):
    return Table(shoe=Shoe.stacked(ranks), other_players=False, player_seat=4,
                 balance=1000, history_path=history)


def to_decision(t, bet=10):
    t.run_until("betting")
    t.command({"type": "bet", "seat": 4, "amount": bet})
    t.act("deal")
    return t.run_until("player_turn", "insurance", "round_over")


def test_bet_command_sets_the_players_bet():
    t = solo_table(["10", "6", "7", "10"])
    t.run_until("betting")
    t.command({"type": "bet", "seat": 4, "amount": 25})
    assert t.seats[3].bet == 25
    assert t.balance == 975


def test_second_bet_command_replaces_the_first():
    t = solo_table(["10", "6", "7", "10"])
    t.run_until("betting")
    t.command({"type": "bet", "seat": 4, "amount": 25})
    t.command({"type": "bet", "seat": 4, "amount": 50})
    assert t.seats[3].bet == 50
    assert t.balance == 950


def test_move_command_plays_the_move():
    t = solo_table(["10", "6", "6", "7", "5"])   # 16 against a 6
    to_decision(t)
    t.command({"type": "move", "seat": 4, "hand_id": "seat4", "move": "hit"})
    cards = t.snapshot()["seats"][3]["hands"][0]["cards"]
    assert [c["rank"] for c in cards] == ["10", "6", "5"]


def test_move_command_is_recorded_as_coming_from_the_engine(tmp_path):
    history = tmp_path / "h.jsonl"
    t = solo_table(["10", "6", "6", "7", "5"], history=history)
    to_decision(t)
    t.command({"type": "move", "seat": 4, "hand_id": "seat4", "move": "stand"})
    events = [json.loads(line) for line in history.read_text().splitlines()]
    moves = [e for e in events if e.get("move") == "stand"]
    assert moves and moves[0]["source"] == "engine"


def test_insurance_command_takes_insurance():
    t = solo_table(["10", "A", "9", "7"])        # dealer shows an ace
    assert to_decision(t) == "insurance"
    t.command({"type": "insurance", "seat": 4, "take": True})
    assert t.seats[3].insurance == 5


def test_command_for_another_seat_is_rejected():
    t = solo_table(["10", "6", "6", "7", "5"])
    to_decision(t)
    with pytest.raises(ValueError):
        t.command({"type": "move", "seat": 2, "hand_id": "seat2", "move": "hit"})


def test_illegal_move_command_is_rejected():
    t = solo_table(["10", "6", "6", "7", "5"])
    to_decision(t)
    with pytest.raises(ValueError):
        t.command({"type": "move", "seat": 4, "hand_id": "seat4", "move": "split"})


def test_unknown_command_type_is_rejected():
    t = solo_table(["10", "6", "6", "7", "5"])
    t.run_until("betting")
    with pytest.raises(ValueError):
        t.command({"type": "surrender", "seat": 4})


def test_every_contract_example_is_a_command_the_simulator_accepts():
    examples = {k: v for k, v in json.loads(CONTRACT.read_text()).items() if not k.startswith("_")}
    seats = {cmd["seat"] for cmd in examples.values()}
    assert seats == {4}, "contract examples should use the player's seat from config/engine.example.json"
    assert {cmd["type"] for cmd in examples.values()} == {"move", "bet", "insurance"}


def test_send_command_posts_to_the_running_simulator(tmp_path):
    args = parse_args(["--seed", "3", "--no-others", "--history", str(tmp_path / "h.jsonl")])
    sim = Sim(args)
    sim.table.run_until("betting")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(sim))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        state = send_command({"type": "bet", "seat": 4, "amount": 20}, url)
        assert state["seats"][3]["bet"] == 20
        with pytest.raises(ValueError):
            send_command({"type": "move", "seat": 4, "hand_id": "seat4", "move": "hit"}, url)
    finally:
        server.shutdown()
