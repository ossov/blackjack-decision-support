"""Runs one Voice turn at a time on its own thread, so recording never blocks the overlay.

Voice (Component 5) speaks the advice, listens for an allowed word and returns a move or asks
for the buttons. The move goes to the session with the turn's token; the session ignores it if
the advice has changed since (see Session.choose).
"""
from __future__ import annotations

import threading
from typing import Callable

from bjds.voice import run_turn

from .advice import Advice


class VoiceLink:
    def __init__(self, speak: Callable[[str], None], listen: Callable[[], str],
                 log: Callable[[object], None]):
        self.speak, self.listen, self.log = speak, listen, log
        self.session = None
        self._busy = threading.Lock()
        self._thread: threading.Thread | None = None

    def attach(self, session) -> None:
        self.session = session

    def __call__(self, advice: Advice, phase: str, legal: frozenset, token: int) -> None:
        if not self._busy.acquire(blocking=False):      # one interaction at a time
            return
        self._thread = threading.Thread(target=self._turn, args=(advice, phase, legal, token), daemon=True)
        self._thread.start()

    def _turn(self, advice: Advice, phase: str, legal: frozenset, token: int) -> None:
        try:
            result = run_turn(advice.text, phase, legal, self.speak, self.listen, self.log)
            if result.move:
                self.session.choose(result.move, source="voice", token=token)
            else:
                self.session.voice_failed(token, result.transcripts, result.error)
        finally:
            self._busy.release()

    def wait(self, timeout: float | None = 10) -> None:
        if self._thread is not None:
            self._thread.join(timeout)
