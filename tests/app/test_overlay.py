"""The overlay windows (macOS only): clicks pass through the information panel, only the buttons
take clicks, and neither panel is ever in the screen capture Recognition reads."""
import json
from pathlib import Path

import pytest

AppKit = pytest.importorskip("AppKit")

from bjds.app.controls import buttons_for                                   # noqa: E402
from bjds.app.overlay import Overlay                                         # noqa: E402
from bjds.app.placement import OverlayFrames, Rect                           # noqa: E402
from bjds.app.session import OverlayState                                    # noqa: E402

MOVE = json.loads((Path(__file__).resolve().parents[2] / "contracts" / "recommendation.move.example.json").read_text())
FRAMES = OverlayFrames(Rect(156, 160, 380, 290), Rect(1450, 160, 380, 290))


@pytest.fixture
def overlay():
    chosen = []
    ov = Overlay(FRAMES, on_choice=chosen.append, screen_height=1080)
    ov.chosen = chosen
    yield ov
    ov.close()


def test_the_information_panel_lets_clicks_through_and_is_hidden_from_capture(overlay):
    assert overlay.hud.ignoresMouseEvents()
    assert overlay.hud.sharingType() == AppKit.NSWindowSharingNone


def test_the_button_panel_takes_clicks_and_is_hidden_from_capture(overlay):
    assert not overlay.panel.ignoresMouseEvents()
    assert overlay.panel.sharingType() == AppKit.NSWindowSharingNone


def test_the_panels_are_placed_where_placement_says(overlay):
    f = overlay.hud.frame()
    assert (f.origin.x, f.size.width) == (156, 380)
    assert f.origin.y + f.size.height == 1080 - 160          # Cocoa counts up from the bottom


def test_the_overlay_shows_the_text_and_one_button_per_allowed_choice(overlay):
    state = OverlayState(running_count=3, true_count="+1", buttons=tuple(buttons_for(MOVE)))
    overlay.show(state)
    assert "Running +3" in overlay.hud_text()
    assert [b.title() for b in overlay.button_views] == ["Hit (H)", "▶ Stand (S)", "Double (D)"]


def test_a_button_click_or_its_key_reports_the_choice(overlay):
    overlay.show(OverlayState(buttons=tuple(buttons_for(MOVE))))
    overlay.button_views[0].performClick_(None)
    overlay.key("s")
    overlay.key("p")                                      # not allowed now: nothing happens
    assert [b.action for b in overlay.chosen] == ["hit", "stand"]
