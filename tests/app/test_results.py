"""The results tables: one command compares an App session log with the simulator's history and
prints accuracy and timing tables (python -m bjds.app.results)."""
import json

from bjds.app.results import compare_cards, compare_counts, find_sim_history, main, session_tables


def write(path, events):
    path.write_text("".join(json.dumps(e) + "\n" for e in events))
    return path


def sim_card(t, rnd, rank, to="seat"):
    return {"event": "card", "time": t, "round": rnd, "to": to, "rank": rank}


def app_card(t, rnd, card, uncertain=False):
    return {"t": t, "event": "card", "round": rnd, "card": card, "uncertain": uncertain}


SIM = [{"event": "session_start", "time": 90.0},
       {"event": "round_start", "time": 100.0, "round": 1, "running_count": 0},
       sim_card(101, 1, "Q"), sim_card(101.5, 1, "6"), sim_card(102, 1, "K", to="dealer"),
       {"event": "round_start", "time": 200.0, "round": 2, "running_count": -1},
       sim_card(201, 2, "Q"), sim_card(201.5, 2, "9"), sim_card(202, 2, "6", to="dealer"), sim_card(203, 2, "4"),
       {"event": "pause", "time": 300.0}]

APP = [{"t": 95.0, "event": "session_start"},
       {"t": 102.5, "event": "round_start", "round": 1, "running_count": 0},
       app_card(103, 1, "T"), app_card(103, 1, "6"), app_card(103, 1, "T"),
       {"t": 202.5, "event": "round_start", "round": 2, "running_count": -1},
       app_card(203, 2, "T"), app_card(203, 2, "?", uncertain=True), app_card(204, 2, "5"),
       {"t": 210.0, "event": "app_advice", "action": "hit", "source": "llm", "ms": 900.0},
       {"t": 211.0, "event": "app_advice", "action": "stand", "source": "template"},
       {"t": 212.0, "event": "app_choice", "action": "hit", "source": "voice", "accepted": True, "sent": True},
       {"t": 213.0, "event": "app_choice", "action": "split", "source": "button", "accepted": False, "sent": False},
       {"t": 214.0, "event": "move", "move": "hit", "followed_advice": True},
       {"t": 215.0, "event": "app_voice_fallback", "token": 3},
       {"t": 299.0, "event": "app_summary", "frames": 1000, "median_ms": 60.5, "p95_ms": 80.25}]


def test_each_rounds_cards_are_compared_with_the_simulators_cards_with_10_j_q_k_as_one_rank():
    rounds = compare_cards(APP, SIM)
    assert rounds[0] == {"round": 1, "dealt": 3, "correct": 3, "wrong": 0, "uncertain": 0, "missed": 0}


def test_a_wrong_card_an_uncertain_card_and_a_missed_card_are_told_apart():
    rounds = compare_cards(APP, SIM)
    assert rounds[1] == {"round": 2, "dealt": 4, "correct": 1, "wrong": 1, "uncertain": 1, "missed": 1}


def test_the_running_count_at_each_round_start_is_compared_with_the_simulators():
    assert compare_counts(APP, SIM) == {"rounds": 2, "matched": 2}


def test_the_tables_give_accuracy_timing_advice_and_choices(tmp_path):
    text = session_tables(APP, SIM)
    for line in ("| Cards dealt | 7 |", "| Read correctly | 4 (57.1%) |", "| Read wrong | 1 (14.3%) |",
                 "| Marked uncertain (not counted) | 1 (14.3%) |", "| Missed | 1 (14.3%) |",
                 "| Running count matched at round start | 2 of 2 (100.0%) |",
                 "| Frame time, median | 60.5 ms |", "| Frame time, 95th percentile | 80.2 ms |",
                 "| Advice worded by the language model | 1 of 2 |", "| Language model time, median | 900 ms |",
                 "| By voice | 1 |", "| By button | 1 |", "| Refused (not allowed) | 1 |",
                 "| Voice gave up (buttons shown) | 1 |", "| Moves that followed the advice | 1 of 1 |"):
        assert line in text, line


