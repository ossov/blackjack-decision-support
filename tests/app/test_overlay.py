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
FRAMES = OverlayFrames(Rect(156, 160, 380, 290), Rect(1450, 160, 380, 290), Rect(100, 50, 960, 540))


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


def test_the_count_and_the_cards_played_are_shown_as_big_numbers_with_their_names(overlay):
    overlay.show(OverlayState(running_count=3, true_count="+1", decks_left=6.5, cards_played=78))
    assert overlay.stat("Running") == "+3" and overlay.stat("True") == "+1" and overlay.stat("Cards") == "78"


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


# ------------------------------------------------------- vision view and history box
def test_the_vision_and_history_toggles_are_there_even_with_no_choice_to_make(overlay):
    overlay.show(OverlayState())
    assert [t.title() for t in overlay.toggle_views] == ["Vision   V", "History   L"]
    assert overlay.panel.isVisible()


def test_v_draws_the_vision_boxes_on_the_table_and_hides_them_again(overlay):
    from bjds.app.vision import VisionBox
    assert not overlay.vision_on
    overlay.key("v")
    assert overlay.vision_on and overlay.vision.isVisible()
    f = overlay.vision.frame()                               # covers the table, clicks pass through
    assert (f.origin.x, f.size.width, f.size.height) == (100, 960, 540)
    assert overlay.vision.ignoresMouseEvents()
    assert overlay.vision.sharingType() == AppKit.NSWindowSharingNone
    overlay.show_boxes([VisionBox(500, 300, 50, 20, "active", "4: 16"), VisionBox(140, 80, 40, 20, "dealer", "D: 10")])
    assert overlay.box_labels() == ["4: 16", "D: 10"]
    overlay.key("v")
    assert not overlay.vision_on and not overlay.vision.isVisible()


def test_the_history_is_part_of_the_button_panel_newest_first_and_l_hides_it(overlay):
    overlay.show(OverlayState(history=("17:58:01  Bet $10  (button)", "17:58:09  Hit  (voice)")))
    assert overlay.history_text().splitlines()[0].endswith("Hit  (voice)")
    assert overlay.history_view.window() == overlay.panel and not overlay.history_view.isHidden()
    overlay.key("l")
    assert not overlay.history_on and overlay.history_view.isHidden()


def test_every_overlay_button_takes_the_first_click_even_when_the_browser_is_in_front(overlay):
    overlay.show(OverlayState(buttons=tuple(buttons_for(MOVE))))
    views = overlay.button_views + overlay.toggle_views + [overlay.restart_view]
    assert all(v.acceptsFirstMouse_(None) for v in views)


def test_the_restart_button_asks_for_a_second_press_before_it_restarts():
    restarts = []
    ov = Overlay(FRAMES, on_choice=lambda b: None, screen_height=1080, on_restart=lambda: restarts.append(1))
    try:
        assert ov.restart_view.title() == "Restart   R"
        ov.key("r")
        assert restarts == [] and "again" in str(ov.restart_view.title())
        ov.key("r")
        assert restarts == [1] and ov.restart_view.title() == "Restart   R"
        ov.restart_view.performClick_(None)
        ov.restart_view.performClick_(None)
        assert restarts == [1, 1]
    finally:
        ov.close()


# ------------------------------------------------------------------ the cards
def test_your_cards_and_the_dealers_are_shown_as_small_cards_with_your_total(overlay):
    overlay.show(OverlayState(player_hands=((("T", "6"), "16"),), dealer_cards=("T",)))
    assert overlay.card_rows() == [("You", ["10", "6"], "16"), ("Dealer", ["10"], None)]
    assert len(overlay.card_tiles) == 3


def test_after_a_split_each_hand_has_its_own_row(overlay):
    overlay.show(OverlayState(player_hands=((("8", "3"), "11"), (("8", "A"), "9/19")), dealer_cards=("6",)))
    assert [label for label, _, _ in overlay.card_rows()] == ["Hand 1", "Hand 2", "Dealer"]


def test_many_cards_still_fit_inside_the_card(overlay):
    overlay.show(OverlayState(player_hands=((("2", "2", "3", "2", "A", "3", "2", "4"), "19"),)))
    right = max(t.frame().origin.x + t.frame().size.width for t in overlay.card_tiles)
    assert right <= overlay.card.frame().size.width


# ------------------------------------------------------- clicks through the App's event loop
def _click(view):
    """Post a real mouse press and release on a view, as the window server would."""
    app, window = AppKit.NSApplication.sharedApplication(), view.window()
    point = view.convertPoint_toView_(AppKit.NSMakePoint(10, 8), None)
    for kind in (AppKit.NSEventTypeLeftMouseDown, AppKit.NSEventTypeLeftMouseUp):
        event = AppKit.NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
            kind, point, 0, 0, window.windowNumber(), None, 0, 1, 1.0)
        app.postEvent_atStart_(event, False)


def test_a_mouse_click_on_vision_reaches_the_overlay_through_the_apps_event_loop(overlay):
    from bjds.app.overlay import run_events
    overlay.panel.orderFrontRegardless()
    _click(overlay.toggle_views[0])
    run_events(until=lambda: overlay.vision_on, timeout=3)
    assert overlay.vision_on


def test_a_mouse_click_on_a_move_button_reaches_the_overlay_through_the_apps_event_loop(overlay):
    from bjds.app.overlay import run_events
    overlay.show(OverlayState(buttons=tuple(buttons_for(MOVE))))
    overlay.panel.orderFrontRegardless()
    _click(overlay.button_views[1])
    run_events(until=lambda: bool(overlay.chosen), timeout=3)
    assert [b.action for b in overlay.chosen] == ["stand"]


