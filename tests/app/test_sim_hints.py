"""In the simulator only, the game stage, cut card and discard tray come from the simulator
(Recognition does not read them from the screen yet). Card values never do."""
from bjds.app.sim_hints import with_sim_hints

READING = {"stage": "dealing", "active_hand": None,
           "hands": [{"hand_id": "seat4", "seat": 4, "bubble": "16", "new_cards": []}],
           "dealer": {"bubble": "10", "new_cards": []},
           "discard_tray_height": None, "cut_card_out": False, "timestamp": 1.0}


def state(phase="player_turn", insurance=False, discard=104, cut=False):
    return {"phase": phase, "insurance_offered": insurance, "discard": {"count": discard},
            "shoe": {"cut_card_out": cut},
            "seats": [{"seat": 4, "hands": [{"bubble": "21"}]}], "dealer": {"bubble": "A"}}


def test_the_stage_comes_from_the_simulator():
    assert with_sim_hints(READING, state("player_turn"))["stage"] == "player_turn"
    assert with_sim_hints(READING, state("betting"))["stage"] == "betting"


def test_insurance_is_the_stage_only_while_it_is_offered():
    assert with_sim_hints(READING, state("insurance", insurance=True))["stage"] == "insurance"
    assert with_sim_hints(READING, state("insurance", insurance=False))["stage"] == "dealing"


def test_a_shuffle_or_start_up_counts_as_the_round_being_over():
    assert with_sim_hints(READING, state("shuffle"))["stage"] == "round_over"
    assert with_sim_hints(READING, state("starting"))["stage"] == "round_over"


def test_the_discard_tray_is_given_in_decks_and_the_cut_card_is_passed_on():
    hinted = with_sim_hints(READING, state(discard=104, cut=True))
    assert hinted["discard_tray_height"] == 2.0 and hinted["cut_card_out"] is True


def test_bubbles_and_cards_are_never_taken_from_the_simulator():
    hinted = with_sim_hints(READING, state())
    assert hinted["hands"] == READING["hands"] and hinted["dealer"] == READING["dealer"]
    assert hinted["active_hand"] is None


def test_without_a_simulator_state_the_reading_is_unchanged():
    assert with_sim_hints(READING, None) == READING


def test_bubbles_left_from_the_last_round_are_ignored_while_betting():
    """No cards are dealt while bets are open, so any bubble still on screen is a leftover."""
    hinted = with_sim_hints(READING, state("betting"))
    assert hinted["hands"] == [] and hinted["dealer"] is None and hinted["active_hand"] is None
