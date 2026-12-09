"""Scripted shoes for the demonstration: a JSON file lists the cards dealt first."""
import json
from pathlib import Path

import pytest

from sim.cards import Shoe, hilo
from sim.server import Sim, parse_args


def write_shoe(tmp_path, first, seed=101, name="demo.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"about": "test shoe", "seed": seed, "first": first}))
    return path


def test_shoe_file_deals_its_listed_cards_first(tmp_path):
    shoe = Shoe.from_file(write_shoe(tmp_path, ["10", "6", "6", "K", "A"]))
    assert [shoe.draw().rank for _ in range(5)] == ["10", "6", "6", "K", "A"]


def test_shoe_file_still_holds_a_full_416_card_shoe(tmp_path):
    shoe = Shoe.from_file(write_shoe(tmp_path, ["10", "6", "6", "K", "A"]))
    assert len(shoe.cards) == 416
    ranks = [c.rank for c in shoe.cards]
    for rank in ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]:
        assert ranks.count(rank) == 32


def test_shoe_file_shoe_counts_back_to_zero(tmp_path):
    shoe = Shoe.from_file(write_shoe(tmp_path, ["2", "3", "4", "5", "6"] * 5))
    assert sum(hilo(c) for c in shoe.cards) == 0


def test_shoe_file_keeps_the_cut_card(tmp_path):
    shoe = Shoe.from_file(write_shoe(tmp_path, ["10", "6"]))
    assert shoe.cut_index == 208


def test_same_shoe_file_gives_same_shoe(tmp_path):
    path = write_shoe(tmp_path, ["10", "6"])
    assert Shoe.from_file(path).cards == Shoe.from_file(path).cards


def test_shoe_file_asking_for_more_of_a_rank_than_the_shoe_holds_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        Shoe.from_file(write_shoe(tmp_path, ["A"] * 33))


def test_shoe_file_with_an_unknown_rank_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        Shoe.from_file(write_shoe(tmp_path, ["10", "Z"]))


def test_every_demo_shoe_file_loads():
    from pathlib import Path
    files = sorted((Path(__file__).resolve().parent.parent / "sim" / "shoes").glob("*.json"))
    assert files, "no demo shoe files in sim/shoes/"
    for path in files:
        assert len(Shoe.from_file(path).cards) == 416, path.name


def test_shoe_option_makes_the_simulator_deal_from_the_file(tmp_path):
    path = write_shoe(tmp_path, ["9", "5", "7", "10"], seed=55)
    args = parse_args(["--shoe", str(path), "--no-others", "--history", str(tmp_path / "h.jsonl")])
    sim = Sim(args)
    assert args.seed == 55
    assert [sim.table.shoe.draw().rank for _ in range(4)] == ["9", "5", "7", "10"]


def test_a_shoe_can_be_named_by_its_short_name_in_sim_shoes():
    from sim.server import resolve_shoe
    shoes = Path(__file__).resolve().parent.parent / "sim" / "shoes"
    assert resolve_shoe("t1") == shoes / "t1.json"
    assert resolve_shoe("16v10_low") == shoes / "16v10_low.json"


def test_a_full_path_to_a_shoe_file_still_works(tmp_path):
    from sim.server import resolve_shoe
    path = write_shoe(tmp_path, ["10", "6"])
    assert resolve_shoe(str(path)) == path