# ------------------------------------------------------------------ your seat
def test_the_seat_buttons_sit_in_one_row_inside_the_panel_and_number_keys_pick_them(overlay):
    from bjds.app.controls import seat_buttons
    overlay.show(OverlayState(buttons=tuple(seat_buttons())))
    frames = [v.frame() for v in overlay.button_views]
    assert len(frames) == 7 and len({f.origin.y for f in frames}) == 1
    assert max(f.origin.x + f.size.width for f in frames) <= overlay.panel_view.frame().size.width
    overlay.key("3")
    assert overlay.chosen[-1].action == "seat" and overlay.chosen[-1].amount == 3


def test_a_two_decimal_true_count_and_three_digit_numbers_fit_their_boxes_without_being_cut(overlay):
    overlay.show(OverlayState(running_count=-17, true_count="-12.37", cards_played=312))
    for name in overlay.STATS:
        field = overlay.stat_values[name]
        assert field.cell().cellSize().width <= field.frame().size.width, name


# ------------------------------------------------------- the model's sentence
def test_a_model_sentence_keeps_the_move_alone_in_the_big_bar_and_shows_the_whole_sentence_below(overlay):
    sentence = "Stand with a hand of 19 against an Ace, having a count of -2."
    overlay.show(OverlayState(advice=Advice("stand", sentence, "llm")))
    assert overlay.move_text() == "STAND" and overlay.move_colour() == "stand"
    assert str(overlay.reason.stringValue()) == sentence


def test_a_model_insurance_sentence_shows_the_answer_in_the_big_bar(overlay):
    overlay.show(OverlayState(advice=Advice("no", "No, the count of -1 is too low for insurance.", "llm")))
    assert overlay.move_text() == "NO INSURANCE"


# ------------------------------------------------- --visible: the overlay can be captured
def test_with_visible_the_card_and_buttons_can_be_captured_but_the_vision_boxes_never_are():
    ov = Overlay(FRAMES, on_choice=lambda b: None, screen_height=1080, visible=True)
    try:
        assert ov.hud.sharingType() != AppKit.NSWindowSharingNone
        assert ov.panel.sharingType() != AppKit.NSWindowSharingNone
        assert ov.vision.sharingType() == AppKit.NSWindowSharingNone
    finally:
        ov.close()


def test_the_overlay_says_where_its_card_and_panel_are_in_screen_points(overlay):
    overlay.show(OverlayState(buttons=tuple(buttons_for(MOVE)), history=("17:58:09  Hit  (voice)",)))
    card, panel = overlay.capture_rects()
    for rect, window in ((card, overlay.hud), (panel, overlay.panel)):
        f = window.frame()
        assert (rect.left, rect.width, rect.height) == (f.origin.x, f.size.width, f.size.height)
        assert rect.top == 1080 - f.origin.y - f.size.height                 # top-left, like the capture


def test_recognition_reads_the_same_bubbles_with_the_visible_overlay_on_the_table_once_it_is_masked():
    """Paint the real overlay (card with advice and cards, button panel with history) onto saved
    simulator frames where the App places it, then mask it: every bubble must read as on the clean frame."""
    import cv2
    from bjds.app.placement import hide_overlay, overlay_frames
    from bjds.recognise.bubbles import BubbleReader
    from bjds.recognise.capture import stage_to_frame
    from bjds.recognise.layout import Layout
    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "recognise"
    layout = Layout.load()
    area = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    ov = Overlay(overlay_frames(area, layout), on_choice=lambda b: None, screen_height=1080, visible=True)
    try:
        ov.show(OverlayState(running_count=-3, true_count="-0.62", cards_played=40, buttons=tuple(buttons_for(MOVE)),
                             advice=Advice("stand", "Stand with 16 against a dealer's 10, your count is +1.", "llm"),
                             player_hands=((("T", "6"), "16"),), dealer_cards=("T",),
                             history=("17:58:01  Seat 4", "17:58:09  Hit  (voice)", "17:58:20  Stand  (button)")))
        reader = BubbleReader(layout)
        seen = lambda frame: sorted((b.seat, b.hand, b.kind, b.text) for b in reader.read(stage_to_frame(frame)))  # noqa: E731
        for image in sorted(fixtures.glob("*.jpg")):
            clean = cv2.imread(str(image))
            covered = _paint_overlay(clean, ov)
            assert seen(hide_overlay(covered, ov.capture_rects(), area)) == seen(clean), image.name
    finally:
        ov.close()


def _paint_overlay(frame, ov):
    """The frame as a screen capture would show it with the overlay on top (1 pixel per point)."""
    import cv2
    import numpy as np
    out = frame.copy()
    for view, rect in zip((ov.card, ov.panel_view), ov.capture_rects()):
        rep = view.bitmapImageRepForCachingDisplayInRect_(view.bounds())
        view.cacheDisplayInRect_toBitmapImageRep_(view.bounds(), rep)
        w, h = int(rep.pixelsWide()), int(rep.pixelsHigh())
        rgba = np.frombuffer(rep.bitmapData().tobytes(), np.uint8)[: h * rep.bytesPerRow()]
        rgba = rgba.reshape(h, rep.bytesPerRow())[:, : w * 4].reshape(h, w, 4).astype(float)
        rgba = cv2.resize(rgba, (int(rect.width), int(rect.height)))     # backing pixels -> points
        x, y = int(rect.left), int(rect.top)
        region = out[y:y + rgba.shape[0], x:x + rgba.shape[1]].astype(float)
        alpha = rgba[..., 3:4] / 255                                    # premultiplied RGBA over the BGR frame
        blended = region * (1 - alpha) + rgba[..., [2, 1, 0]]
        out[y:y + rgba.shape[0], x:x + rgba.shape[1]] = np.clip(blended, 0, 255).astype(np.uint8)
    return out
