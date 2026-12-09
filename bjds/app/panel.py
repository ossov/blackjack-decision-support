"""The App's window: the overlay's information in an ordinary window beside the table.

Windows has no overlay (it is built on macOS windows), so there the App shows this window instead;
on macOS `python -m bjds.app --window` uses it too. It shows the same things: the count, the move in
the simulator's colour for that button, the advice sentence, your cards and the dealer's, the backup
buttons for the moves allowed now (and their keys), the seat picker, Vision, History and Restart.
Keep it beside the table, not over it: unlike the overlay it is in the screen capture.

What it shows is worked out by the plain functions below; the Tk window only draws them. It is built
with tkinter, which comes with Python, so nothing more needs installing.
"""
from __future__ import annotations

import base64
import queue
from typing import Callable

from .controls import Button, button_for_key
from .session import OverlayState

# the simulator's own button colours, as on the overlay
COLOURS = {"hit": "#2a9e45", "stand": "#c72929", "double": "#d9822b", "split": "#2970d6", "bet": "#b8870a",
           "yes": "#2a9e45", "no": "#c72929", "seat": "#4d6b99", "none": "#404047"}
BAR = {"yes": "TAKE INSURANCE", "no": "NO INSURANCE"}
HISTORY_LINES = 6
LISTENING = "Listening... say your move after the beep"
BG, CARD, TEXT, DIM, GOLD = "#101218", "#1b1e27", "#f4f4f6", "#9aa0ad", "#ffd95a"
TOGGLES = (("vision", "Vision", "V"), ("history", "History", "L"))


# ------------------------------------------------------------------ what the window shows
def choose_ui(platform: str, window: bool) -> str:
    """The overlay on macOS; this window on Windows (and anywhere else), or when asked for."""
    return "overlay" if platform == "darwin" and not window else "window"


def stats(state: OverlayState) -> tuple[str, str, str]:
    return f"{state.running_count:+d}", state.true_count, str(state.cards_played)


def move_bar(state: OverlayState) -> tuple[str, str, str]:
    """(the big bar's words, its colour key, the line under it)."""
    advice = state.advice
    if advice is None:
        return ("WAIT" if state.stage in ("dealing", "dealer_turn") else ""), "none", ""
    colour = advice.action if advice.action in COLOURS else "none"
    if advice.source == "llm":                    # the model's sentence goes below; the bar keeps the move
        return BAR.get(advice.action, advice.action.upper()), colour, advice.text
    head, _, rest = advice.text.partition(". ")
    rest = rest.rstrip(".")
    return head.rstrip(".").upper(), colour, rest[:1].upper() + rest[1:]


def card_rows(state: OverlayState) -> list[tuple[str, list[str], str | None]]:
    """(name, ranks, total) per row: your hand(s), then the dealer."""
    rank = lambda c: "10" if c == "T" else c          # noqa: E731
    hands = [(cards, total) for cards, total in state.player_hands if cards]
    rows = [("You" if len(hands) == 1 else f"Hand {i + 1}", [rank(c) for c in cards], total)
            for i, (cards, total) in enumerate(hands)]
    if state.dealer_cards:
        rows.append(("Dealer", [rank(c) for c in state.dealer_cards], None))
    return rows


def status_line(state: OverlayState) -> str:
    if state.message:
        return state.message
    if state.listening:
        return LISTENING
    return state.choice or ""


def history_lines(state: OverlayState) -> list[str]:
    latest = list(reversed(state.history))[:HISTORY_LINES]
    return latest or ["History: your choices show here"]


def vision_png(stage, bubbles, width: int = 480) -> bytes:
    """The table as Recognition sees it, with a box round every bubble it read (the overlay's Vision)."""
    import cv2
    from bjds.recognise.capture import stage_to_frame
    from .vision import COLOURS as BOX
    frame = stage_to_frame(stage).copy()
    for b in bubbles:
        rgb = BOX.get(b.kind, BOX["normal"])
        colour = tuple(int(255 * c) for c in reversed(rgb))
        x, y, w, h = b.box
        cv2.rectangle(frame, (x - 4, y - 4), (x + w + 4, y + h + 4), colour, 4)
        who = "D" if b.seat == 0 else f"{b.seat}" + (f".{b.hand}" if b.hand else "")
        cv2.putText(frame, f"{who}: {b.text or '?'}", (x - 4, y - 12), cv2.FONT_HERSHEY_SIMPLEX, 1.0, colour, 2)
    small = cv2.resize(frame, (width, int(frame.shape[0] * width / frame.shape[1])), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".png", small)[1].tobytes()


