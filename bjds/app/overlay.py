"""The overlay on top of the table (macOS, AppKit through PyObjC).

Two borderless windows that float above the browser, in the top corners of the table:
- the information card: the count as big numbers, the move in its own colour (the simulator's
  button colours), the reason, the cards read and "You chose: ...". Clicks pass through it.
- the button panel, the only part that takes clicks: one coloured button per allowed choice,
  the advised one outlined. Once it has been clicked, the keys work too (H S D P, Y N, 1-5).
Both are excluded from screen capture (sharing type "none"), so Recognition never reads them.
Call `show` and `move_to` on the main thread; from another thread use `show_soon`/`move_soon`.
"""
from __future__ import annotations

from typing import Callable

import objc
import Quartz
from AppKit import (NSApplication, NSAttributedString, NSBackingStoreBuffered, NSButton, NSColor, NSFont,
                    NSFontAttributeName, NSForegroundColorAttributeName, NSMakeRect, NSPanel, NSScreen,
                    NSStatusWindowLevel, NSTextAlignmentCenter, NSTextField, NSView, NSWindow,
                    NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
                    NSWindowSharingNone, NSWindowStyleMaskBorderless, NSWindowStyleMaskNonactivatingPanel)
from Foundation import NSObject
from PyObjCTools import AppHelper

from .controls import Button, button_for_key
from .placement import OverlayFrames, Rect
from .session import OverlayState

# the simulator's own button colours, so the advice looks like the button to press
COLOURS = {
    "hit": (0.16, 0.62, 0.27), "stand": (0.78, 0.16, 0.16), "double": (0.85, 0.51, 0.17),
    "split": (0.16, 0.44, 0.84), "bet": (0.72, 0.53, 0.04), "yes": (0.16, 0.62, 0.27),
    "no": (0.78, 0.16, 0.16), "none": (0.25, 0.25, 0.28),
}
CARD_W = 300           # information card width (points)
PANEL_W = 230          # button panel width
PAD = 14
BUTTON_H = 46
GAP = 8
BOLD, HEAVY, REGULAR = 0.4, 0.56, 0.0


def _cg(rgb, alpha=1.0):
    return Quartz.CGColorCreateGenericRGB(rgb[0], rgb[1], rgb[2], alpha)


def _ns(rgb, alpha=1.0):
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(rgb[0], rgb[1], rgb[2], alpha)


def _cocoa_rect(r: Rect, screen_height: float):
    """Top-left screen points (like the capture area) -> Cocoa's bottom-left frame."""
    return NSMakeRect(r.left, screen_height - r.top - r.height, r.width, r.height)


