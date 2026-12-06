"""The App's session: table readings in, overlay state out; the player's choice goes to the
Engine and, in the simulator only, on to the simulator."""
from bjds.app.session import Session, hud_lines
from bjds.engine import Engine, EngineSettings

SEAT = 4


def reading(stage, hand=None, dealer=None, active=True):
    hands = [{"hand_id": "seat4", "seat": SEAT, "bubble": hand}] if hand else []
    return {"stage": stage, "hands": hands, "dealer": {"bubble": dealer} if dealer else None,
            "active_hand": "seat4" if hand and active else None}


def new_session(real_table=False, **kw):
    engine = Engine(EngineSettings(player_seat=SEAT, log_readings=False), real_table=real_table)
    sent = []
    kw.setdefault("send", None if real_table else sent.append)
    return Session(engine, **kw), sent


def deal_16_against_10(s):
    s.step(reading("betting"))
    s.step(reading("dealing", "10", "10", active=False))
    return s.step(reading("player_turn", "16", "10"))


def test_betting_shows_the_suggested_bet_but_no_bet_buttons():
    s, _ = new_session()
    state = s.step(reading("betting"))
    assert state.advice.text.startswith("Bet $10")
    assert state.buttons == ()


def test_a_chosen_bet_goes_to_the_engine_then_the_simulator():
    s, sent = new_session()
    s.step(reading("betting"))
    s.choose("bet", amount=10)
    assert sent == [{"type": "bet", "seat": SEAT, "amount": 10}]
    assert s.state.choice == "You bet: $10"


def test_the_players_turn_shows_the_engines_move_and_its_buttons():
    s, _ = new_session()
    state = deal_16_against_10(s)
    assert state.advice.action == "hit" and state.advice.text.startswith("Hit.")
    assert [b.action for b in state.buttons] == ["hit", "stand", "double"]


def test_voice_is_asked_once_per_new_piece_of_advice():
    turns = []
    s, _ = new_session(voice=lambda advice, phase, legal, token: turns.append((advice.action, phase, legal)))
    deal_16_against_10(s)
    s.step(reading("player_turn", "16", "10"))          # same table: no new turn
    assert turns == [("hit", "turn", frozenset({"hit", "stand", "double"}))]


def test_a_move_heard_by_voice_is_carried_out():
    tokens = []
    s, sent = new_session(voice=lambda advice, phase, legal, token: tokens.append(token))
    deal_16_against_10(s)
    s.choose("hit", source="voice", token=tokens[0])
    assert sent == [{"type": "move", "seat": SEAT, "hand_id": "seat4", "move": "hit"}]


def test_a_late_voice_result_for_old_advice_is_ignored():
    tokens = []
    s, sent = new_session(voice=lambda advice, phase, legal, token: tokens.append(token))
    deal_16_against_10(s)
    s.step(reading("player_turn", "19", "10"))          # the hand changed: new advice
    s.choose("hit", source="voice", token=tokens[0])
    assert sent == []


def test_when_voice_gives_up_the_player_is_told_to_use_the_buttons():
    tokens = []
    s, _ = new_session(voice=lambda advice, phase, legal, token: tokens.append(token))
    deal_16_against_10(s)
    s.voice_failed(tokens[0])
    assert "buttons" in s.state.message


def test_an_illegal_move_is_refused_with_the_reason_and_nothing_is_sent():
    s, sent = new_session()
    deal_16_against_10(s)
    s.choose("split")
    assert sent == [] and "non-pair" in s.state.message


def test_a_move_the_simulator_refuses_is_shown_to_the_player():
    def refuse(command):
        raise ValueError("it is not your turn")
    s, _ = new_session(send=refuse)
    deal_16_against_10(s)
    s.choose("hit")
    assert "not your turn" in s.state.message


def test_on_a_real_table_nothing_is_ever_sent():
    sent = []
    engine = Engine(EngineSettings(player_seat=SEAT, log_readings=False), real_table=True)
    s = Session(engine, send=sent.append)
    deal_16_against_10(s)
    s.choose("hit")
    assert sent == [] and s.state.choice == "You chose: Hit"


def test_the_advice_and_the_choice_go_in_the_session_log():
    s, _ = new_session()
    deal_16_against_10(s)
    s.choose("stand")
    events = [e["event"] for e in s.engine.log.events]
    assert "app_advice" in events and "app_choice" in events
    advice = next(e for e in s.engine.log.events if e["event"] == "app_advice" and e["action"] == "hit")
    assert advice["source"] == "template"


