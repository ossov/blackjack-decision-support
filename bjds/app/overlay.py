"""The overlay on top of the table (macOS, AppKit through PyObjC).

Two borderless windows that float above the browser:
- the information panel (count, bankroll, cards read, advice, "You chose: ..."), which lets
  every click pass through to the table underneath;
- the button panel, the only part that takes clicks: the backup decision buttons, with the
  same keys (H S D P, Y N, 1-5 for bets) once the panel has been clicked.
Both are excluded from screen capture (sharing type "none"), so Recognition never reads them.
Call `show` on the main thread; from another thread use `show_soon`.
"""
from __future__ import annotations

from typing import Callable

import objc
from AppKit import (NSApplication, NSBackingStoreBuffered, NSBox, NSBoxCustom, NSButton, NSNoTitle, NSColor, NSFont, NSMakeRect, NSPanel,
                    NSStatusWindowLevel, NSTextField, NSView, NSWindow, NSWindowCollectionBehaviorCanJoinAllSpaces,
                    NSWindowCollectionBehaviorFullScreenAuxiliary, NSWindowSharingNone,
                    NSWindowStyleMaskBorderless, NSWindowStyleMaskNonactivatingPanel)
from Foundation import NSObject
from PyObjCTools import AppHelper

from .controls import Button, button_for_key
from .placement import OverlayFrames, Rect
from .session import OverlayState, hud_lines

PAD = 12
BUTTON_H = 34
FONT_SIZE = 15


def _cocoa_rect(r: Rect, screen_height: float):
    """Top-left screen points (like the capture area) -> Cocoa's bottom-left frame."""
    return NSMakeRect(r.left, screen_height - r.top - r.height, r.width, r.height)


def _style(window, ignores_mouse: bool) -> None:
    window.setOpaque_(False)
    window.setBackgroundColor_(NSColor.clearColor())
    window.setHasShadow_(False)
    window.setLevel_(NSStatusWindowLevel)
    window.setSharingType_(NSWindowSharingNone)            # never in a screen capture
    window.setIgnoresMouseEvents_(ignores_mouse)
    window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces
                                  | NSWindowCollectionBehaviorFullScreenAuxiliary)
    window.setReleasedWhenClosed_(False)


def _backdrop(width: float, height: float) -> NSBox:
    """A dark, slightly see-through rounded panel."""
    box = NSBox.alloc().initWithFrame_(NSMakeRect(0, 0, width, height))
    box.setBoxType_(NSBoxCustom)
    box.setTitlePosition_(NSNoTitle)
    box.setBorderWidth_(0)
    box.setCornerRadius_(10)
    box.setFillColor_(NSColor.colorWithCalibratedWhite_alpha_(0.08, 0.82))
    box.setContentViewMargins_((0, 0))
    return box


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
    def __init__(self, frames: OverlayFrames, on_choice: Callable[[Button], None],
                 screen_height: float | None = None):
        NSApplication.sharedApplication()
        self.frames = frames
        self.on_choice = on_choice
        self.screen_height = screen_height or AppKit_main_height()
        self.buttons: list[Button] = []
        self.button_views: list = []

        self.hud = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            _cocoa_rect(frames.hud, self.screen_height), NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
        _style(self.hud, ignores_mouse=True)
        w, h = frames.hud.width, frames.hud.height
        self.hud_view = _backdrop(w, h)
        self.label = NSTextField.labelWithString_("")
        self.label.setFrame_(NSMakeRect(PAD, PAD, w - 2 * PAD, h - 2 * PAD))
        self.label.setTextColor_(NSColor.whiteColor())
        self.label.setFont_(NSFont.monospacedSystemFontOfSize_weight_(FONT_SIZE, 0.0))
        self.label.setMaximumNumberOfLines_(0)
        self.label.cell().setWraps_(True)
        self.hud_view.contentView().addSubview_(self.label)
        self.hud.setContentView_(self.hud_view)

        self.panel = _KeyPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            _cocoa_rect(frames.buttons, self.screen_height),
            NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel, NSBackingStoreBuffered, False)
        _style(self.panel, ignores_mouse=False)
        self.panel.setFloatingPanel_(True)
        self.panel.setBecomesKeyOnlyIfNeeded_(False)
        self.panel.on_key = self.key
        self.target = _Target.alloc().initWithHandler_(self._pressed)
        self.panel.setContentView_(NSView.alloc().initWithFrame_(NSMakeRect(0, 0, frames.buttons.width,
                                                                           frames.buttons.height)))
        self.hud.orderFrontRegardless()
        self.panel.orderFrontRegardless()

    # ------------------------------------------------------------------ input
    def _pressed(self, index: int) -> None:
        if 0 <= index < len(self.buttons):
            self.on_choice(self.buttons[index])

    def key(self, chars: str) -> None:
        button = button_for_key(chars[:1], self.buttons) if chars else None
        if button is not None:
            self.on_choice(button)

    # ----------------------------------------------------------------- output
    def hud_text(self) -> str:
        return str(self.label.stringValue())

    def show(self, state: OverlayState) -> None:
        lines = hud_lines(state)
        if state.listening:
            lines.append("Listening... say your move after the beep")
        self.label.setStringValue_("\n".join(lines))
        if tuple(state.buttons) != tuple(self.buttons):
            self._rebuild_buttons(list(state.buttons))

    def show_soon(self, state: OverlayState) -> None:
        AppHelper.callAfter(self.show, state)

    def _rebuild_buttons(self, buttons: list[Button]) -> None:
        content = self.panel.contentView()
        for v in self.button_views:
            v.removeFromSuperview()
        self.buttons, self.button_views = buttons, []
        r = self.frames.buttons
        if not buttons:
            self.panel.orderOut_(None)
            return
        height = PAD + len(buttons) * (BUTTON_H + 6)
        frame = Rect(r.left, r.top, r.width, min(r.height, height + PAD))
        self.panel.setFrame_display_(_cocoa_rect(frame, self.screen_height), True)
        content.setFrame_(NSMakeRect(0, 0, frame.width, frame.height))
        backdrop = _backdrop(frame.width, frame.height)
        for v in list(content.subviews()):
            v.removeFromSuperview()
        content.addSubview_(backdrop)
        for i, b in enumerate(buttons):
            y = frame.height - PAD - (i + 1) * (BUTTON_H + 6) + 6
            view = NSButton.buttonWithTitle_target_action_(
                f"{'▶ ' if b.recommended else ''}{b.label} ({b.key})", self.target, "pressed:")
            view.setTag_(i)
            view.setFrame_(NSMakeRect(PAD, y, frame.width - 2 * PAD, BUTTON_H))
            view.setFont_(NSFont.boldSystemFontOfSize_(FONT_SIZE) if b.recommended else NSFont.systemFontOfSize_(FONT_SIZE))
            if b.recommended:
                view.setBezelColor_(NSColor.systemGreenColor())
            content.addSubview_(view)
            self.button_views.append(view)
        self.panel.orderFrontRegardless()

    def close(self) -> None:
        self.hud.close()
        self.panel.close()


def AppKit_main_height() -> float:
    from AppKit import NSScreen
    return NSScreen.screens()[0].frame().size.height
