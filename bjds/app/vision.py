"""The live computer-vision view: a box round each bubble Recognition read, drawn by the overlay
right on the table (see Overlay.show_boxes), in the bubble's colour, labelled with the seat and the
text read (? when it could not be read)."""
from __future__ import annotations

from dataclasses import dataclass

from bjds.recognise.capture import frame_to_stage

# grey for a waiting hand, green for the hand playing now, red for a bust, gold for the dealer
COLOURS = {"normal": (0.82, 0.82, 0.82), "active": (0.24, 0.9, 0.24), "bust": (0.86, 0.24, 0.24),
           "dealer": (1.0, 0.78, 0.31)}


@dataclass(frozen=True)
class VisionBox:
    left: float            # screen points, top-left origin (like the capture area)
    top: float
    width: float
    height: float
    kind: str
    label: str


def box_rects(bubbles, stage_shape, region: dict) -> list[VisionBox]:
    """bubbles: Recognition's bubbles (boxes in frame pixels); stage_shape: the captured picture's
    shape (pixels, twice the points on a Retina screen); region: the capture area in points."""
    sh, sw = stage_shape[:2]
    scale = region["width"] / sw
    out = []
    for b in bubbles:
        x, y, w, h = b.box
        (x0, y0), (x1, y1) = frame_to_stage(x, y, (sw, sh)), frame_to_stage(x + w, y + h, (sw, sh))
        label = f"{'D' if b.seat == 0 else b.seat}{'.' + str(b.hand) if b.hand else ''}: {b.text or '?'}"
        out.append(VisionBox(region["left"] + x0 * scale, region["top"] + y0 * scale,
                             (x1 - x0) * scale, (y1 - y0) * scale, b.kind, label))
    return out