def test_the_overlay_shows_the_count_bet_move_and_cards_read():
    s, _ = new_session()
    lines = "\n".join(hud_lines(deal_16_against_10(s)))
    assert "Running -1" in lines and "True -0.12" in lines   # 10, 10 and 6 seen: -1 -1 +1; -1 / 8 decks
    assert "You: 10 6 (16)" in lines and "Dealer: 10" in lines
    assert "Hit." in lines


def test_uncertain_cards_are_left_off_the_overlay_and_only_counted():
    s, _ = new_session()
    deal_16_against_10(s)
    state = s.step(reading("player_turn", "BUST", "10"))     # 6 to 10 all bust 16: card unknown
    lines = "\n".join(hud_lines(state))
    assert "?" not in lines
    assert "You: 10 6" in lines and "1 uncertain card (not counted)" in lines


def test_each_step_is_timed_for_the_measurement_summary():
    s, _ = new_session()
    deal_16_against_10(s)
    summary = s.stats.summary()
    assert summary["frames"] == 3 and summary["median_ms"] >= 0


def test_autoplay_in_the_simulator_takes_the_recommended_choice():
    s, sent = new_session(autoplay=True)
    s.step(reading("betting"))
    deal_16_against_10(s)
    assert sent == [{"type": "bet", "seat": SEAT, "amount": 10.0},
                    {"type": "move", "seat": SEAT, "hand_id": "seat4", "move": "hit"}]


def test_a_frame_is_timed_from_its_screen_capture_not_just_the_engine_step():
    import time
    s, _ = new_session()
    s.step(reading("betting"), since=time.perf_counter() - 0.05)
    assert s.stats.summary()["median_ms"] >= 50


def test_a_command_the_simulator_refuses_is_written_to_the_session_log():
    def refuse(command):
        raise ValueError("betting is closed")
    s, _ = new_session(send=refuse)
    s.step(reading("betting"))
    s.choose("bet", amount=10)
    choice = next(e for e in s.engine.log.events if e["event"] == "app_choice")
    assert choice["sent"] is False and choice["send_error"] == "betting is closed"


def test_no_move_is_advised_while_another_seat_is_playing():
    """The player phase covers every seat; the player's hand is advised only when it is the active one."""
    s, sent = new_session(autoplay=True)
    s.step(reading("betting"))
    s.step(reading("dealing", "10", "10", active=False))
    others_turn = {"stage": "player_turn", "dealer": {"bubble": "10"}, "active_hand": "seat3",
                   "hands": [{"hand_id": "seat3", "seat": 3, "bubble": "12"},
                             {"hand_id": "seat4", "seat": SEAT, "bubble": "16"}]}
    state = s.step(others_turn)
    assert state.advice is None and state.buttons == () and sent[1:] == []
    state = s.step(dict(others_turn, active_hand="seat4"))
    assert state.advice.action == "hit"
    assert sent[1:] == [{"type": "move", "seat": SEAT, "hand_id": "seat4", "move": "hit"}]


NOT_READY = {"phase": "player_turn", "legal_moves": [], "insurance_offered": False}
READY = {"phase": "player_turn", "legal_moves": ["hit", "stand", "double"], "insurance_offered": False}


def test_a_move_waits_until_the_simulator_is_ready_for_it_and_the_engine_hears_of_it_only_then():
    s, sent = new_session()
    s.step(reading("betting"))
    s.step(reading("dealing", "10", "10", active=False))
    s.step(reading("player_turn", "16", "10"), sim_state=NOT_READY)
    s.choose("double")
    assert sent == [] and not any(e["event"] == "move" for e in s.engine.log.events)
    s.step(reading("player_turn", "16", "10"), sim_state=READY)
    assert sent == [{"type": "move", "seat": SEAT, "hand_id": "seat4", "move": "double"}]


def test_a_waiting_move_is_dropped_if_the_table_moves_on():
    s, sent = new_session()
    s.step(reading("betting"))
    s.step(reading("dealing", "10", "10", active=False))
    s.step(reading("player_turn", "16", "10"), sim_state=NOT_READY)
    s.choose("hit")
    s.step(reading("player_turn", "20", "10"), sim_state=READY)      # a different hand now
    assert sent == []


def test_when_voice_gives_up_the_overlay_shows_what_it_heard():
    tokens = []
    s, _ = new_session(voice=lambda advice, phase, legal, token: tokens.append(token))
    deal_16_against_10(s)
    s.voice_failed(tokens[0], ("uh what", "banana"))
    assert "banana" in s.state.message and "buttons" in s.state.message