# ------------------------------------------------------------------ the window
class Panel:
    """A small always-on-top window with the overlay's information and its buttons."""

    def __init__(self, on_choice: Callable[[Button], None], on_restart: Callable[[], None] | None = None):
        import tkinter as tk
        self.tk = tk
        self.on_choice, self.on_restart = on_choice, on_restart
        self.buttons: list[Button] = []
        self.button_widgets: list = []
        self.vision_on, self.history_on = False, True
        self._restart_armed, self._quit = False, False
        self._queue: queue.SimpleQueue = queue.SimpleQueue()
        self._vision_image = None

        root = self.root = tk.Tk()
        root.title("Blackjack Decision Support")
        root.configure(bg=BG, padx=14, pady=14)
        root.attributes("-topmost", True)
        root.resizable(False, False)
        font = "Helvetica"
        self.labels: dict = {}

        top = tk.Frame(root, bg=CARD, padx=10, pady=8)
        top.pack(fill="x")
        for i, (key, name) in enumerate((("running", "RUNNING"), ("true", "TRUE"), ("cards", "CARDS"))):
            tk.Label(top, text=name, bg=CARD, fg=DIM, font=(font, 10, "bold")).grid(row=0, column=i, padx=18)
            self.labels[key] = tk.Label(top, text="", bg=CARD, fg=TEXT, font=(font, 26, "bold"))
            self.labels[key].grid(row=1, column=i, padx=18)
        self.labels["move"] = tk.Label(root, text="", bg=COLOURS["none"], fg=TEXT, font=(font, 22, "bold"), pady=6)
        self.labels["move"].pack(fill="x", pady=(10, 4))
        self.labels["reason"] = tk.Label(root, text="", bg=BG, fg=TEXT, font=(font, 12), wraplength=340,
                                         justify="left", anchor="w")
        self.labels["reason"].pack(fill="x")
        self.cards = tk.Frame(root, bg=BG)
        self.cards.pack(fill="x", pady=6)
        self.labels["status"] = tk.Label(root, text="", bg=BG, fg=GOLD, font=(font, 12, "bold"), wraplength=340,
                                         justify="left", anchor="w")
        self.labels["status"].pack(fill="x")
        self.button_frame = tk.Frame(root, bg=BG)
        self.button_frame.pack(fill="x", pady=(8, 4))
        row = tk.Frame(root, bg=BG)
        row.pack(fill="x")
        self.toggle_widgets = {}
        for name, label, key in TOGGLES:
            w = tk.Button(row, text=f"{label}   {key}", command=lambda n=name: self.toggle(n))
            w.pack(side="left", expand=True, fill="x", padx=2)
            self.toggle_widgets[name] = w
        self.restart_widget = tk.Button(root, text="Restart   R", command=self.restart_pressed)
        self.restart_widget.pack(fill="x", pady=4)
        self.labels["history"] = tk.Label(root, text="", bg=BG, fg=DIM, font=("Courier", 11), justify="left", anchor="w")
        self.labels["history"].pack(fill="x")
        self.vision_label = tk.Label(root, bg=BG)
        root.bind("<Key>", lambda e: self.key(e.char or ""))
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.show(OverlayState())
        root.after(50, self._tick)

    # ---------------------------------------------------------------- input
    def key(self, chars: str) -> None:
        letter = chars[:1].lower() if chars else ""
        for name, _, key in TOGGLES:
            if letter == key.lower():
                return self.toggle(name)
        if letter == "r":
            return self.restart_pressed()
        button = button_for_key(chars[:1], self.buttons) if chars else None
        if button is not None:
            self.on_choice(button)

    def toggle(self, name: str) -> None:
        setattr(self, f"{name}_on", not getattr(self, f"{name}_on"))
        if name == "vision":
            if self.vision_on:
                self.vision_label.pack(pady=(8, 0))
            else:
                self.vision_label.pack_forget()
        self.labels["history"].configure(text="\n".join(self._history) if self.history_on else "")

    def restart_pressed(self) -> None:
        """The first press asks for a second one within 3 seconds; the second restarts."""
        if not self._restart_armed:
            self._restart_armed = True
            self.restart_widget.configure(text="Press R again to restart")
            self.root.after(3000, self._disarm)
            return
        self._disarm()
        if self.on_restart is not None:
            self.on_restart()

    def _disarm(self) -> None:
        self._restart_armed = False
        self.restart_widget.configure(text="Restart   R")

    # ---------------------------------------------------------------- output
    def text_of(self, name: str) -> str:
        """What a label shows now: running, true, cards, move, reason, status or history."""
        return str(self.labels[name].cget("text"))

    def show(self, state: OverlayState) -> None:
        running, true, cards = stats(state)
        self.labels["running"].configure(text=running)
        self.labels["true"].configure(text=true, fg="#73e68a" if true.startswith("+") else
                                      "#ff7373" if true.startswith("-") else TEXT)
        self.labels["cards"].configure(text=cards)
        words, colour, reason = move_bar(state)
        self.labels["move"].configure(text=words, bg=COLOURS[colour])
        self.labels["reason"].configure(text=reason)
        for w in self.cards.winfo_children():
            w.destroy()
        for r, (name, ranks, total) in enumerate(card_rows(state)):
            self.tk.Label(self.cards, text=name, bg=BG, fg=DIM, font=("Helvetica", 12, "bold"), width=7,
                          anchor="w").grid(row=r, column=0, sticky="w")
            line = "  ".join(ranks) + (f"   = {total}" if total else "")
            self.tk.Label(self.cards, text=line, bg=BG, fg=TEXT, font=("Helvetica", 16, "bold"),
                          anchor="w").grid(row=r, column=1, sticky="w")
        self.labels["status"].configure(text=status_line(state))
        if tuple(state.buttons) != tuple(self.buttons):
            self._rebuild_buttons(list(state.buttons))
        self._history = history_lines(state)
        self.labels["history"].configure(text="\n".join(self._history) if self.history_on else "")

    def _rebuild_buttons(self, buttons: list[Button]) -> None:
        for w in self.button_widgets:
            w.destroy()
        self.buttons, self.button_widgets = buttons, []
        seat_row = bool(buttons) and all(b.action == "seat" for b in buttons)
        for i, b in enumerate(buttons):
            text = b.key if seat_row else f"{b.label}   {b.key}"
            w = self.tk.Button(self.button_frame, text=text, command=lambda b=b: self.on_choice(b),
                               bg=COLOURS.get(b.action, COLOURS["none"]), fg=TEXT,
                               font=("Helvetica", 14, "bold" if b.recommended else "normal"),
                               relief="solid" if b.recommended else "raised", bd=3 if b.recommended else 1)
            if seat_row:
                w.grid(row=0, column=i, padx=2, sticky="we")
            else:
                w.grid(row=i, column=0, pady=2, sticky="we")
            self.button_widgets.append(w)
        self.button_frame.columnconfigure(0, weight=1)

    def show_vision(self, png: bytes) -> None:
        self._vision_image = self.tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))
        self.vision_label.configure(image=self._vision_image)

    # ------------------------------------------------- from the frame loop's thread
    def show_soon(self, state: OverlayState) -> None:
        self._queue.put(("show", state))

    def show_vision_soon(self, stage, bubbles) -> None:
        self._queue.put(("vision", vision_png(stage, bubbles)))

    def move_soon(self, frames) -> None:
        """The window stays where the player put it; only the overlay follows the table."""

    def capture_rects(self) -> list:
        return []

    def pump(self) -> None:
        """Do the work other threads queued (Tk may only be used from its own thread)."""
        while True:
            try:
                kind, value = self._queue.get_nowait()
            except queue.Empty:
                return
            if kind == "show":
                self.show(value)
            elif kind == "vision" and self.vision_on:
                self.show_vision(value)

    def _tick(self) -> None:
        self.pump()
        if not self._quit:
            self.root.after(50, self._tick)

    # ---------------------------------------------------------------- running
    def run(self) -> None:
        """Run the window until it is closed or Ctrl+C is pressed."""
        import signal
        signal.signal(signal.SIGINT, lambda *_: self.quit())
        self.root.mainloop()

    def quit(self) -> None:
        self._quit = True
        self.root.quit()

    def close(self) -> None:
        self._quit = True
        self.root.destroy()
