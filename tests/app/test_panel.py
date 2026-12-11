"""The App's window (Windows, or --window on macOS): the overlay's information in an ordinary window
beside the table. What it shows is worked out by plain functions (tested everywhere); the Tk window
that draws them is tested only where a display is available."""
import json
from pathlib import Path

import pytest

from bjds.app.advice import Advice
from bjds.app.controls import buttons_for, seat_buttons
from bjds.app.panel import card_rows, choose_ui, history_lines, move_bar, stats, status_line
from bjds.app.session import OverlayState

MOVE = json.loads((Path(__file__).resolve().parents[2] / "contracts" / "recommendation.move.example.json").read_text())


# ------------------------------------------------------------------ what it shows
def test_the_window_shows_the_running_count_the_true_count_and_the_cards_played():
    assert stats(OverlayState(running_count=-3, true_count="-0.62", cards_played=40)) == ("-3", "-0.62", "40")


def test_the_move_is_shown_big_in_the_simulators_colour_for_it():
    assert move_bar(OverlayState(advice=Advice("stand", "Stand. 16 against 10, true count is +0.12.", "template"))) \
        == ("STAND", "stand", "16 against 10, true count is +0.12")
    assert move_bar(OverlayState(advice=Advice("hit", "Hit with 16 against a 10, true count is -0.12.", "llm"))) \
        == ("HIT", "hit", "Hit with 16 against a 10, true count is -0.12.")


def test_insurance_and_bets_read_as_words_in_the_bar():
    assert move_bar(OverlayState(advice=Advice("no", "No, the count is too low for insurance.", "llm")))[0] == "NO INSURANCE"
    assert move_bar(OverlayState(advice=Advice("bet", "Bet $10. True count is 0.00, no edge.", "template")))[0] == "BET $10"


def test_with_no_advice_the_bar_says_wait_while_cards_are_dealt():
    assert move_bar(OverlayState(stage="dealing"))[0] == "WAIT"
    assert move_bar(OverlayState(stage="betting"))[0] == ""


def test_your_cards_and_the_dealers_are_listed_with_your_total_and_one_row_per_hand_after_a_split():
    assert card_rows(OverlayState(player_hands=((("T", "6"), "16"),), dealer_cards=("T",))) == \
        [("You", ["10", "6"], "16"), ("Dealer", ["10"], None)]
    rows = card_rows(OverlayState(player_hands=((("8", "3"), "11"), (("8", "A"), "9/19")), dealer_cards=("6",)))
    assert [name for name, _, _ in rows] == ["Hand 1", "Hand 2", "Dealer"]


def test_the_status_line_says_when_voice_is_listening_and_otherwise_shows_the_message_or_choice():
    assert "Listening" in status_line(OverlayState(listening=True))
    assert status_line(OverlayState(message="Waiting for the table...", listening=True)) == "Waiting for the table..."
    assert status_line(OverlayState(choice="You chose: Hit (voice)")) == "You chose: Hit (voice)"


def test_the_history_shows_the_latest_choices_newest_first():
    lines = history_lines(OverlayState(history=tuple(f"17:00:0{i}  Hit  (voice)" for i in range(8))))
    assert len(lines) == 6 and lines[0].startswith("17:00:07")
    assert history_lines(OverlayState()) == ["History: your choices show here"]


# ------------------------------------------------------------------ which window
def test_windows_gets_the_window_and_macos_gets_the_overlay_unless_asked_for_the_window():
    assert choose_ui("win32", window=False) == "window"
    assert choose_ui("linux", window=False) == "window"
    assert choose_ui("darwin", window=False) == "overlay"
    assert choose_ui("darwin", window=True) == "window"


def test_window_is_off_unless_asked_for():
    from bjds.app.run import parse_args
    assert parse_args([]).window is False and parse_args(["--window"]).window is True


# ------------------------------------------------------------------ the window itself
# On macOS, Tk and the overlay's AppKit can't both start in one process (the App only ever starts
# one of them), so there the window's tests run in a process of their own (the test just below).
OWN_PROCESS = "BJDS_WINDOW_TESTS"


def test_on_macos_the_window_tests_pass_in_a_process_of_their_own():
    import os
    import subprocess
    import sys
    if sys.platform != "darwin" or os.environ.get(OWN_PROCESS):
        pytest.skip("only needed on macOS")
    pytest.importorskip("tkinter")
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", __file__, "-k", "window"],
                          env={**os.environ, OWN_PROCESS: "1"}, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout[-2000:]
    assert " passed" in done.stdout and "failed" not in done.stdout.splitlines()[-1]


@pytest.fixture
def window():
    import os
    import sys
    if sys.platform == "darwin" and not os.environ.get(OWN_PROCESS):
        pytest.skip("runs in its own process on macOS")
    tk = pytest.importorskip("tkinter")
    try:
        probe = tk.Tk()
        probe.destroy()
    except tk.TclError:
        pytest.skip("no display")
    from bjds.app.panel import Panel
    chosen, restarts = [], []
    p = Panel(on_choice=chosen.append, on_restart=lambda: restarts.append(1))
    p.chosen, p.restarts = chosen, restarts
    yield p
    p.close()


def test_the_window_shows_the_state_and_one_button_per_allowed_move(window):
    window.show(OverlayState(running_count=2, true_count="+0.25", cards_played=12,
                             advice=Advice("stand", "Stand. 16 against 10, true count is +0.25.", "template"),
                             buttons=tuple(buttons_for(MOVE))))
    assert window.text_of("move") == "STAND" and window.text_of("true") == "+0.25"
    assert [b.cget("text") for b in window.button_widgets] == ["Hit   H", "Stand   S", "Double   D"]


def test_a_click_or_a_key_in_the_window_reports_the_choice(window):
    window.show(OverlayState(buttons=tuple(buttons_for(MOVE))))
    window.button_widgets[0].invoke()
    window.key("s")
    window.key("p")                                       # not allowed now: nothing happens
    assert [b.action for b in window.chosen] == ["hit", "stand"]


def test_the_seat_picker_works_in_the_window(window):
    window.show(OverlayState(buttons=tuple(seat_buttons()), message="Which seat are you at? Pick 1-7."))
    window.key("4")
    assert window.chosen[-1].action == "seat" and window.chosen[-1].amount == 4


def test_in_the_window_restart_needs_a_second_press_and_v_and_l_toggle_vision_and_history(window):
    window.key("r")
    assert window.restarts == []
    window.key("r")
    assert window.restarts == [1]
    window.key("v")
    window.key("l")
    assert window.vision_on and not window.history_on


def test_work_from_another_thread_reaches_the_window(window):
    import threading
    t = threading.Thread(target=window.show_soon, args=(OverlayState(running_count=5),))
    t.start(); t.join()
    window.pump()
    assert window.text_of("running") == "+5"