def test_a_move_heard_by_voice_is_shown_as_heard_by_voice():
    tokens = []
    s, _ = new_session(voice=lambda advice, phase, legal, token: tokens.append(token))
    deal_16_against_10(s)
    s.choose("hit", source="voice", token=tokens[0])
    assert s.state.choice == "You chose: Hit (voice)"


def test_no_move_is_advised_or_spoken_until_the_players_bubble_is_green():
    """The player phase has started but no green (active) bubble is read yet: another seat may be
    playing, so nothing is said."""
    turns = []
    s, _ = new_session(voice=lambda advice, phase, legal, token: turns.append(advice.action))
    s.step(reading("betting"))
    s.step(reading("dealing", "10", "10", active=False))
    state = s.step(reading("player_turn", "16", "10", active=False))
    assert state.advice is None and turns == []
    s.step(reading("player_turn", "16", "10", active=True))
    assert turns == ["hit"]


class StoppableVoice:
    def __init__(self):
        self.turns, self.stops = [], 0

    def __call__(self, advice, phase, legal, token):
        self.turns.append(advice.action)

    def stop(self):
        self.stops += 1


def test_voice_stops_when_the_players_turn_ends():
    voice = StoppableVoice()
    s, _ = new_session(voice=voice)
    deal_16_against_10(s)
    assert voice.turns == ["hit"] and voice.stops == 0
    s.step(reading("player_turn", "16", "10", active=False))     # the green bubble moved on
    assert voice.stops == 1


# ---------------------------------------------------------------- history box
def test_a_move_said_by_voice_is_added_to_the_history():
    tokens = []
    s, _ = new_session(voice=lambda advice, phase, legal, token: tokens.append(token))
    deal_16_against_10(s)
    s.choose("hit", source="voice", token=tokens[0])
    assert "Hit" in s.state.history[-1] and "(voice)" in s.state.history[-1]


def test_a_bet_and_a_button_choice_are_in_the_history_with_how_they_were_made():
    s, _ = new_session()
    s.step(reading("betting"))
    s.choose("bet", amount=25)
    s.step(reading("dealing", "10", "10", active=False))
    s.step(reading("player_turn", "16", "10"))
    s.choose("hit")
    assert "Bet $25" in s.state.history[0] and "(button)" in s.state.history[0]
    assert "Hit" in s.state.history[1] and "(button)" in s.state.history[1]


def test_a_choice_against_the_advice_is_marked_in_the_history():
    s, _ = new_session()
    deal_16_against_10(s)
    s.choose("stand")
    assert "Stand" in s.state.history[-1] and "advised Hit" in s.state.history[-1]


def test_a_refused_choice_is_in_the_history_with_the_reason():
    s, _ = new_session()
    deal_16_against_10(s)
    s.choose("split")
    assert "Split" in s.state.history[-1] and "non-pair" in s.state.history[-1]


def test_what_voice_heard_but_could_not_use_is_in_the_history():
    tokens = []
    s, _ = new_session(voice=lambda advice, phase, legal, token: tokens.append(token))
    deal_16_against_10(s)
    s.voice_failed(tokens[0], ("uh what", "banana"))
    assert "banana" in s.state.history[-1] and "not a move" in s.state.history[-1]


def test_the_history_keeps_the_last_50_records():
    s, _ = new_session()
    for _ in range(30):
        s.step(reading("betting"))
        s.choose("bet", amount=10)
        s.choose("bet", amount=10)
    assert len(s.state.history) == 50


# ------------------------------------------------------------------- restart
def test_restart_puts_the_count_back_to_zero_and_the_decks_back_to_a_full_shoe():
    s, _ = new_session()
    deal_16_against_10(s)
    assert s.state.running_count == -1
    state = s.restart()
    assert state.running_count == 0 and state.true_count == "0.00" and state.decks_left == 8
    assert state.cards_played == 0
    assert s.engine.counter.cards_seen == 0 and state.advice is None and state.buttons == ()


def test_in_the_simulator_restart_also_deals_a_new_shoe_so_the_count_stays_right():
    restarted = []
    s, _ = new_session(restart_table=lambda: restarted.append(True))
    deal_16_against_10(s)
    s.restart()
    assert restarted == [True]