def _style(window, ignores_mouse: bool) -> None:
    window.setOpaque_(False)
    window.setBackgroundColor_(NSColor.clearColor())
    window.setHasShadow_(True)
    window.setLevel_(NSStatusWindowLevel)
    window.setSharingType_(NSWindowSharingNone)            # never in a screen capture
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
    STATS = ("Running", "True", "Decks")

    def __init__(self, frames: OverlayFrames, on_choice: Callable[[Button], None],
                 screen_height: float | None = None):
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
        _style(self.hud, ignores_mouse=True)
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
        self.reason = _label(14, REGULAR, alpha=0.85)
        self.cards = _label(14, BOLD, alpha=0.95)
        self.status = _label(14, BOLD, colour=(1.0, 0.85, 0.35))
        for f in (self.reason, self.cards, self.status):
            self.card.addSubview_(f)

        # ---- the button panel
        self.panel = _KeyPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, PANEL_W, 100), NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered, False)
        _style(self.panel, ignores_mouse=False)
        self.panel.setFloatingPanel_(True)
        self.panel.setBecomesKeyOnlyIfNeeded_(False)
        self.panel.on_key = self.key
        self.target = _Target.alloc().initWithHandler_(self._pressed)
        self.panel_view = _layer_view((0.06, 0.07, 0.09), 0.88, 14)
        self.panel.setContentView_(self.panel_view)
        self._layout_card()
        self.hud.orderFrontRegardless()

    # ------------------------------------------------------------------ input
    def _pressed(self, index: int) -> None:
        if 0 <= index < len(self.buttons):
            self.on_choice(self.buttons[index])

    def key(self, chars: str) -> None:
        button = button_for_key(chars[:1], self.buttons) if chars else None
        if button is not None:
            self.on_choice(button)

    # ----------------------------------------------------------- inspection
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
        parts += [self.move_text(), str(self.reason.stringValue()), str(self.cards.stringValue()),
                  str(self.status.stringValue())]
        return "\n".join(p for p in parts if p)

    # ----------------------------------------------------------------- output
    def show(self, state: OverlayState) -> None:
        tc = state.true_count
        self.stat_values["Running"].setStringValue_(f"{state.running_count:+d}")
        self.stat_values["True"].setStringValue_(tc)
        self.stat_values["True"].setTextColor_(_ns((0.45, 0.9, 0.5) if tc.startswith("+") else
                                                   (1.0, 0.45, 0.45) if tc.startswith("-") else (1, 1, 1)))
        self.stat_values["Decks"].setStringValue_(f"{state.decks_left:g}")
        advice = state.advice
        if advice is None:
            self._move = "none"
            self.move_label.setStringValue_("WAIT" if state.stage in ("dealing", "dealer_turn") else "")
            self.reason.setStringValue_("")
        else:
            self._move = advice.action if advice.action in COLOURS else "none"
            head, _, rest = advice.text.partition(". ")
            self.move_label.setStringValue_(head.rstrip(".").upper())
            self.reason.setStringValue_(rest.rstrip(".").capitalize() if rest else "")
        self.pill.layer().setBackgroundColor_(_cg(COLOURS[self._move]))
        hands = [f"You  {' '.join('10' if c == 'T' else c for c in cards)}" + (f"  = {total}" if total else "")
                 for cards, total in state.player_hands if cards]
        dealer = " ".join("10" if c == "T" else c for c in state.dealer_cards)
        lines = hands + ([f"Dealer  {dealer}"] if dealer else [])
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

    def show_soon(self, state: OverlayState) -> None:
        AppHelper.callAfter(self.show, state)

    def move_to(self, frames: OverlayFrames) -> None:
        self.frames = frames
        self._layout_card()
        self._rebuild_buttons(self.buttons)

    def move_soon(self, frames: OverlayFrames) -> None:
        AppHelper.callAfter(self.move_to, frames)

    # ----------------------------------------------------------------- layout
    def _layout_card(self) -> None:
        w = min(CARD_W, self.frames.hud.width)
        inner = w - 2 * PAD
        rows = []                                    # (views, height) from the top
        tile = inner / 3
        rows.append(("stats", 52))
        if self.move_text():
            rows.append(("pill", 46))
        for f in (self.reason, self.cards, self.status):
            h = _height(f, inner)
            if h:
                rows.append((f, h))
        height = PAD + sum(h for _, h in rows) + GAP * (len(rows) - 1) + PAD
        self.hud.setFrame_display_(_cocoa_rect(Rect(self.frames.hud.left, self.frames.hud.top, w, height),
                                               self.screen_height), True)
        self.card.setFrame_(NSMakeRect(0, 0, w, height))
        y = height - PAD                              # Cocoa: y grows upwards
        self.pill.setHidden_(not self.move_text())
        for row, h in rows:
            y -= h
            if row == "stats":
                for i, name in enumerate(self.STATS):
                    self.stat_names[name].setFrame_(NSMakeRect(PAD + i * tile, y + 36, tile, 16))
                    self.stat_values[name].setFrame_(NSMakeRect(PAD + i * tile, y, tile, 38))
            elif row == "pill":
                self.pill.setFrame_(NSMakeRect(PAD, y, inner, h))
                self.move_label.setFrame_(NSMakeRect(0, 6, inner, h - 12))
            else:
                row.setFrame_(NSMakeRect(PAD, y, inner, h))
            y -= GAP
        for f in (self.reason, self.cards, self.status):
            f.setHidden_(not f.stringValue())

    def _rebuild_buttons(self, buttons: list[Button]) -> None:
        for v in self.button_views:
            v.removeFromSuperview()
        self.buttons, self.button_views = buttons, []
        self._recommended = next((b.action for b in buttons if b.recommended), None)
        if not buttons:
            self.panel.orderOut_(None)
            return
        r = self.frames.buttons
        w = min(PANEL_W, r.width)
        height = PAD + len(buttons) * BUTTON_H + (len(buttons) - 1) * GAP + PAD
        self.panel.setFrame_display_(_cocoa_rect(Rect(r.left + r.width - w, r.top, w, height),
                                                 self.screen_height), True)
        self.panel_view.setFrame_(NSMakeRect(0, 0, w, height))
        for i, b in enumerate(buttons):
            y = height - PAD - (i + 1) * BUTTON_H - i * GAP
            view = NSButton.buttonWithTitle_target_action_(f"{b.label}   {b.key}", self.target, "pressed:")
            view.setTag_(i)
            view.setBordered_(False)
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
                f"{b.label}   {b.key}", {NSFontAttributeName: font,
                                        NSForegroundColorAttributeName: _ns((1, 1, 1), 1.0 if b.recommended else 0.8)}))
            self.panel_view.addSubview_(view)
            self.button_views.append(view)
        self.panel.orderFrontRegardless()

    def close(self) -> None:
        self.hud.close()
        self.panel.close()
