"""The live computer-vision view: a box round each bubble Recognition read, drawn by the overlay
right on the table, in the bubble's colour, labelled with what was read."""
from bjds.app.vision import box_rects
from bjds.recognise.bubbles import Bubble

REGION = {"left": 100, "top": 50, "width": 960, "height": 540}


def test_each_bubble_becomes_a_box_on_the_screen_over_that_bubble():
    """The capture is in pixels (twice the points on a Retina screen); the overlay works in points."""
    b = Bubble(seat=4, hand=0, kind="active", box=(800, 500, 100, 40), text="16")
    (box,) = box_rects([b], (1080, 1920), REGION)
    assert (box.left, box.top, box.width, box.height) == (500, 300, 50, 20)
    assert box.kind == "active" and box.label == "4: 16"


def test_the_dealer_and_an_unread_bubble_are_labelled():
    dealer = Bubble(seat=0, hand=0, kind="dealer", box=(900, 100, 80, 40), text="10")
    unread = Bubble(seat=2, hand=1, kind="normal", box=(300, 600, 80, 40), text=None)
    assert [b.label for b in box_rects([dealer, unread], (1080, 1920), REGION)] == ["D: 10", "2.1: ?"]