def test_on_a_real_table_restart_only_resets_the_count():
    restarted = []
    engine = Engine(EngineSettings(player_seat=SEAT, log_readings=False), real_table=True)
    s = Session(engine, restart_table=lambda: restarted.append(True))
    deal_16_against_10(s)
    s.restart()
    assert restarted == [] and s.state.running_count == 0


def test_restart_stops_voice_and_is_in_the_history_and_the_session_log():
    voice = StoppableVoice()
    s, _ = new_session(voice=voice)
    deal_16_against_10(s)
    s.restart()
    assert voice.stops == 1
    assert "Restart" in s.state.history[-1]
    assert any(e["event"] == "app_restart" for e in s.engine.log.events)


def test_the_overlay_shows_the_true_count_to_two_decimal_places():
    s, _ = new_session()
    assert deal_16_against_10(s).true_count == "-0.12"
    assert s.step(reading("betting")).true_count == "-0.12"


# ------------------------------------------------------------------ your seat
def seat_session():
    engine = Engine(EngineSettings(player_seat=SEAT, log_readings=False))
    sent = []
    return Session(engine, send=sent.append, ask_seat=True), sent


def reading_at(seat, stage, hand=None, dealer=None, active=True):
    hid = f"seat{seat}"
    return {"stage": stage, "hands": [{"hand_id": hid, "seat": seat, "bubble": hand}] if hand else [],
            "dealer": {"bubble": dealer} if dealer else None, "active_hand": hid if hand and active else None}


def test_at_launch_the_app_asks_which_seat_you_are_at_with_buttons_1_to_7():
    s, _ = seat_session()
    state = s.step(reading("betting"))
    assert [(b.action, b.key, b.label) for b in state.buttons] == [("seat", str(n), f"Seat {n}") for n in range(1, 8)]
    assert state.advice is None and "seat" in state.message.lower()


def test_there_is_no_advice_until_you_pick_your_seat():
    s, _ = seat_session()
    state = deal_16_against_10(s)
    assert state.advice is None and all(b.action == "seat" for b in state.buttons)


def test_after_you_pick_a_seat_the_advice_and_moves_are_for_that_seat():
    s, sent = seat_session()
    s.step(reading_at(2, "betting"))
    s.choose("seat", amount=2)
    assert s.engine.player_seat == 2 and s.state.buttons == () and s.state.history[-1].endswith("Seat 2")
    s.step(reading_at(2, "betting"))
    s.step(reading_at(2, "dealing", "10", "10", active=False))
    state = s.step(reading_at(2, "player_turn", "16", "10"))
    assert state.advice.action == "hit"
    s.choose("hit")
    assert sent[-1] == {"type": "move", "seat": 2, "hand_id": "seat2", "move": "hit"}


def test_another_seats_turn_gets_no_advice_once_you_have_picked_your_seat():
    s, _ = seat_session()
    s.step(reading_at(2, "betting"))
    s.choose("seat", amount=2)
    s.step(reading_at(4, "betting"))
    s.step(reading_at(4, "dealing", "10", "10", active=False))
    assert s.step(reading_at(4, "player_turn", "16", "10")).advice is None


def test_the_overlay_shows_how_many_cards_have_been_played_this_shoe():
    s, _ = new_session()
    assert deal_16_against_10(s).cards_played == 3          # your 10 and 6, the dealer's 10


# ------------------------------------------------------- the language model's sentence
def slow_writer(sentence):
    gate = __import__("threading").Event()

    def writer(prompt):
        gate.wait(5)
        return sentence
    return writer, gate


def test_the_template_shows_at_once_and_the_models_sentence_replaces_it_when_it_arrives():
    writer, gate = slow_writer("Hit. Sixteen is weak against a ten.")
    s, _ = new_session(writer=writer)
    state = deal_16_against_10(s)
    assert state.advice.action == "hit" and state.advice.source == "template"
    gate.set()
    s.wait_for_writer()
    state = s.step(reading("player_turn", "16", "10"))
    assert state.advice.source == "llm" and state.advice.text == "Hit. Sixteen is weak against a ten."


def test_a_model_sentence_that_arrives_after_the_advice_changed_is_dropped():
    writer, gate = slow_writer("Hit. Sixteen is weak against a ten.")
    s, _ = new_session(writer=writer)
    deal_16_against_10(s)
    s.step(reading("player_turn", "19", "10"))          # new advice: stand
    gate.set()
    s.wait_for_writer()
    assert s.step(reading("player_turn", "19", "10")).advice.action == "stand"
    assert s.state.advice.text.startswith("Stand")


