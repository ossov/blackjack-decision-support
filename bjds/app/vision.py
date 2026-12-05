"""The live computer-vision view: the captured table, shrunk, with a box round each bubble
Recognition read, in the bubble's colour, labelled with the seat and the text it read (? when it
could not read it). The same drawing as Recognition's own viewer (bjds.recognise.live)."""
from __future__ import annotations

import cv2
import numpy as np

from bjds.recognise.capture import frame_to_stage

# RGB: grey for a waiting hand, green for the hand playing now, red for a bust, gold for the dealer
COLOURS = {"normal": (210, 210, 210), "active": (60, 230, 60), "bust": (220, 60, 60), "dealer": (80, 200, 255)}


def annotate(stage: np.ndarray, bubbles, width: int = 640) -> np.ndarray:
    """stage: the captured picture (BGR, as captured). Returns a new RGB picture `width` wide."""
    sh, sw = stage.shape[:2]
    scale = width / sw
    view = cv2.cvtColor(cv2.resize(stage, (width, round(sh * scale)), interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2RGB)
    for b in bubbles:
        x, y, w, h = b.box
        (x0, y0), (x1, y1) = frame_to_stage(x, y, (sw, sh)), frame_to_stage(x + w, y + h, (sw, sh))
        p0, p1 = (round(x0 * scale), round(y0 * scale)), (round(x1 * scale), round(y1 * scale))
        colour = COLOURS.get(b.kind, COLOURS["normal"])
        label = f"{'D' if b.seat == 0 else b.seat}{'.' + str(b.hand) if b.hand else ''}: {b.text or '?'}"
        cv2.rectangle(view, p0, p1, colour, 2)
        cv2.putText(view, label, (p0[0], max(12, p0[1] - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, colour, 1,
                    cv2.LINE_AA)
    return view
