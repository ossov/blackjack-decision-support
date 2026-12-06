"""Where the overlay's two panels go: over the table, but clear of everything Recognition reads."""
from bjds.app.placement import overlay_frames, read_points
from bjds.recognise.layout import Layout

REGION = {"left": 148, "top": 152, "width": 1690, "height": 910}     # a real capture area


def inside(rect, x, y):
    return rect.left <= x <= rect.left + rect.width and rect.top <= y <= rect.top + rect.height


def test_both_panels_sit_inside_the_capture_area():
    frames = overlay_frames(REGION, Layout.load())
    for rect in (frames.hud, frames.buttons):
        assert rect.left >= REGION["left"] and rect.top >= REGION["top"]
        assert rect.left + rect.width <= REGION["left"] + REGION["width"]
        assert rect.top + rect.height <= REGION["top"] + REGION["height"]


def test_no_panel_covers_a_bubble_seat_card_or_the_dealer():
    layout = Layout.load()
    frames = overlay_frames(REGION, layout)
    points = read_points(REGION, layout)
    assert len(points) > 30
    for x, y in points:
        assert not inside(frames.hud, x, y) and not inside(frames.buttons, x, y)


def test_the_panels_do_not_overlap():
    frames = overlay_frames(REGION, Layout.load())
    h, b = frames.hud, frames.buttons
    assert h.left + h.width <= b.left or b.left + b.width <= h.left \
        or h.top + h.height <= b.top or b.top + b.height <= h.top


def test_a_small_capture_area_still_keeps_the_panels_clear():
    small = {"left": 0, "top": 25, "width": 960, "height": 540}
    layout = Layout.load()
    frames = overlay_frames(small, layout)
    for x, y in read_points(small, layout):
        assert not inside(frames.hud, x, y) and not inside(frames.buttons, x, y)
    assert frames.hud.width >= 200 and frames.buttons.width >= 200


# ------------------------------------------------- --visible: the overlay can be captured
import numpy as np                                                   # noqa: E402

from bjds.app.placement import Rect, hide_overlay                     # noqa: E402
from bjds.recognise.capture import PAD_GREY                           # noqa: E402

AREA = {"left": 100, "top": 50, "width": 960, "height": 540}


def test_the_overlays_area_is_painted_neutral_grey_in_the_captured_picture_at_retina_scale():
    stage = np.zeros((1080, 1920, 3), np.uint8)                       # a Retina capture: 2 pixels a point
    out = hide_overlay(stage, [Rect(110, 60, 100, 50)], AREA)
    assert (out[20:120, 20:220] == PAD_GREY).all()
    assert not out[:20].any() and not out[120:].any() and not out[:, :20].any() and not out[:, 220:].any()


def test_an_overlay_partly_outside_the_capture_is_clipped_and_one_outside_is_ignored():
    stage = np.zeros((540, 960, 3), np.uint8)                         # 1 pixel a point
    out = hide_overlay(stage, [Rect(1000, 500, 200, 200), Rect(5000, 5000, 10, 10)], AREA)
    assert (out[450:, 900:] == PAD_GREY).all() and not out[:450].any()