def test_a_model_sentence_that_names_another_move_is_never_shown():
    s, _ = new_session(writer=lambda prompt: "Stand. Sixteen is too risky to hit.")
    deal_16_against_10(s)
    s.wait_for_writer()
    assert s.step(reading("player_turn", "16", "10")).advice.source == "template"


def test_the_models_sentence_and_its_time_go_in_the_session_log():
    s, _ = new_session(writer=lambda prompt: "Hit. Sixteen is weak against a ten.")
    deal_16_against_10(s)
    s.wait_for_writer()
    worded = [e for e in s.engine.log.events if e["event"] == "app_advice" and e["source"] == "llm"]
    assert worded and worded[-1]["action"] == "hit" and worded[-1]["ms"] >= 0


def test_the_model_does_not_word_the_bet_advice():
    prompts = []
    s, _ = new_session(writer=lambda prompt: prompts.append(prompt) or "Bet $10 on a hand of 10.")
    s.step(reading("betting"))
    s.wait_for_writer()
    assert prompts == [] and s.state.advice.source == "template"


def test_a_rejected_model_sentence_is_logged_with_its_text_and_why():
    s, _ = new_session(writer=lambda prompt: "Stand. Sixteen is too risky to hit.")
    deal_16_against_10(s)
    s.wait_for_writer()
    rejected = [e for e in s.engine.log.events if e["event"] == "app_advice_model_rejected"]
    assert rejected[-1]["text"] == "Stand. Sixteen is too risky to hit." and rejected[-1]["why"] == "check"


def test_a_model_error_is_logged_as_an_error_not_as_a_rejected_sentence():
    def broken(prompt):
        raise TimeoutError("timed out")
    s, _ = new_session(writer=broken)
    deal_16_against_10(s)
    s.wait_for_writer()
    events = s.engine.log.events
    assert not any(e["event"] == "app_advice_model_rejected" for e in events)
    assert "timed out" in next(e for e in events if e["event"] == "app_advice_model_failed")["error"]


# ------------------------------------------------------- Voice says the model's sentence
def test_with_a_model_voice_still_asks_at_once_without_waiting_for_its_sentence():
    turns = []
    writer, gate = slow_writer("Hit. Sixteen is weak against a ten.")
    s, _ = new_session(writer=writer, voice=lambda advice, phase, legal, token: turns.append(advice))
    deal_16_against_10(s)
    assert [a.action for a in turns] == ["hit"]
    gate.set()
    s.wait_for_writer()
    assert len(turns) == 1                       # the model's sentence does not start a second question


def test_when_the_models_sentence_is_rejected_voice_still_asks_with_the_engines_move():
    turns = []
    s, _ = new_session(writer=lambda prompt: "Stand. Sixteen is too risky to hit.",
                       voice=lambda advice, phase, legal, token: turns.append(advice))
    deal_16_against_10(s)
    s.wait_for_writer()
    assert [(a.action, a.source) for a in turns] == [("hit", "template")]


def test_voice_asks_once_per_new_advice_while_the_model_is_still_writing():
    turns = []
    writer, gate = slow_writer("Hit. Sixteen is weak against a ten.")
    s, _ = new_session(writer=writer, voice=lambda advice, phase, legal, token: turns.append(advice))
    deal_16_against_10(s)
    s.step(reading("player_turn", "19", "10"))          # new advice: stand
    gate.set()
    s.wait_for_writer()
    assert [a.action for a in turns] == ["hit", "stand"]


# ------------------------------------------------------- the count in the advice sentence
def test_the_advice_sentence_gives_the_true_count_as_the_overlay_shows_it():
    s, _ = new_session()
    state = deal_16_against_10(s)                     # running -1, 8 decks: the Engine's floor is -1
    assert state.true_count == "-0.12"
    assert "true count is -0.12" in state.advice.text and "count is -1" not in state.advice.text


def test_the_bet_sentence_gives_the_true_count_as_the_overlay_shows_it():
    s, _ = new_session()
    state = s.step(reading("betting"))
    assert "true count is 0.00" in state.advice.text.lower()


def test_the_model_is_given_the_true_count_as_the_overlay_shows_it():
    prompts = []
    s, _ = new_session(writer=lambda prompt: prompts.append(prompt) or "Hit with 16 against a 10.")
    deal_16_against_10(s)
    s.wait_for_writer()
    assert prompts and "true count is -0.12" in prompts[-1] and "count is -1" not in prompts[-1]
