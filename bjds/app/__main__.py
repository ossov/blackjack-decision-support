"""Start the whole system with one command: Recognition, the Engine, the overlay and Voice.
The simulator is started on its own, first, in another terminal.

    python -m sim.server --decision-seconds 20     # terminal 1: the simulator (opens its table page)
    python -m bjds.app                             # terminal 2: everything else
    python -m bjds.app --no-voice                  # buttons and keys only
    python -m bjds.app --llm qwen2.5:1.5b          # a local model words the advice
    python -m bjds.app --real                      # real table: advice only, nothing is ever sent
    python -m bjds.app --visible                   # screenshots and OBS see the overlay (masked from Recognition)
    python -m bjds.app --window                    # an ordinary window instead of the overlay (always on Windows)

In the simulator the App reads the table wherever its page is; on a real table the first run asks
you to drag a box around the video area (config/capture.json). macOS asks once for Screen
Recording and Microphone permission for your terminal. Ctrl+C stops it and prints a summary.
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import wave
import time
from dataclasses import asdict
from datetime import datetime, timezone
from functools import partial

from .run import build_session, parse_args, Pipeline, single_instance, wait_for_simulator
from .sim_hints import fetch_state
from .vision import box_rects


def warm_up(audio) -> None:
    """Transcribe half a second of silence, so Whisper is loaded (and downloaded the first time)
    before the first turn instead of during it."""
    with tempfile.TemporaryDirectory() as folder:
        path = f"{folder}/silence.wav"
        with wave.open(path, "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            w.writeframes(bytes(2 * 8000))
        audio.transcribe(path)


def make_voice(opts):
    try:
        from bjds.voice.__main__ import LocalAudio
        from .voice_link import VoiceLink
        print("Loading Voice (Silero VAD and Whisper)...")
        audio = LocalAudio(opts.piper_model or "missing.onnx", opts.whisper_model)
        warm_up(audio)
    except Exception as error:
        print(f"Voice is off ({type(error).__name__}: {error}). The buttons and keys still work.")
        return None
    print("Voice: " + ("Piper" if opts.piper_model else "macOS say") + " speaks, Whisper listens.")
    log_file = opts.log.with_name(opts.log.stem + "-voice.jsonl")

    def log(result):
        event = {"timestamp": datetime.now(timezone.utc).isoformat(), **asdict(result)}
        with log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
    print("Voice is on: after the high beep say hit, stand, double or split (yes or no for insurance).")
    return VoiceLink(audio.speak, audio.listen, log)


def restart_simulator(url: str) -> None:
    """A new game in the simulator: a new shoe (and the starting balance)."""
    import urllib.request
    req = urllib.request.Request(f"{url}/api/restart", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()


def make_writer(model: str | None):
    if not model:
        return None
    from .advice import OllamaWriter
    writer = OllamaWriter(model)
    if not writer.available():
        print(f"The local model {model} is not in Ollama (ollama pull {model}): using the template sentences.")
        return None
    print(f"Loading the local model {model}...")
    try:
        OllamaWriter(model, timeout=60)("Reply with the word OK.")      # loaded now, not on the first turn
    except Exception as error:
        print(f"The local model did not answer ({error}): using the template sentences.")
        return None
    print(f"Advice sentences by the local model {model} (checked against the Engine's move; "
          "the template shows until its sentence arrives).")
    return writer


def main(argv=None) -> None:
    opts = parse_args(argv)
    opts.log.parent.mkdir(parents=True, exist_ok=True)
    lock = single_instance(opts.log.parent / "app.lock")
    if lock is None:
        raise SystemExit("The App is already running (its overlay is open). Stop that copy with Ctrl+C "
                         "in its terminal, or use it instead of starting another.")
    if opts.sim_url:
        wait_for_simulator(opts.sim_url)
        print(f"Simulator found at {opts.sim_url}.")

    from bjds.recognise.capture import ScreenGrabber, load_region
    from bjds.recognise.layout import Layout
    from .run import capture_area
    from .sim_hints import fetch_view

    saved = None if opts.select else load_region()
    region = None
    if opts.sim_url:                          # the page says where its table is: wait for it to load
        for _ in range(40):
            region = capture_area(fetch_view(opts.sim_url), None)
            if region:
                break
            time.sleep(0.25)
        if region:
            print(f"Reading the simulator's table where the page is: {region}")
    if region is None:
        if saved is None:
            from bjds.recognise.live import select_region
            saved = select_region()
        region = saved
        print(f"Reading the saved table area: {region}")

    from .panel import choose_ui
    from .placement import hide_overlay, overlay_frames
    use_window = choose_ui(sys.platform, opts.window) == "window"     # Windows: no overlay, a window

    send = restart_table = None
    if opts.sim_url:
        from sim.client import send_command
        send = partial(send_command, url=opts.sim_url)
        restart_table = partial(restart_simulator, opts.sim_url)
    voice = make_voice(opts) if opts.voice else None
    session = build_session(opts, send=send, writer=make_writer(opts.llm), voice=voice, log_path=opts.log,
                            restart_table=restart_table)
    if voice:
        voice.attach(session)
    first = fetch_state(opts.sim_url) if opts.sim_url else None
    # the count can be checked against the simulator's only if the App saw the shoe from its first card
    compare_count = bool(first and first["truth"]["cards_seen"] == 0)

    layout = Layout.load()

    def chosen(button):                          # main thread: hand the work to a worker thread
        def work():
            session.choose(button.action, source="button", amount=button.amount)
            overlay.show_soon(session.state)
        threading.Thread(target=work, daemon=True).start()

    def restart():                               # main thread: hand the work to a worker thread
        def work():
            overlay.show_soon(session.restart())
        threading.Thread(target=work, daemon=True).start()

    if use_window:
        from .panel import Panel
        overlay = Panel(on_choice=chosen, on_restart=restart)
    else:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
        from .overlay import Overlay
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        overlay = Overlay(overlay_frames(region, layout), on_choice=chosen, on_restart=restart, visible=opts.visible)
    stop = threading.Event()

    def loop():
        area = region
        grabber = ScreenGrabber(area)
        pipe = Pipeline(opts.sim_url, layout)
        period = 1 / opts.fps
        last_check = 0.0
        while not stop.is_set():
            start = time.time()
            if opts.sim_url and start - last_check > 1.0:     # follow the table if the window moves
                last_check = start
                moved = capture_area(fetch_view(opts.sim_url), area)
                if moved != area:
                    area = moved
                    grabber = ScreenGrabber(area)
                    overlay.move_soon(overlay_frames(area, layout))
                    session.engine.log.write("app_capture_area", **area)
            captured = time.perf_counter()
            stage = grabber.grab()
            if opts.visible and not use_window:            # the overlay is in the capture: mask it out
                stage = hide_overlay(stage, overlay.capture_rects(), area)
            reading, state = pipe.reading(stage)
            overlay.show_soon(session.step(reading, since=captured, sim_state=state))
            if overlay.vision_on and use_window:           # the live computer vision, in the window
                overlay.show_vision_soon(stage, pipe.bubbles)
            elif overlay.vision_on:                        # the live computer vision, drawn on the table
                overlay.show_boxes_soon(box_rects(pipe.bubbles, stage.shape, area))
            if compare_count and state and state.get("truth"):
                session.stats.check_count(session.engine.counter.running, state["truth"]["running_count"])
            time.sleep(max(0.0, period - (time.time() - start)))

    threading.Thread(target=loop, daemon=True).start()
    mode = "REAL TABLE (advice only)" if opts.real else f"simulator {opts.sim_url}"
    shown = "Window" if use_window else "Overlay"
    print(f"{shown} running on the {mode}. Session log: {opts.log}. Ctrl+C to stop.")
    try:
        if use_window:
            overlay.run()               # the window's own loop; closing it or Ctrl+C ends it
        else:
            from .overlay import run_events
            run_events()                # clicks and keys reach the overlay; Ctrl+C ends it
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        summary = session.stats.summary()
        session.engine.log.write("app_summary", **summary)
        print("Session summary:", json.dumps(summary))


if __name__ == "__main__":
    main()
