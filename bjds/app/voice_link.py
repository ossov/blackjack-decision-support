"""Runs Voice turns one at a time on their own thread, so recording never blocks the overlay.

Voice (Component 5) speaks the advice, listens for an allowed word and returns a move or asks
for the buttons. The move goes to the session with the turn's token; the session ignores it if
the advice has changed since (see Session.choose).

A newer decision replaces a question still in progress: the old turn stops at its next word or
recording (one recording already under way is let finish) and its answer is dropped, then the
newest decision is read out. Only the newest waiting decision is kept.
"""
from __future__ import annotations

import threading
from typing import Callable

from bjds.voice import run_turn

from .advice import Advice


class Superseded(Exception):
    """A newer decision came up while this Voice turn was running."""


class VoiceLink:
    def __init__(self, speak: Callable[[str], None], listen: Callable[[], str],
                 log: Callable[[object], None]):
        self.speak, self.listen, self.log = speak, listen, log
        self.session = None
        self._guard = threading.Lock()
        self._next = None
        self._running = False
        self._thread: threading.Thread | None = None

    def attach(self, session) -> None:
        self.session = session

    def __call__(self, advice: Advice, phase: str, legal: frozenset, token: int) -> None:
        with self._guard:
            self._next = (advice, phase, legal, token)
            if self._running:
                return
            self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while True:
            with self._guard:
                job, self._next = self._next, None
                if job is None:
                    self._running = False
                    return
            self._turn(*job)

    def _check(self) -> None:
        with self._guard:
            if self._next is not None:
                raise Superseded()

    def _speak(self, text: str) -> None:
        self._check()
        self.speak(text)

    def _listen(self) -> str:
        self._check()
        heard = self.listen()
        self._check()
        return heard

    def _turn(self, advice: Advice, phase: str, legal: frozenset, token: int) -> None:
        result = run_turn(advice.text, phase, legal, self._speak, self._listen, self.log)
        if result.error == Superseded.__name__:
            return
        if result.move:
            self.session.choose(result.move, source="voice", token=token)
        else:
            self.session.voice_failed(token, result.transcripts, result.error)

    def wait(self, timeout: float | None = 10) -> None:
        if self._thread is not None:
            self._thread.join(timeout)