def test_without_a_simulator_history_only_the_apps_own_tables_are_given():
    text = session_tables(APP, None)
    assert "Cards dealt" not in text and "| Frame time, median | 60.5 ms |" in text


def test_the_simulator_history_that_overlaps_the_session_is_found_by_time(tmp_path):
    write(tmp_path / "20261206-100000-seed1.jsonl", [{"event": "session_start", "time": 10.0},
                                                    {"event": "pause", "time": 50.0}])
    match = write(tmp_path / "20261206-110000-seed2.jsonl", SIM)
    assert find_sim_history(APP, tmp_path) == match


def test_one_command_writes_the_tables_to_a_markdown_file(tmp_path):
    app_log, sim_log = write(tmp_path / "app-1.jsonl", APP), write(tmp_path / "sim.jsonl", SIM)
    out = tmp_path / "results.md"
    main([str(app_log), "--sim", str(sim_log), "--out", str(out)])
    assert "| Read correctly | 4 (57.1%) |" in out.read_text()


def test_rounds_match_when_the_app_sees_betting_open_before_the_simulator_logs_bets_closed():
    early = [dict(e, t=e["t"] - 16) if e["event"] == "round_start" else e for e in APP]   # App: betting opens
    assert [r["round"] for r in compare_cards(early, SIM)] == [1, 2]


def test_rounds_close_together_are_each_matched_to_their_own_simulator_round():
    sim = [{"event": "round_start", "time": 100.0, "round": 1, "running_count": 0}, sim_card(101, 1, "5"),
           {"event": "round_start", "time": 109.0, "round": 2, "running_count": 1}, sim_card(110, 2, "9")]
    app = [{"t": 85.0, "event": "round_start", "round": 1, "running_count": 0}, app_card(101, 1, "5"),
           {"t": 104.0, "event": "round_start", "round": 2, "running_count": 1}, app_card(110, 2, "9")]
    assert [(r["round"], r["correct"]) for r in compare_cards(app, sim)] == [(1, 1), (2, 1)]


def test_model_errors_are_counted_apart_from_sentences_the_check_rejected():
    app = APP + [{"t": 220.0, "event": "app_advice_model_rejected", "why": "check", "text": "Stand."},
                 {"t": 221.0, "event": "app_advice_model_failed", "error": "TimeoutError: timed out"}]
    text = session_tables(app, None)
    assert "| Model sentences rejected by the move check | 1 |" in text
    assert "| Model errors or timeouts | 1 |" in text


def test_cards_dealt_after_the_app_stopped_are_not_counted_as_missed():
    sim = [{"event": "round_start", "time": 100.0, "round": 1, "running_count": 0},
           sim_card(101, 1, "5"), sim_card(102, 1, "9"), sim_card(110, 1, "K")]      # the K comes after the App stopped
    app = [{"t": 95.0, "event": "round_start", "round": 1, "running_count": 0},
           app_card(101, 1, "5"), app_card(102, 1, "9"), {"t": 105.0, "event": "app_summary", "frames": 10}]
    assert compare_cards(app, sim)[0] == {"round": 1, "dealt": 2, "correct": 2, "wrong": 0, "uncertain": 0, "missed": 0}


def test_a_session_that_joined_mid_shoe_is_judged_on_how_the_count_changed():
    sim = [{"event": "round_start", "time": 100.0, "round": 7, "running_count": 5}, sim_card(101, 7, "Q"),
           {"event": "round_start", "time": 200.0, "round": 8, "running_count": 4}]
    app = [{"t": 90.0, "event": "round_start", "round": 1, "running_count": 0}, app_card(101, 1, "T"),
           {"t": 190.0, "event": "round_start", "round": 2, "running_count": -1}]
    assert compare_counts(app, sim) == {"rounds": 2, "matched": 2}
