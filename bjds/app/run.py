"""The pieces the one command puts together: options, the session, and screen frame -> reading."""
from __future__ import annotations

import argparse
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from bjds.engine import Engine, EngineSettings
from bjds.recognise.bubbles import BubbleReader
from bjds.recognise.capture import stage_to_frame
from bjds.recognise.layout import Layout
from bjds.recognise.table_reading import TableReader

from .advice import Writer
from .session import Session, VoiceTurn
from .sim_hints import fetch_state, with_sim_hints

ROOT = Path(__file__).resolve().parents[2]
ENGINE_CONFIG = ROOT / "config" / "engine.example.json"
SIM_URL = "http://127.0.0.1:8765"
DEFAULT_LLM = "llama3.2:3b"                # the proposal's model, served locally by Ollama


@dataclass
class Options:
    sim_url: str | None
    real: bool
    voice: bool
    autoplay: bool
    llm: str | None
    fps: float
    select: bool
    piper_model: Path | None
    whisper_model: str | None
    log: Path
    visible: bool = False                 # screenshots and recordings see the overlay
    window: bool = False                  # an ordinary window instead of the overlay (always on Windows)


def default_piper_model(root: Path) -> Path | None:
    """The Piper voice, if it has been downloaded into the project's (git-ignored) models folder."""
    model = root / "models" / "piper" / "en_US-lessac-medium.onnx"
    return model if model.exists() else None


def wait_for_simulator(url: str, fetch: Callable[[str], dict | None] = fetch_state,
                       say: Callable[[str], None] = print, sleep: Callable[[float], None] = None) -> dict:
    """The simulator is started on its own: wait until it answers, saying once how to start it."""
    import time
    sleep = sleep or time.sleep
    told = False
    while (state := fetch(url)) is None:
        if not told:
            say(f"Waiting for the simulator at {url}. Start it in another terminal: python -m sim.server")
            told = True
        sleep(0.5)
    return state


def parse_args(argv=None) -> Options:
    p = argparse.ArgumentParser(prog="python -m bjds.app",
                                description="Blackjack decision support: the overlay, with every part running.")
    p.add_argument("--real", action="store_true",
                   help="real table: advice only, never sends a move or bet, never asks the simulator")
    p.add_argument("--sim", default=SIM_URL, metavar="URL", help="simulator address (default %(default)s)")
    p.add_argument("--no-voice", action="store_true", help="buttons and keys only: no spoken advice, no listening")
    p.add_argument("--autoplay", action="store_true",
                   help="simulator only: take the recommended choice each time (for testing)")
    p.add_argument("--llm", metavar="MODEL", default=DEFAULT_LLM,
                   help="local Ollama model that words the advice (default %(default)s)")
    p.add_argument("--no-llm", action="store_true", help="template sentences only, no language model")
    p.add_argument("--window", action="store_true",
                   help="show the advice in an ordinary window beside the table (always so on Windows)")
    p.add_argument("--visible", action="store_true",
                   help="let screenshots and recordings (OBS) see the overlay; Recognition masks it out")
    p.add_argument("--fps", type=float, default=5, help="table readings per second")
    p.add_argument("--select", action="store_true", help="pick the table's video area again")
    p.add_argument("--piper-model", type=Path, default=default_piper_model(ROOT),
                   help="Piper voice (.onnx; default models/piper/en_US-lessac-medium.onnx); without it macOS `say` speaks")
    p.add_argument("--whisper-model", help="override the Whisper model")
    p.add_argument("--log", type=Path, default=None, help="session log file (default logs/app-<date-time>.jsonl)")
    a = p.parse_args(argv)
    if a.real and a.autoplay:
        p.error("--autoplay is for the simulator only: on a real table the player makes every move")
    log = a.log or ROOT / "logs" / f"app-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    return Options(sim_url=None if a.real else a.sim, real=a.real, voice=not a.no_voice, autoplay=a.autoplay,
                   llm=None if a.no_llm else a.llm, fps=a.fps, select=a.select,
                   piper_model=a.piper_model, whisper_model=a.whisper_model, log=log, visible=a.visible, window=a.window)


def build_session(opts: Options, send: Callable[[dict], object] | None = None,
                  writer: Writer | None = None, voice: VoiceTurn | None = None,
                  log_path: Path | None = None, restart_table: Callable[[], object] | None = None) -> Session:
    settings = EngineSettings.load(ENGINE_CONFIG)
    engine = Engine(settings, log_path=log_path, real_table=opts.real)
    return Session(engine, writer=writer, send=None if opts.real else send, voice=voice,
                   autoplay=opts.autoplay, restart_table=None if opts.real else restart_table,
                   ask_seat=not opts.autoplay)


def capture_area(view: dict | None, saved: dict | None) -> dict | None:
    """Simulator only: capture exactly where the page says its table is. The saved area is used when
    the page has not said, is hidden, or is zoomed (its position would then be in the wrong units)."""
    if not view or not view.get("visible") or abs(float(view.get("zoom", 1)) - 1) > 0.02:
        return saved
    return {k: int(round(view[k])) for k in ("left", "top", "width", "height")}


class Pipeline:
    """Screen picture -> Recognition's table reading (+ the simulator's stage, in the simulator only)."""

    def __init__(self, sim_url: str | None, layout: Layout | None = None,
                 fetch: Callable[[str], dict | None] = fetch_state):
        self.sim_url = sim_url
        self.reader = BubbleReader(layout or Layout.load())
        self.table = TableReader()
        self.fetch = fetch
        self.bubbles: list = []          # the last bubbles read, for the live vision view

    def reading(self, stage: np.ndarray) -> tuple[dict, dict | None]:
        self.bubbles = self.reader.read(stage_to_frame(stage))
        reading = self.table.reading(self.bubbles)
        state = self.fetch(self.sim_url) if self.sim_url else None
        return with_sim_hints(reading, state), state


def single_instance(lock_path):
    """Hold a lock for as long as the App runs. Returns the open lock file, or None if another copy
    of the App already holds it (two copies would draw two overlays and act twice)."""
    from pathlib import Path
    Path(lock_path).parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, "w")
    try:
        try:
            import fcntl                                     # macOS and Linux
        except ImportError:
            fcntl = None
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:                                                # Windows
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return handle
