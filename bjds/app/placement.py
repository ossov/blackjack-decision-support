"""Where the overlay's two panels go, in screen points (top-left origin, like the capture area).

The overlay sits over the table but must hide nothing the player or Recognition needs: no
bubble, seat, card, the dealer, the round timer or the stage text. It is also kept out of the
screen capture (see overlay.py), so Recognition never reads it. The panels go in the two top
corners, behind the dealer, which hold only the back wall in the simulator and the live video.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from bjds.recognise.capture import PAD_GREY, frame_to_stage
from bjds.recognise.layout import Layout

MARGIN = 6           # points between a panel and the nearest thing it must not cover
CORNER_INSET = 8     # points from the edge of the capture area


@dataclass(frozen=True)
class Rect:
    left: float
    top: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height


@dataclass(frozen=True)
class OverlayFrames:
    hud: Rect
    buttons: Rect
    table: Rect | None = None      # the whole capture area: the vision boxes are drawn over it


def _layout_points(layout: Layout) -> list[tuple[float, float]]:
    d = layout.data
    pts: list[tuple[float, float]] = []
    for seat in d["seats"].values():
        for key in ("ring", "bubble", "name", "card"):
            pts.append(tuple(seat[key]))
        pts += [tuple(p) for p in seat["box"]]
        bx, by = seat["bubble"]                           # the split hand's bubble and the lifted one
        pts += [(bx + d.get("split_offset", 70), by), (bx, by - d.get("active_bubble_lift", 0) - 41)]
    pts += [tuple(d["dealer"]["bubble"]), tuple(d["dealer"]["first_card"]),
            tuple(d["stage_text"]), tuple(d["timer"])]
    return pts


def read_points(region: dict, layout: Layout) -> list[tuple[float, float]]:
    """Everything on the table the overlay must not cover, in screen points."""
    size = (region["width"], region["height"])
    out = []
    for x, y in _layout_points(layout):
        fx, fy = layout.to_frame(x, y)
        sx, sy = frame_to_stage(fx, fy, size)
        if 0 <= sx <= size[0] and 0 <= sy <= size[1]:
            out.append((region["left"] + sx, region["top"] + sy))
    return out


def overlay_frames(region: dict, layout: Layout) -> OverlayFrames:
    points = read_points(region, layout)
    left, top = region["left"], region["top"]
    right, bottom = left + region["width"], top + region["height"]
    # the free band at the top: down to just above the highest thing on the table
    band_bottom = min(y for _, y in points) - MARGIN
    mid = (left + right) / 2
    # each corner stretches towards the middle until it would reach the top-centre items
    centre_left = min((x for x, y in points if y < band_bottom + 60 and x > left + 40), default=mid)
    width = max(200.0, min(380.0, centre_left - left - CORNER_INSET - MARGIN, (right - left) / 2 - 3 * CORNER_INSET))
    height = max(80.0, band_bottom - top - CORNER_INSET)
    hud = Rect(left + CORNER_INSET, top + CORNER_INSET, width, height)
    buttons = Rect(right - CORNER_INSET - width, top + CORNER_INSET, width, height)
    return OverlayFrames(hud, buttons, Rect(left, top, region["width"], region["height"]))


def hide_overlay(stage: np.ndarray, rects: list[Rect], area: dict) -> np.ndarray:
    """With --visible the overlay is in the screen capture too: paint where it is (screen points)
    plain grey, a colour no bubble has, so Recognition never reads the overlay. The capture may be
    at Retina scale (2 pixels a point)."""
    out = stage.copy()
    h, w = out.shape[:2]
    scale = w / area["width"]
    for r in rects:
        x0 = max(0, int(round((r.left - area["left"]) * scale)))
        y0 = max(0, int(round((r.top - area["top"]) * scale)))
        x1 = min(w, int(round((r.right - area["left"]) * scale)))
        y1 = min(h, int(round((r.bottom - area["top"]) * scale)))
        if x0 < x1 and y0 < y1:
            out[y0:y1, x0:x1] = PAD_GREY
    return out
