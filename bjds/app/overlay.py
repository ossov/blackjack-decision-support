"""The overlay on top of the table (macOS, AppKit through PyObjC).

Two borderless windows that float above the browser, in the top corners of the table:
- the information card: the count as big numbers, the move in its own colour (the simulator's
  button colours), the reason, your cards and the dealer's as small cards (rank only: Recognition
  reads totals, so the suit is never known) and "You chose: ...". Clicks pass through it.
- the button panel, the only part that takes clicks: one coloured button per allowed choice,
  the advised one outlined. Once it has been clicked, the keys work too (H S D P, Y N, 1-5).
  Under them, always there: the Vision (V) and History (L) toggles and Restart (R), which
  resets the count and decks (in the simulator, a new shoe) after a second press. Under those,
  the history (on at first): your latest choices and what Voice heard, newest first.
- the vision layer (off at first): the live computer vision drawn right on the table, a box round
  each bubble Recognition read, in its colour, with what it read. Clicks pass through it.
All are excluded from screen capture (sharing type "none"), so Recognition never reads them.
Call `show` and `move_to` on the main thread; from another thread use `show_soon`/`move_soon`.
"""
from __future__ import annotations

import time
from typing import Callable

import objc
import Quartz
from AppKit import (NSApplication, NSAttributedString, NSBackingStoreBuffered, NSButton, NSColor, NSFont,
                    NSFontAttributeName, NSForegroundColorAttributeName, NSMakeRect, NSPanel, NSScreen,
                    NSStatusWindowLevel, NSTextAlignmentCenter, NSTextField, NSView, NSWindow,
                    NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
                    NSWindowSharingNone, NSWindowSharingReadOnly, NSWindowStyleMaskBorderless, NSWindowStyleMaskNonactivatingPanel)
from Foundation import NSDate, NSDefaultRunLoopMode, NSObject
from PyObjCTools import AppHelper

from .controls import Button, button_for_key
from .placement import OverlayFrames, Rect
from .session import OverlayState
from .vision import COLOURS as BOX_COLOURS, VisionBox

# the simulator's own button colours, so the advice looks like the button to press
COLOURS = {
    "hit": (0.16, 0.62, 0.27), "stand": (0.78, 0.16, 0.16), "double": (0.85, 0.51, 0.17),
    "split": (0.16, 0.44, 0.84), "bet": (0.72, 0.53, 0.04), "yes": (0.16, 0.62, 0.27),
    "no": (0.78, 0.16, 0.16), "seat": (0.30, 0.42, 0.60), "none": (0.25, 0.25, 0.28),
}
BAR = {"yes": "TAKE INSURANCE", "no": "NO INSURANCE"}     # the big bar for a model sentence
CARD_W = 300           # information card width (points)
PANEL_W = 300          # button panel width (room for the history lines)
PAD = 14
BUTTON_H = 46
TOGGLE_H = 30
GAP = 8
HISTORY_LINES = 6                    # the latest choices shown in the panel
ROW_H, ROW_GAP = 32, 5             # one row of small cards
TILE_W, TILE_H, TILE_GAP = 28, 32, 4
NAME_W, TOTAL_W = 58, 78
TOGGLES = (("vision", "Vision", "V"), ("history", "History", "L"))
BOLD, HEAVY, REGULAR = 0.4, 0.56, 0.0


def _cg(rgb, alpha=1.0):
    return Quartz.CGColorCreateGenericRGB(rgb[0], rgb[1], rgb[2], alpha)


def _ns(rgb, alpha=1.0):
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(rgb[0], rgb[1], rgb[2], alpha)


def _cocoa_rect(r: Rect, screen_height: float):
    """Top-left screen points (like the capture area) -> Cocoa's bottom-left frame."""
    return NSMakeRect(r.left, screen_height - r.top - r.height, r.width, r.height)


