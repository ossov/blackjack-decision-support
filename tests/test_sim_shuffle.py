"""The shuffle the page animates: the dealer collects the discard tray, riffles, then loads
the new shoe with the cut card. The game reports the stage and progress in the snapshot."""
from sim.cards import Shoe
from sim.table import SHUFFLE_DELAY, Table


def table_at_shuffle():
    t = Table(shoe=Shoe(seed=2, penetration=0.01), other_players=False, player_seat=4,
              balance=1000, auto_bet=10, auto_play=True)
    t.run_until("round_over")
    t.run_until("shuffle")
    return t


def test_no_shuffle_is_reported_outside_a_shuffle():
    t = Table(shoe=Shoe(seed=2), other_players=False, player_seat=4)
    t.run_until("betting")
    assert t.snapshot()["shuffle"] is None


def test_shuffle_starts_by_collecting_the_discard_tray():
    t = table_at_shuffle()
    s = t.snapshot()["shuffle"]
    assert s["stage"] == "collect" and s["progress"] == 0
    assert s["cards"] > 0                    # the cards that were in the tray


def test_discard_tray_is_empty_from_the_start_of_the_shuffle():
    # Recognition resets the count when the tray empties, so it must empty when the shuffle starts.
    t = table_at_shuffle()
    assert t.snapshot()["discard"]["count"] == 0


def test_shuffle_moves_through_riffle_then_load():
    t = table_at_shuffle()
    t.tick(SHUFFLE_DELAY * 0.5)
    assert t.snapshot()["shuffle"]["stage"] == "riffle"
    t.tick(SHUFFLE_DELAY * 0.4)
    assert t.snapshot()["shuffle"]["stage"] == "load"
    assert 0.85 < t.snapshot()["shuffle"]["progress"] < 1


def test_betting_opens_after_the_shuffle_finishes():
    t = table_at_shuffle()
    t.tick(SHUFFLE_DELAY)
    t.step()
    assert t.phase == "betting"
    assert t.snapshot()["shuffle"] is None
