"""The App's session: table readings in, overlay state out.

Each step passes Recognition's table reading to the Engine. When the Engine's recommendation
changes, the App writes the advice sentence (advice.py), updates the overlay and, for a move or
insurance, starts a Voice turn. The player's choice (from Voice or a backup button) goes to the
Engine, which checks it; in the simulator the Engine's command is then sent to the simulator.
On a real table nothing is ever sent: the player acts and the Engine checks the next cards.
"""
from __future__ import annotations

import re
import statistics
import threading
import time
from dataclasses import dataclass, field, replace
from typing import Callable

from bjds.engine import Engine

from .advice import MODEL_KINDS, Advice, Writer, ask_model, explain
from .controls import Button, buttons_for, seat_buttons

VoiceTurn = Callable[[Advice, str, frozenset, int], None]     # advice, phase, legal moves, token


@dataclass(frozen=True)
class OverlayState:
    stage: str | None = None
    running_count: int = 0
    true_count: str = "0"
    decks_left: float = 8.0
    cards_played: int = 0                # cards counted this shoe (uncertain ones are not)
    bankroll: float = 0.0
    dealer_cards: tuple[str, ...] = ()
    player_hands: tuple[tuple[tuple[str, ...], str | None], ...] = ()   # (cards, total) per hand
    uncertain: int = 0
    advice: Advice | None = None
    buttons: tuple[Button, ...] = ()
    choice: str | None = None
    message: str | None = None
    listening: bool = False
    history: tuple[str, ...] = ()        # the player's choices and what Voice heard, oldest first


HISTORY_SIZE = 50
ASK_SEAT = "Which seat are you at? Pick 1-7 on the right."


def two_places(true_count: float) -> str:
    """The true count as the overlay shows it: two decimal places, signed ("+1.37", "-0.12", "0.00").
    The Engine's decisions still use its own whole-number rounding."""
    value = round(true_count, 2)
    return "0.00" if value == 0 else f"{value:+.2f}"


_COUNT = re.compile(r"\b(count is) [+-]?\d+(?:\.\d+)?", re.IGNORECASE)


def with_shown_count(rec: dict, true_count: float) -> dict:
    """The Engine's reason gives the true count rounded down ("count is -1"), which is what its
    strategy tables compare against. The sentence the player reads gives it as the overlay shows it
    ("true count is -0.12"), so the two never disagree."""
    reason = _COUNT.sub(lambda m: ("True" if m.group(1)[0] == "C" else "true") + f" count is {two_places(true_count)}",
                        rec["reason"])
    return {**rec, "reason": reason}


def choice_label(action: str, amount: float | None = None) -> str:
    if action == "bet":
        return f"Bet ${float(amount or 0):g}"
    if action in ("yes", "no"):
        return f"Insurance: {action}"
    return action.capitalize()


class Stats:
    """How long each table reading takes to become overlay state, for the measurement summary."""

    def __init__(self):
        self.times_ms: list[float] = []
        self.count_checks = 0
        self.count_matches = 0

    def add(self, ms: float) -> None:
        self.times_ms.append(ms)

    def check_count(self, engine_running: int, true_running: int) -> None:
        self.count_checks += 1
        self.count_matches += engine_running == true_running

    def summary(self) -> dict:
        t = sorted(self.times_ms)
        out = {"frames": len(t), "median_ms": round(statistics.median(t), 2) if t else 0.0,
               "p95_ms": round(t[int(0.95 * (len(t) - 1))], 2) if t else 0.0}
        if self.count_checks:
            out["count_matched_pct"] = round(100 * self.count_matches / self.count_checks, 1)
        return out


def _key(rec: dict | None) -> tuple | None:
    if rec is None:
        return None
    if rec["kind"] == "move":
        return ("move", rec["hand_id"], tuple(rec["hand"]["cards"]), rec["upcard"], rec["action"],
                tuple(rec["legal_moves"]))
    if rec["kind"] == "insurance":
        return ("insurance", rec["action"])
    return ("bet", rec["amount"])