def _style(window, ignores_mouse: bool, capturable: bool = False) -> None:
    window.setOpaque_(False)
    window.setBackgroundColor_(NSColor.clearColor())
    window.setHasShadow_(not capturable)          # a shadow would reach past the area masked from Recognition
    window.setLevel_(NSStatusWindowLevel)
    window.setSharingType_(NSWindowSharingReadOnly if capturable else NSWindowSharingNone)   # --visible only
    window.setIgnoresMouseEvents_(ignores_mouse)
    window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces
                                  | NSWindowCollectionBehaviorFullScreenAuxiliary)
    window.setReleasedWhenClosed_(False)


def _layer_view(rgb, alpha, radius) -> NSView:
    view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10))
    view.setWantsLayer_(True)
    view.layer().setBackgroundColor_(_cg(rgb, alpha))
    view.layer().setCornerRadius_(radius)
    return view


def _label(size: float, weight: float = REGULAR, colour=(1, 1, 1), alpha=1.0, mono=False, centre=False):
    field = NSTextField.labelWithString_("")
    font = (NSFont.monospacedDigitSystemFontOfSize_weight_ if mono else NSFont.systemFontOfSize_weight_)(size, weight)
    field.setFont_(font)
    field.setTextColor_(_ns(colour, alpha))
    if centre:
        field.setAlignment_(NSTextAlignmentCenter)
    field.setMaximumNumberOfLines_(0)
    field.cell().setWraps_(True)
    return field


def _height(field, width: float) -> float:
    if not field.stringValue():
        return 0.0
    return field.cell().cellSizeForBounds_(NSMakeRect(0, 0, width, 2000)).height


def run_events(until: Callable[[], bool] = lambda: False, timeout: float | None = None,
               poll: float = 0.25) -> None:
    """Run the App's event loop: hand every mouse click and key press to the overlay windows, and
    run the work other threads queued with AppHelper.callAfter. Returns when until() is true or the
    timeout passes; it wakes at least every poll seconds, so Ctrl+C stops it promptly.
    (AppHelper.runConsoleEventLoop never hands clicks or keys to windows, so the buttons did nothing.)"""
    app = NSApplication.sharedApplication()
    if not app.isRunning():
        app.finishLaunching()
    end = None if timeout is None else time.monotonic() + timeout
    while not until() and (end is None or time.monotonic() < end):
        event = app.nextEventMatchingMask_untilDate_inMode_dequeue_(
            0xFFFFFFFFFFFFFFFF, NSDate.dateWithTimeIntervalSinceNow_(poll), NSDefaultRunLoopMode, True)
        if event is not None:
            app.sendEvent_(event)
        app.updateWindows()


class _KeyPanel(NSPanel):
    """A borderless panel that can still take key presses once clicked."""

    def canBecomeKeyWindow(self):
        return True

    def keyDown_(self, event):
        handler = getattr(self, "on_key", None)
        if handler is not None:
            handler(event.charactersIgnoringModifiers())


class _Target(NSObject):
    def initWithHandler_(self, handler):
        self = objc.super(_Target, self).init()
        if self is not None:
            self.handler = handler
        return self

    def pressed_(self, sender):
        self.handler(sender.tag())


