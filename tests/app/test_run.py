"""The one command that starts the App: simulator mode by default, advice-only real-table mode."""
from pathlib import Path

import cv2

from bjds.app.run import Pipeline, build_session, parse_args

FRAME = Path(__file__).resolve().parents[1] / "fixtures" / "recognise" / "seed3_000014.jpg"


def test_by_default_the_app_plays_the_simulator_with_voice_and_the_language_model_off():
    opts = parse_args([])
    assert opts.sim_url == "http://127.0.0.1:8765" and not opts.real
    assert not opts.voice and opts.llm is None


def test_real_table_mode_never_sends_moves_and_never_asks_the_simulator():
    opts = parse_args(["--real"])
    session = build_session(opts, send=lambda command: None)
    assert opts.sim_url is None
    assert session.send is None and session.engine.real_table


def test_simulator_mode_sends_the_engines_commands():
    def send(command):
        pass
    session = build_session(parse_args([]), send=send)
    assert session.send is send and not session.engine.real_table


def test_the_players_seat_comes_from_the_engine_config():
    assert build_session(parse_args([])).engine.player_seat == 4


def test_a_frame_becomes_a_table_reading_with_the_simulators_stage():
    asked = []
    pipe = Pipeline("http://sim", fetch=lambda url: asked.append(url) or {
        "phase": "player_turn", "insurance_offered": False, "discard": {"count": 0},
        "shoe": {"cut_card_out": False}, "truth": {"running_count": 3}})
    stage = cv2.imread(str(FRAME))
    pipe.reading(stage)
    reading, state = pipe.reading(stage)          # a bubble is trusted after two matching frames
    assert asked == ["http://sim", "http://sim"] and reading["stage"] == "player_turn"
    assert {h["seat"]: h["bubble"] for h in reading["hands"]}[4] == "10"
    assert state["truth"]["running_count"] == 3


def test_on_a_real_table_the_stage_comes_only_from_the_screen():
    pipe = Pipeline(None, fetch=lambda url: (_ for _ in ()).throw(AssertionError("asked the simulator")))
    reading, state = pipe.reading(cv2.imread(str(FRAME)))
    assert state is None and reading["stage"] in ("dealing", "player_turn")


def test_each_session_gets_its_own_log_file():
    assert parse_args([]).log.name.startswith("app-") and parse_args([]).log.suffix == ".jsonl"


def test_autoplay_is_refused_on_a_real_table():
    import pytest
    with pytest.raises(SystemExit):
        parse_args(["--real", "--autoplay"])
