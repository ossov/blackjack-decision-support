"""The Engine plays the demo shoes on the simulator: it reads the simulator's bubbles (what a
perfect Recognition would send), and its commands go back through Table.command."""
from pathlib import Path

from bjds.engine import Engine, EngineSettings
from sim.cards import Shoe
from sim.table import Table

SHOES = Path(__file__).resolve().parent.parent / "sim" / "shoes"


def reading(t):
    s = t.snapshot()
    hands = [{"hand_id": f"seat{seat['seat']}" + ("b" if i else ""), "seat": seat["seat"], "bubble": h["bubble"]}
             for seat in s["seats"] for i, h in enumerate(seat["hands"]) if h.get("bubble")]
    bubble = s["dealer"]["bubble"]
    return {"stage": {"shuffle": "betting", "starting": "betting"}.get(s["phase"], s["phase"]),
            "hands": hands, "dealer": {"bubble": bubble} if bubble else None,
            "active_hand": f"seat{s['active'][0]}" if s.get("active") else None}


def play(name, rounds, engine=None):
    """Play the shoe for some rounds with the Engine choosing; return its recommendations."""
    t = Table(shoe=Shoe.from_file(SHOES / name), other_players=False, player_seat=4)
    e = engine or Engine(EngineSettings(player_seat=4, bankroll=1000), log_path=None)
    recs, finished, last = [], 0, None
    while finished < rounds:
        t.step(force=True)
        rec = e.process(reading(t)).recommendation
        if t.phase == "betting" and t.wait and t.wait.kind == "betting" and not t.seats[3].bet:
            t.command(e.submit_bet(10).command or {"type": "bet", "seat": 4, "amount": 10})
            t.act("deal")
        elif t.phase == "insurance" and rec and rec.get("kind") == "insurance":
            recs.append(rec)
            t.command(e.submit_insurance(rec["take"]).command)
        elif t.phase == "player_turn" and t.active and t.active[0] == 4 and rec and rec.get("kind") == "move":
            recs.append(rec)
            t.command(e.submit_move(rec["action"], rec["hand_id"]).command)
        if t.phase == "round_over" and last != t.round_no:
            last, finished = t.round_no, finished + 1
    if not e.overlay()["uncertain_cards"]:
        assert e.counter.running == t.running
    return recs


def test_engine_hits_16_against_10_in_the_low_count_demo():
    rec = play("16v10_low.json", 1)[-1]
    assert (rec["hand"]["total"], rec["upcard"], rec["action"]) == (16, 10, "hit")


def test_engine_stands_on_16_against_10_in_the_high_count_demo():
    rec = play("16v10_high.json", 2)[-1]
    assert (rec["hand"]["total"], rec["upcard"], rec["action"]) == (16, 10, "stand")
    assert rec["deviation"] is True


def test_engine_marks_the_two_cards_under_a_late_bubble_uncertain_in_the_unreadable_demo():
    e = Engine(EngineSettings(player_seat=4, bankroll=1000), log_path=None)
    play("unreadable_card.json", 1, engine=e)
    assert e.overlay()["uncertain_cards"] == 2
    hand = e.overlay()["player_hands"][0]
    assert hand["cards"].count("?") == 2


def test_engine_leaves_uncertain_cards_out_of_the_count_in_the_unreadable_demo():
    e = Engine(EngineSettings(player_seat=4, bankroll=1000), log_path=None)
    play("unreadable_card.json", 1, engine=e)
    seen = Table(shoe=Shoe.from_file(SHOES / "unreadable_card.json"))
    # every card dealt in round 1, as the simulator counts them, minus the two uncertain ones
    from sim.cards import hilo
    first = seen.shoe.cards[:6]
    uncertain = [first[4], first[5]]
    assert e.counter.running == sum(hilo(c) for c in first) - sum(hilo(c) for c in uncertain)


def test_engine_takes_insurance_in_the_insurance_demo():
    rec = play("insurance_tc3.json", 6)[-1]
    assert rec["kind"] == "insurance" and rec["take"] is True