class Overlay:
    STATS = ("Running", "True", "Cards")

    def __init__(self, frames: OverlayFrames, on_choice: Callable[[Button], None],
                 screen_height: float | None = None, on_restart: Callable[[], None] | None = None,
                 visible: bool = False):
        """visible: screenshots and recordings see the card and the button panel (the App then masks
        them out of what Recognition reads); the vision boxes are never captured."""
        NSApplication.sharedApplication()
        self.frames = frames
        self.on_choice = on_choice
        self.screen_height = screen_height or NSScreen.screens()[0].frame().size.height
        self.buttons: list[Button] = []
        self.button_views: list = []
        self._move = "none"
        self._recommended: str | None = None

        # ---- the information card
        self.hud = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, CARD_W, 200), NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
        self.visible = visible
        self._rects: dict[str, Rect] = {}
        _style(self.hud, ignores_mouse=True, capturable=visible)
        self.card = _layer_view((0.06, 0.07, 0.09), 0.88, 14)
        self.hud.setContentView_(self.card)
        self.stat_names, self.stat_values = {}, {}
        for name in self.STATS:
            self.stat_names[name] = _label(11, BOLD, alpha=0.55, centre=True)
            self.stat_names[name].setStringValue_(name.upper())
            self.stat_values[name] = _label(30, HEAVY, mono=True, centre=True)
            self.card.addSubview_(self.stat_names[name])
            self.card.addSubview_(self.stat_values[name])
        self.pill = _layer_view(COLOURS["none"], 1.0, 10)
        self.move_label = _label(26, HEAVY, centre=True)
        self.pill.addSubview_(self.move_label)
        self.card.addSubview_(self.pill)
        self.card_box = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10))
        self.card.addSubview_(self.card_box)
        self.card_tiles: list = []
        self._card_rows: list = []
        self._placed = None
        self.reason = _label(14, REGULAR, alpha=0.85)
        self.cards = _label(14, BOLD, alpha=0.95)
        self.status = _label(14, BOLD, colour=(1.0, 0.85, 0.35))
        for f in (self.reason, self.cards, self.status):
            self.card.addSubview_(f)

        # ---- the button panel
        self.panel = _KeyPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, PANEL_W, 100), NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered, False)
        _style(self.panel, ignores_mouse=False, capturable=visible)
        self.panel.setFloatingPanel_(True)
        self.panel.setBecomesKeyOnlyIfNeeded_(False)
        self.panel.on_key = self.key
        self.target = _Target.alloc().initWithHandler_(self._pressed)
        self.panel_view = _layer_view((0.06, 0.07, 0.09), 0.88, 14)
        self.panel.setContentView_(self.panel_view)
        self.toggle_target = _Target.alloc().initWithHandler_(lambda i: self.toggle(TOGGLES[i][0]))
        self.toggle_views: list = []
        self.on_restart = on_restart
        self.restart_target = _Target.alloc().initWithHandler_(lambda _: self.restart_pressed())
        self.restart_view = None
        self._restart_armed = False

        # ---- the history, inside the button panel
        self.history_view = _label(11.5, REGULAR, alpha=0.85)
        self.history_view.setFont_(NSFont.monospacedDigitSystemFontOfSize_weight_(11.5, REGULAR))
        self.history_view.cell().setWraps_(False)
        self.history_view.cell().setLineBreakMode_(4)        # cut a long line at the end
        self.panel_view.addSubview_(self.history_view)
        self._history: tuple[str, ...] = ()
        self.history_on = True
        self._set_history_text()

        # ---- the vision layer: a see-through window over the table, clicks pass through
        self.vision = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 10, 10), NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
        _style(self.vision, ignores_mouse=True)
        self.vision.setHasShadow_(False)
        self.vision.setContentView_(NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10)))
        self.vision_on = False
        self._boxes: list[VisionBox] = []
        self._place_vision()

        self._layout_card()
        self._rebuild_buttons([])
        self.hud.orderFrontRegardless()

    # ------------------------------------------------------------------ input
    def _pressed(self, index: int) -> None:
        if 0 <= index < len(self.buttons):
            self.on_choice(self.buttons[index])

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

    def restart_pressed(self) -> None:
        """The first press asks for a second one within 3 seconds; the second restarts."""
        if not self._restart_armed:
            self._restart_armed = True
            self._set_restart_title()
            AppHelper.callLater(3.0, self._disarm_restart)
            return
        self._disarm_restart()
        if self.on_restart is not None:
            self.on_restart()

    def _disarm_restart(self) -> None:
        self._restart_armed = False
        self._set_restart_title()

    def _set_restart_title(self) -> None:
        title = "Press R again to restart" if self._restart_armed else "Restart   R"
        self.restart_view.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(
            title, {NSFontAttributeName: NSFont.systemFontOfSize_weight_(13, BOLD),
                    NSForegroundColorAttributeName: _ns((1, 1, 1), 1.0 if self._restart_armed else 0.75)}))
        self.restart_view.layer().setBackgroundColor_(
            _cg((0.78, 0.16, 0.16) if self._restart_armed else (0.18, 0.19, 0.22)))

    def toggle(self, name: str) -> None:
        on = not getattr(self, f"{name}_on")
        setattr(self, f"{name}_on", on)
        if name == "vision":
            self.vision.orderFrontRegardless() if on else self.vision.orderOut_(None)
            if not on:
                self.show_boxes([])
        self._rebuild_buttons(self.buttons)

    # ----------------------------------------------------------- inspection
    def capture_rects(self) -> list[Rect]:
        """Where the card and the button panel are now (screen points, top-left), for masking them
        out of the capture with --visible. Kept as plain values, so the frame loop can read them."""
        return [r for r in (self._rects.get("hud"), self._rects.get("panel")) if r is not None]

    def box_labels(self) -> list[str]:
        return [b.label for b in self._boxes]

    def history_text(self) -> str:
        return str(self.history_view.stringValue())

    def card_rows(self) -> list:
        """(name, ranks, total) per row, as shown: your hand(s) then the dealer."""
        return [(name, list(ranks), total) for name, ranks, total in self._card_rows]

    def stat(self, name: str) -> str:
        return str(self.stat_values[name].stringValue())

    def move_text(self) -> str:
        return str(self.move_label.stringValue())

    def move_colour(self) -> str:
        return self._move

    def recommended_action(self) -> str | None:
        return self._recommended

    def hud_text(self) -> str:
        parts = [f"{n} {self.stat(n)}" for n in self.STATS]
        rows = [f"{n} {', '.join(r)}" + (f" = {t}" if t else "") for n, r, t in self._card_rows]
        parts += [self.move_text(), str(self.reason.stringValue()), *rows, str(self.cards.stringValue()),
                  str(self.status.stringValue())]
        return "\n".join(p for p in parts if p)

    # ----------------------------------------------------------------- output
    def show(self, state: OverlayState) -> None:
        tc = state.true_count
        self.stat_values["Running"].setStringValue_(f"{state.running_count:+d}")
        self.stat_values["True"].setStringValue_(tc)
        self.stat_values["True"].setTextColor_(_ns((0.45, 0.9, 0.5) if tc.startswith("+") else
                                                   (1.0, 0.45, 0.45) if tc.startswith("-") else (1, 1, 1)))
        self.stat_values["Cards"].setStringValue_(str(state.cards_played))
        advice = state.advice
        if advice is None:
            self._move = "none"
            self.move_label.setStringValue_("WAIT" if state.stage in ("dealing", "dealer_turn") else "")
            self.reason.setStringValue_("")
        elif advice.source == "llm":           # the model's sentence goes below; the bar keeps the move
            self._move = advice.action if advice.action in COLOURS else "none"
            self.move_label.setStringValue_(BAR.get(advice.action, advice.action.upper()))
            self.reason.setStringValue_(advice.text)
        else:
            self._move = advice.action if advice.action in COLOURS else "none"
            head, _, rest = advice.text.partition(". ")
            self.move_label.setStringValue_(head.rstrip(".").upper())
            self.reason.setStringValue_(rest.rstrip(".").capitalize() if rest else "")
        self.pill.layer().setBackgroundColor_(_cg(COLOURS[self._move]))
        rank = lambda c: "10" if c == "T" else c          # noqa: E731
        hands = [(cards, total) for cards, total in state.player_hands if cards]
        self._card_rows = [("You" if len(hands) == 1 else f"Hand {i + 1}", [rank(c) for c in cards], total)
                           for i, (cards, total) in enumerate(hands)]
        if state.dealer_cards:
            self._card_rows.append(("Dealer", [rank(c) for c in state.dealer_cards], None))
        lines = []
        if state.uncertain:
            lines.append(f"{state.uncertain} card{'s' if state.uncertain > 1 else ''} unreadable (not counted)")
        self.cards.setStringValue_("\n".join(lines))
        status = state.message or state.choice or ""
        if state.listening and not state.message:
            status = "Listening... say your move after the beep"
        self.status.setStringValue_(status)
        self._layout_card()
        if tuple(state.buttons) != tuple(self.buttons):
            self._rebuild_buttons(list(state.buttons))
        if state.history != self._history:
            self._history = state.history
            self._set_history_text()
            self._rebuild_buttons(self.buttons)

    def _set_history_text(self) -> None:
        latest = list(reversed(self._history))[:HISTORY_LINES]
        self.history_view.setStringValue_("\n".join(latest) if latest else "History: your choices show here")

    def show_boxes(self, boxes: list[VisionBox]) -> None:
        """Draw a box round each bubble Recognition read (screen points, from vision.box_rects)."""
        self._boxes = list(boxes)
        view = self.vision.contentView()
        for v in list(view.subviews()):
            v.removeFromSuperview()
        t = self._table()
        for b in self._boxes:
            colour = BOX_COLOURS.get(b.kind, BOX_COLOURS["normal"])
            x, y = b.left - t.left, t.height - (b.top - t.top) - b.height     # Cocoa: from the bottom
            frame = NSView.alloc().initWithFrame_(NSMakeRect(x - 3, y - 3, b.width + 6, b.height + 6))
            frame.setWantsLayer_(True)
            frame.layer().setBorderWidth_(2.5)
            frame.layer().setBorderColor_(_cg(colour))
            frame.layer().setCornerRadius_(5)
            view.addSubview_(frame)
            tag = _layer_view((0.05, 0.05, 0.06), 0.85, 4)
            text = _label(11, HEAVY, colour=colour)
            text.setStringValue_(b.label)
            w = text.cell().cellSize().width + 8
            tag.setFrame_(NSMakeRect(x - 3, y + b.height + 5, w, 16))
            text.setFrame_(NSMakeRect(4, 0, w - 4, 15))
            tag.addSubview_(text)
            view.addSubview_(tag)

    def show_boxes_soon(self, boxes: list[VisionBox]) -> None:
        AppHelper.callAfter(self.show_boxes, boxes)

    def _table(self) -> Rect:
        return self.frames.table or Rect(self.frames.hud.left, self.frames.hud.top,
                                         self.frames.buttons.right - self.frames.hud.left, self.frames.hud.height)

    def _place_vision(self) -> None:
        t = self._table()
        self.vision.setFrame_display_(_cocoa_rect(t, self.screen_height), True)
        self.vision.contentView().setFrame_(NSMakeRect(0, 0, t.width, t.height))

    def show_soon(self, state: OverlayState) -> None:
        AppHelper.callAfter(self.show, state)

    def move_to(self, frames: OverlayFrames) -> None:
        self.frames = frames
        self._place_vision()
        self._layout_card()
        self._rebuild_buttons(self.buttons)

    def move_soon(self, frames: OverlayFrames) -> None:
        AppHelper.callAfter(self.move_to, frames)

    # ----------------------------------------------------------------- layout
    def _fit_stats(self, width: float) -> None:
        """The three big numbers share one font size: the largest (up to 30 pt) at which every one fits
        its box, so "-12.37" is never cut to "-12.3"."""
        for size in range(30, 13, -1):
            font = NSFont.monospacedDigitSystemFontOfSize_weight_(size, HEAVY)
            for field in self.stat_values.values():
                field.setFont_(font)
            if all(f.cell().cellSize().width <= width for f in self.stat_values.values()):
                return

    def _layout_card(self) -> None:
        w = min(CARD_W, self.frames.hud.width)
        inner = w - 2 * PAD
        rows = []                                    # (views, height) from the top
        tile = inner / 3
        rows.append(("stats", 52))
        if self.move_text():
            rows.append(("pill", 46))
        h = _height(self.reason, inner)
        if h:
            rows.append((self.reason, h))
        if self._card_rows:
            n = len(self._card_rows)
            rows.append(("cards", n * ROW_H + (n - 1) * ROW_GAP))
        for f in (self.cards, self.status):
            h = _height(f, inner)
            if h:
                rows.append((f, h))
        height = PAD + sum(h for _, h in rows) + GAP * (len(rows) - 1) + PAD
        self._rects["hud"] = Rect(self.frames.hud.left, self.frames.hud.top, w, height)
        self.hud.setFrame_display_(_cocoa_rect(self._rects["hud"], self.screen_height), True)
        self.card.setFrame_(NSMakeRect(0, 0, w, height))
        y = height - PAD                              # Cocoa: y grows upwards
        self.pill.setHidden_(not self.move_text())
        for row, h in rows:
            y -= h
            if row == "stats":
                self._fit_stats(tile)
                for i, name in enumerate(self.STATS):
                    self.stat_names[name].setFrame_(NSMakeRect(PAD + i * tile, y + 36, tile, 16))
                    self.stat_values[name].setFrame_(NSMakeRect(PAD + i * tile, y, tile, 38))
            elif row == "pill":
                self.pill.setFrame_(NSMakeRect(PAD, y, inner, h))
                self.move_label.setFrame_(NSMakeRect(0, 6, inner, h - 12))
            elif row == "cards":
                self.card_box.setFrame_(NSMakeRect(PAD, y, inner, h))
                self._place_cards(inner, h)
            else:
                row.setFrame_(NSMakeRect(PAD, y, inner, h))
            y -= GAP
        for f in (self.reason, self.cards, self.status):
            f.setHidden_(not f.stringValue())
        self.card_box.setHidden_(not self._card_rows)

    def _place_cards(self, width: float, height: float) -> None:
        """One row per hand: its name, a small card per rank, and the total."""
        key = (tuple((n, tuple(r), t) for n, r, t in self._card_rows), width)
        if key == self._placed:
            return
        self._placed = key
        for v in list(self.card_box.subviews()):
            v.removeFromSuperview()
        self.card_tiles = []
        room = width - NAME_W - TOTAL_W
        for i, (name, ranks, total) in enumerate(self._card_rows):
            y = height - (i + 1) * ROW_H - i * ROW_GAP
            label = _label(13, BOLD, alpha=0.6)
            label.setStringValue_(name)
            label.setFrame_(NSMakeRect(0, y + (ROW_H - 18) / 2, NAME_W, 18))
            self.card_box.addSubview_(label)
            step = min(TILE_W + TILE_GAP, room / max(1, len(ranks)))
            w = max(12.0, min(TILE_W, step - 2))
            for j, r in enumerate(ranks):
                tile = _layer_view((0.97, 0.97, 0.95), 1.0, 4)
                tile.setFrame_(NSMakeRect(NAME_W + j * step, y + (ROW_H - TILE_H) / 2, w, TILE_H))
                text = _label(16 if w >= 22 else 12, HEAVY, colour=(0.1, 0.1, 0.12), mono=True, centre=True)
                text.setStringValue_(r)
                text.setFrame_(NSMakeRect(-8, (TILE_H - 20) / 2, w + 16, 20))      # wider than the tile: "10" never clipped
                tile.addSubview_(text)
                self.card_box.addSubview_(tile)
                self.card_tiles.append(tile)
            if total:
                value = _label(17, HEAVY, mono=True)
                value.setStringValue_(f"= {total}")
                value.setAlignment_(2)                   # right
                value.setFrame_(NSMakeRect(width - TOTAL_W, y + (ROW_H - 23) / 2, TOTAL_W, 23))
                self.card_box.addSubview_(value)

    def _rebuild_buttons(self, buttons: list[Button]) -> None:
        for v in self.button_views:
            v.removeFromSuperview()
        self.buttons, self.button_views = buttons, []
        for v in self.toggle_views:
            v.removeFromSuperview()
        self.toggle_views = []
        self._recommended = next((b.action for b in buttons if b.recommended), None)
        r = self.frames.buttons
        w = min(PANEL_W, r.width)
        if self.restart_view is not None:
            self.restart_view.removeFromSuperview()
        history_h = _height(self.history_view, w - 2 * PAD) if self.history_on else 0
        extra = history_h + GAP if history_h else 0
        seat_row = bool(buttons) and all(b.action == "seat" for b in buttons)    # 1-7 side by side
        rows = 1 if seat_row else len(buttons)
        height = PAD + rows * (BUTTON_H + GAP) + 2 * TOGGLE_H + GAP + PAD + extra
        seat_w = (w - 2 * PAD - (len(buttons) - 1) * 6) / max(1, len(buttons))
        self._rects["panel"] = Rect(r.left + r.width - w, r.top, w, height)
        self.panel.setFrame_display_(_cocoa_rect(self._rects["panel"], self.screen_height), True)
        self.panel_view.setFrame_(NSMakeRect(0, 0, w, height))
        for i, b in enumerate(buttons):
            title = b.key if seat_row else f"{b.label}   {b.key}"
            view = NSButton.buttonWithTitle_target_action_(title, self.target, "pressed:")
            view.setTag_(i)
            view.setBordered_(False)
            if seat_row:
                view.setFrame_(NSMakeRect(PAD + i * (seat_w + 6), height - PAD - BUTTON_H, seat_w, BUTTON_H))
            else:
                y = height - PAD - (i + 1) * BUTTON_H - i * GAP
                view.setFrame_(NSMakeRect(PAD, y, w - 2 * PAD, BUTTON_H))
            view.setWantsLayer_(True)
            colour = COLOURS.get(b.action, COLOURS["none"])
            view.layer().setBackgroundColor_(_cg(colour, 1.0 if b.recommended else 0.55))
            view.layer().setCornerRadius_(10)
            if b.recommended:
                view.layer().setBorderWidth_(3)
                view.layer().setBorderColor_(_cg((1, 1, 1)))
            font = NSFont.systemFontOfSize_weight_(18 if b.recommended else 16, HEAVY if b.recommended else BOLD)
            view.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(
                title, {NSFontAttributeName: font,
                                        NSForegroundColorAttributeName: _ns((1, 1, 1), 1.0 if b.recommended else 0.8)}))
            self.panel_view.addSubview_(view)
            self.button_views.append(view)
        half = (w - 2 * PAD - GAP) / 2
        for i, (name, label, key) in enumerate(TOGGLES):
            on = getattr(self, f"{name}_on")
            view = NSButton.buttonWithTitle_target_action_(f"{label}   {key}", self.toggle_target, "pressed:")
            view.setTag_(i)
            view.setBordered_(False)
            view.setFrame_(NSMakeRect(PAD + i * (half + GAP), PAD + extra + TOGGLE_H + GAP, half, TOGGLE_H))
            view.setWantsLayer_(True)
            view.layer().setBackgroundColor_(_cg((0.35, 0.37, 0.42) if on else (0.18, 0.19, 0.22)))
            view.layer().setCornerRadius_(8)
            view.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(
                f"{label}   {key}", {NSFontAttributeName: NSFont.systemFontOfSize_weight_(13, BOLD),
                                     NSForegroundColorAttributeName: _ns((1, 1, 1), 1.0 if on else 0.6)}))
            self.panel_view.addSubview_(view)
            self.toggle_views.append(view)
        self.restart_view = NSButton.buttonWithTitle_target_action_("Restart   R", self.restart_target, "pressed:")
        self.restart_view.setBordered_(False)
        self.restart_view.setFrame_(NSMakeRect(PAD, PAD + extra, w - 2 * PAD, TOGGLE_H))
        self.restart_view.setWantsLayer_(True)
        self.restart_view.layer().setCornerRadius_(8)
        self._set_restart_title()
        self.panel_view.addSubview_(self.restart_view)
        self.history_view.setHidden_(not history_h)
        self.history_view.setFrame_(NSMakeRect(PAD, PAD, w - 2 * PAD, history_h))
        self.panel.orderFrontRegardless()

    def close(self) -> None:
        for window in (self.hud, self.panel, self.vision):
            window.close()
