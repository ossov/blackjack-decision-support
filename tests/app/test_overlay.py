"""The overlay windows (macOS only): clicks pass through the information panel, only the buttons
take clicks, and neither panel is ever in the screen capture Recognition reads."""
import json
from pathlib import Path

import pytest

AppKit = pytest.importorskip("AppKit")

from bjds.app.controls import buttons_for                                   # noqa: E402
from bjds.app.overlay import Overlay                                         # noqa: E402
from bjds.app.placement import OverlayFrames, Rect                           # noqa: E402
from bjds.app.advice import Advice                                           # noqa: E402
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


def test_the_card_sits_at_the_top_left_of_its_area_and_never_outside_it(overlay):
    f = overlay.hud.frame()
    assert f.origin.x == 156 and f.size.width <= 380
    assert f.origin.y + f.size.height == 1080 - 160          # Cocoa counts up from the bottom
    assert f.size.height <= 290


def test_the_count_is_shown_as_big_numbers_with_their_names(overlay):
    overlay.show(OverlayState(running_count=3, true_count="+1", decks_left=6.5))
    assert overlay.stat("Running") == "+3" and overlay.stat("True") == "+1" and overlay.stat("Decks") == "6.5"


def test_the_move_is_shown_big_in_the_simulators_colour_for_it(overlay):
    overlay.show(OverlayState(advice=Advice("stand", "Stand. 16 against 10, count is +1.", "template")))
    assert overlay.move_text() == "STAND" and overlay.move_colour() == "stand"
    assert "16 against 10" in overlay.hud_text()


def test_there_is_one_button_per_allowed_choice_with_its_key_and_the_advised_one_stands_out(overlay):
    overlay.show(OverlayState(buttons=tuple(buttons_for(MOVE))))
    assert [b.title() for b in overlay.button_views] == ["Hit   H", "Stand   S", "Double   D"]
    assert overlay.recommended_action() == "stand"


def test_the_overlay_follows_the_table_when_the_window_moves(overlay):
    overlay.move_to(OverlayFrames(Rect(10, 70, 380, 290), Rect(1300, 70, 380, 290)))
    f = overlay.hud.frame()
    assert f.origin.x == 10 and f.origin.y + f.size.height == 1080 - 70


def test_a_button_click_or_its_key_reports_the_choice(overlay):
    overlay.show(OverlayState(buttons=tuple(buttons_for(MOVE))))
    overlay.button_views[0].performClick_(None)
    overlay.key("s")
    overlay.key("p")                                      # not allowed now: nothing happens
    assert [b.action for b in overlay.chosen] == ["hit", "stand"]
