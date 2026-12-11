"""The one command that starts the App: simulator mode by default, advice-only real-table mode."""
from pathlib import Path

import cv2

from bjds.app.run import Pipeline, build_session, parse_args

FRAME = Path(__file__).resolve().parents[1] / "fixtures" / "recognise" / "seed3_000014.jpg"


def test_one_command_starts_recognition_engine_overlay_and_voice_but_never_the_simulator():
    opts = parse_args([])
    assert opts.sim_url == "http://127.0.0.1:8765" and not opts.real
    assert opts.voice and opts.llm == "llama3.2:3b"       # the local model words the advice by default
    assert not hasattr(opts, "start_sim")              # the simulator is started on its own


def test_voice_can_be_turned_off():
    assert not parse_args(["--no-voice"]).voice


def test_the_piper_voice_is_taken_from_the_projects_models_folder_when_it_is_there(tmp_path):
    from bjds.app.run import default_piper_model
    assert default_piper_model(tmp_path) is None
    model = tmp_path / "models" / "piper" / "en_US-lessac-medium.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"x")
    assert default_piper_model(tmp_path) == model


def test_the_app_waits_for_the_simulator_and_says_how_to_start_it_once():
    from bjds.app.run import wait_for_simulator
    answers, said = [None, None, {"phase": "betting"}], []
    state = wait_for_simulator("http://sim", fetch=lambda url: answers.pop(0), say=said.append, sleep=lambda s: None)
    assert state == {"phase": "betting"} and len(said) == 1 and "python -m sim.server" in said[0]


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


SAVED = {"left": 148, "top": 152, "width": 1690, "height": 910}


def test_in_the_simulator_the_capture_area_is_where_the_page_says_its_table_is():
    from bjds.app.run import capture_area
    view = {"left": 0.4, "top": 62.2, "width": 1690.3, "height": 909.6, "visible": True, "zoom": 1}
    assert capture_area(view, SAVED) == {"left": 0, "top": 62, "width": 1690, "height": 910}


def test_the_saved_area_is_used_when_the_page_is_hidden_zoomed_or_silent():
    from bjds.app.run import capture_area
    view = {"left": 0, "top": 62, "width": 1690, "height": 910, "visible": True, "zoom": 1}
    assert capture_area(None, SAVED) == SAVED
    assert capture_area(dict(view, visible=False), SAVED) == SAVED
    assert capture_area(dict(view, zoom=1.25), SAVED) == SAVED


def test_only_one_copy_of_the_app_runs_at_a_time(tmp_path):
    """Two copies would draw two overlays and act twice on the same table."""
    from bjds.app.run import single_instance
    first = single_instance(tmp_path / "app.lock")
    assert first is not None
    assert single_instance(tmp_path / "app.lock") is None
    first.close()
    assert single_instance(tmp_path / "app.lock") is not None


def test_the_pipeline_keeps_the_bubbles_it_read_for_the_vision_view():
    import numpy as np
    from bjds.app.run import Pipeline
    from bjds.recognise.bubbles import Bubble
    bubble = Bubble(seat=4, hand=0, kind="active", box=(800, 500, 100, 40), text="16")

    class Reader:
        def read(self, frame):
            return [bubble]

    pipe = Pipeline(None)
    pipe.reader = Reader()
    pipe.reading(np.zeros((1080, 1920, 3), np.uint8))
    assert pipe.bubbles == [bubble]


def test_the_app_asks_for_your_seat_at_launch_but_autoplay_keeps_the_configured_seat():
    assert build_session(parse_args([])).seat is None
    assert build_session(parse_args(["--autoplay"])).seat == 4


def test_the_advice_is_worded_by_the_proposals_local_model_unless_switched_off():
    assert parse_args([]).llm == "llama3.2:3b"
    assert parse_args(["--no-llm"]).llm is None


def test_visible_is_off_unless_asked_for():
    assert parse_args([]).visible is False and parse_args(["--visible"]).visible is True


def test_on_windows_the_single_copy_lock_uses_msvcrt(tmp_path, monkeypatch):
    import sys
    import types
    from bjds.app import run as run_module
    held = set()

    def locking(fd, mode, nbytes):
        if "app.lock" in held:                                       # one lock file in this test
            raise OSError("locked")
        held.add("app.lock")
    monkeypatch.setitem(sys.modules, "fcntl", None)                  # no fcntl, as on Windows
    monkeypatch.setitem(sys.modules, "msvcrt", types.SimpleNamespace(locking=locking, LK_NBLCK=2))
    first = run_module.single_instance(tmp_path / "app.lock")
    assert first is not None and run_module.single_instance(tmp_path / "app.lock") is None
