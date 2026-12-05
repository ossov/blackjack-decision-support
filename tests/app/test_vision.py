"""The live computer-vision view the overlay can show: the captured table with a box round each
bubble Recognition read, in the bubble's colour, with the text it read."""
import numpy as np

from bjds.app.vision import COLOURS, annotate
from bjds.recognise.bubbles import Bubble


def test_each_bubble_read_gets_a_box_in_its_colour():
    stage = np.zeros((1080, 1920, 3), np.uint8)
    view = annotate(stage, [Bubble(seat=4, hand=0, kind="active", box=(800, 500, 100, 40), text="16")], width=960)
    assert tuple(view[260, 400]) == COLOURS["active"]          # the box's left edge, at half size


def test_the_view_is_made_the_width_asked_for_and_keeps_its_shape():
    view = annotate(np.zeros((1080, 1920, 3), np.uint8), [], width=640)
    assert view.shape == (360, 640, 3)


def test_the_captured_picture_is_not_changed():
    stage = np.zeros((1080, 1920, 3), np.uint8)
    annotate(stage, [Bubble(seat=0, hand=0, kind="dealer", box=(900, 100, 80, 40), text="10")], width=960)
    assert not stage.any()