class Session:
    def __init__(self, engine: Engine, writer: Writer | None = None,
                 send: Callable[[dict], object] | None = None, voice: VoiceTurn | None = None,
                 autoplay: bool = False, restart_table: Callable[[], object] | None = None,
                 ask_seat: bool = False):
        self.engine = engine
        self.seat: int | None = None if ask_seat else engine.player_seat   # None: not picked yet
        self.autoplay = autoplay and not engine.real_table     # simulator testing only
        self.writer = writer
        self.send = None if engine.real_table else send
        self.restart_table = None if engine.real_table else restart_table    # simulator: a new shoe
        self.voice = voice
        self.stats = Stats()
        self.state = OverlayState(bankroll=engine.bankroll)
        self._rec: dict | None = None
        self._rec_key: tuple | None = None
        self._token = 0
        self._lock = threading.RLock()
        self._sim_state: dict | None = None      # simulator only: is it ready for the player's choice?
        self._pending: tuple | None = None        # (action, source, amount, token) waiting for it
        self._voiced = False                      # Voice is asking about the current advice
        self._writer_threads: list[threading.Thread] = []

    # ---------------------------------------------------------------- readings
    def step(self, reading: dict, since: float | None = None, sim_state: dict | None = None) -> OverlayState:
        """since: time.perf_counter() when the screen was captured, so the timing covers the whole frame.
        sim_state: the simulator's state (simulator only), to hold a choice until it can be carried out."""
        start = time.perf_counter() if since is None else since
        self._sim_state = sim_state
        with self._lock:
            out = self.engine.process(reading)
            rec = out.recommendation if self.seat is not None else None   # no advice until you pick your seat
            active = reading.get("active_hand") if isinstance(reading, dict) else reading.active_hand
            if rec is not None and rec["kind"] == "move" and rec["hand_id"] != active:
                rec = None          # the player's bubble is not green: another seat, the dealer or nobody is playing
            new = _key(rec) != self._rec_key
            fresh = {}
            if new:
                self._rec, self._rec_key = rec, _key(rec)
                self._token += 1
                fresh = {"advice": None, "buttons": (), "message": None, "listening": False}
                if rec is not None:
                    shown = with_shown_count(rec, out.true_count)
                    advice = explain(shown)               # the template at once; the model's wording follows
                    self.engine.log.write("app_advice", round=out.round, token=self._token,
                                          **advice.to_dict())
                    fresh.update(advice=advice, buttons=tuple(buttons_for(rec)))
                if out.stage == "betting" and rec is not None:
                    fresh["choice"] = None
            ov = self.engine.overlay()
            self.state = replace(
                self.state, **fresh, stage=out.stage, running_count=out.running_count,
                true_count=two_places(out.true_count), decks_left=out.decks_left,
                cards_played=self.engine.counter.cards_seen,
                bankroll=self.engine.bankroll,
                dealer_cards=tuple(c for c in ov["dealer"]["cards"] if c != "?"),
                player_hands=tuple((tuple(c for c in h["cards"] if c != "?"), h["total"])
                                   for h in ov["player_hands"]),
                uncertain=ov["uncertain_cards"])
            if self.seat is None:
                self.state = replace(self.state, buttons=tuple(seat_buttons()), message=ASK_SEAT)
            token = self._token
            start_voice = (new and rec is not None and rec["kind"] in ("move", "insurance")
                           and self.voice and not self.autoplay)
            phase = None if rec is None else ("turn" if rec["kind"] == "move" else "insurance")
            if new and rec is not None and rec["kind"] in MODEL_KINDS and self.writer is not None:
                self._ask_writer(with_shown_count(rec, out.true_count), out.round, token, None)   # overlay only
            if start_voice:
                self.state = replace(self.state, listening=True)
        pending = self._pending
        if pending is not None and (pending[3] != self._token or self._ready(pending[0])):
            self._pending = None
            if pending[3] == self._token:
                self._carry_out(*pending[:3])
        if new and rec is not None and self.autoplay:
            self.choose("bet" if rec["kind"] == "bet" else rec["action"], source="autoplay",
                        amount=rec.get("amount") if rec["kind"] == "bet" else None)
        if new and not start_voice and self._voiced and hasattr(self.voice, "stop"):
            self.voice.stop()       # the question being asked is out of date: stop asking it
        if new:
            self._voiced = bool(start_voice)
        if start_voice:                 # Voice says just the move, at once: it does not wait for the model
            self.voice(self.state.advice, phase, frozenset(rec["legal_moves"]), token)
        self.stats.add((time.perf_counter() - start) * 1000)
        return self.state

    def _ask_writer(self, rec: dict, round_no, token: int, voice_phase: str | None) -> None:
        """The local model words the advice on its own thread, so the overlay never waits for it.
        Its sentence replaces the template only if it passes the move check and the advice has not
        changed meanwhile. With Voice on, the Voice turn starts once the model has answered: it says
        the model's sentence, or just the move if the sentence was rejected or the model failed."""
        def work():
            start = time.perf_counter()
            advice, text, why = ask_model(rec, self.writer)
            ms = round((time.perf_counter() - start) * 1000, 1)
            with self._lock:
                current = token == self._token
                if advice is None and text is None:
                    self.engine.log.write("app_advice_model_failed", round=round_no, token=token, ms=ms, error=why)
                elif advice is None:
                    self.engine.log.write("app_advice_model_rejected", round=round_no, token=token, ms=ms,
                                          why=why, text=text)
                elif current:
                    self.state = replace(self.state, advice=advice)
                    self.engine.log.write("app_advice", round=round_no, token=token, ms=ms, **advice.to_dict())
                if current and voice_phase is not None:
                    self.state = replace(self.state, listening=True)
                    self.voice(self.state.advice, voice_phase, frozenset(rec["legal_moves"]), token)
        self._writer_threads = [t for t in self._writer_threads if t.is_alive()]
        thread = threading.Thread(target=work, daemon=True)
        self._writer_threads.append(thread)
        thread.start()

    def wait_for_writer(self, timeout: float = 10) -> None:
        for thread in list(self._writer_threads):
            thread.join(timeout)

    # ----------------------------------------------------------------- choices
    def choose(self, action: str, source: str = "button", amount: float | None = None,
               token: int | None = None) -> OverlayState:
        if action == "seat":
            return self.sit(int(amount))
        with self._lock:
            if token is not None and token != self._token:
                self.engine.log.write("app_stale_choice", action=action, source=source, token=token)
                return self.state
            if not self._ready(action):
                # the screen shows the turn a moment before the simulator takes moves: wait for it,
                # and tell the Engine only when the move is carried out
                self._pending = (action, source, amount, self._token)
                self.engine.log.write("app_choice_waiting", action=action, source=source)
                self.state = replace(self.state, message="Waiting for the table...", listening=False)
                return self.state
            return self._carry_out(action, source, amount)

    def _ready(self, action: str) -> bool:
        s = self._sim_state
        if s is None or self.send is None:
            return True
        if action == "bet":
            return s.get("phase") == "betting"
        if action in ("yes", "no"):
            return bool(s.get("insurance_offered"))
        return action in (s.get("legal_moves") or [])

    def _carry_out(self, action: str, source: str, amount: float | None) -> OverlayState:
        with self._lock:
            if action == "bet":
                result = self.engine.submit_bet(float(amount))
            elif action in ("yes", "no"):
                result = self.engine.submit_insurance(action == "yes")
            else:
                result = self.engine.submit_move(action, source=source)
            entry = f"{choice_label(action, amount)}  ({source})" + self._against_advice(action, amount)
            if not result.accepted:
                self.engine.log.write("app_choice", action=action, amount=amount, source=source,
                                      accepted=False, reason=result.reason, sent=False)
                self.state = replace(self.state, message=f"Not allowed: {result.reason}", listening=False)
                self._record(f"{entry}  not allowed: {result.reason}")
                return self.state
            message, sent, error_text = None, False, None
            if self.send is not None and result.command is not None:
                try:
                    self.send(result.command)
                    sent = True
                except Exception as error:        # the simulator refused it, or is not running
                    error_text = str(error)
                    message = f"Simulator refused it: {error_text}"
            self.engine.log.write("app_choice", action=action, amount=amount, source=source,
                                  accepted=True, reason=result.reason, sent=sent, send_error=error_text)
            shown = result.shown + (" (voice)" if source == "voice" and result.shown else "")
            self.state = replace(self.state, choice=shown, message=message, listening=False)
            self._record(entry + (f"  simulator refused: {error_text}" if error_text else ""))
            return self.state

    def restart(self) -> OverlayState:
        """Start the count again from a full shoe. In the simulator the table deals a new shoe too
        (otherwise the count would be wrong); on a real table only the count is reset."""
        with self._lock:
            self.engine.counter.reset()
            self.engine.shuffle_pending = False
            self.engine.log.write("app_restart", new_shoe=self.restart_table is not None)
            self._rec, self._rec_key, self._pending = None, None, None
            self._token += 1
            voiced, self._voiced = self._voiced, False
            self.state = replace(self.state, advice=None, buttons=(), choice=None, listening=False,
                                 message="Restarted: count and decks reset", running_count=0,
                                 true_count=two_places(0), decks_left=self.engine.counter.decks_left(),
                                 cards_played=0)
            self._record("Restart: count and decks reset" + (", new shoe" if self.restart_table else ""))
        if voiced and hasattr(self.voice, "stop"):
            self.voice.stop()
        if self.restart_table is not None:
            try:
                self.restart_table()
            except Exception as error:            # the simulator is not running
                self.state = replace(self.state, message=f"Count reset; the simulator did not restart: {error}")
        return self.state

    def _against_advice(self, action: str, amount: float | None) -> str:
        rec = self._rec
        if rec is None:
            return ""
        if rec["kind"] == "bet":
            advised = choice_label("bet", rec["amount"])
        else:
            advised = choice_label(rec["action"])
        return "" if advised == choice_label(action, amount) else f"  advised {advised}"

    def sit(self, seat: int) -> OverlayState:
        """The player picked their seat: the Engine advises and checks moves for that seat only."""
        with self._lock:
            self.seat = seat
            self.engine.settings.player_seat = seat
            self.engine.log.write("app_seat", seat=seat)
            self._rec, self._rec_key = None, ("seat", seat)     # the next reading gives fresh advice
            self._token += 1
            self._pending = None
            self.state = replace(self.state, buttons=(), advice=None, message=None)
            self._record(f"Seat {seat}")
            return self.state

    def _record(self, text: str) -> None:
        line = f"{time.strftime('%H:%M:%S')}  {text}"
        self.state = replace(self.state, history=(self.state.history + (line,))[-HISTORY_SIZE:])

    def voice_failed(self, token: int, transcripts: tuple[str, ...] = (), error: str | None = None) -> None:
        with self._lock:
            self.engine.log.write("app_voice_fallback", token=token, transcripts=list(transcripts), error=error)
            if token == self._token:
                heard = " / ".join(f"'{t.strip()}'" for t in transcripts if t and t.strip())
                self.state = replace(self.state, listening=False,
                                     message=(f"Heard {heard}: not a move. " if heard else "Didn't catch that. ")
                                     + "Use the buttons or keys.")
                self._record(f"Voice heard {heard}: not a move" if heard else "Voice heard nothing")


def _cards(cards: tuple[str, ...]) -> str:
    """The Engine names a ten-value card "T"; the player sees "10"."""
    return " ".join("10" if c == "T" else c for c in cards) if cards else "-"


def hud_lines(state: OverlayState) -> list[str]:
    """The overlay's text, top to bottom."""
    lines = [f"Running {state.running_count:+d}   True {state.true_count}   Cards {state.cards_played}",
             f"Bankroll ${state.bankroll:,.0f}"]
    for cards, total in state.player_hands or (((), None),):
        lines.append(f"You: {_cards(cards)}" + (f" ({total})" if total and cards else ""))
    lines.append(f"Dealer: {_cards(state.dealer_cards)}")
    if state.uncertain:
        lines.append(f"{state.uncertain} uncertain card{'s' if state.uncertain > 1 else ''} (not counted)")
    if state.advice:
        lines.append(state.advice.text)
    if state.choice:
        lines.append(state.choice)
    if state.message:
        lines.append(state.message)
    return lines
