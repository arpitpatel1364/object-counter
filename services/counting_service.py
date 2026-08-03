"""
Counting logic.

Modes
-----
line      — line-crossing (primary): counts IN / OUT based on centroid crossing a drawn line
rectangle — occupancy: how many objects inside rectangle right now
polygon   — occupancy: how many objects inside polygon right now
"""

import json
import logging
import numpy as np
from typing import Dict, Tuple, List, Optional

logger = logging.getLogger(__name__)

# side of a point relative to a directed line with tolerance deadband
def _side(pt: Tuple[int, int], p1: Tuple[int, int], p2: Tuple[int, int], tolerance: float = 5.0) -> int:
    """Return +1, -1, or 0 if point is within tolerance pixels of the line."""
    x0, y0 = pt
    x1, y1 = p1
    x2, y2 = p2

    dx, dy = x2 - x1, y2 - y1
    line_len = (dx * dx + dy * dy) ** 0.5
    if line_len < 1e-6:
        return 0

    # Cross product (signed area)
    val = dx * (y0 - y1) - dy * (x0 - x1)
    dist = abs(val) / line_len

    if dist <= tolerance:
        return 0  # In deadband / tolerance zone
    return 1 if val > 0 else -1



def _point_in_polygon(pt: Tuple[int, int], polygon: List[Tuple[int, int]]) -> bool:
    x, y = pt
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def _point_in_rect(pt: Tuple[int, int], rect: Tuple[int, int, int, int]) -> bool:
    x, y = pt
    x1, y1, x2, y2 = rect
    return x1 <= x <= x2 and y1 <= y <= y2


class LineCrossCounter:
    """
    Stateful per-camera line-crossing counter.

    roi_data expected JSON format:
        {
          "line": [[x1,y1],[x2,y2]],
          "flip":  false,          // swap IN / OUT direction
          "count_mode": "both"     // "in", "out", "both"
        }
    """

    TOLERANCE = 0   # extra pixels — set >0 to add dead-zone around line

    def __init__(self, roi_data: dict, flip: bool = False, count_mode: str = "both"):
        line_pts = roi_data.get("line")
        if not line_pts or len(line_pts) < 2:
            line_pts = [[0, 180], [640, 180]]
        self.p1 = (int(line_pts[0][0]), int(line_pts[0][1]))
        self.p2 = (int(line_pts[1][0]), int(line_pts[1][1]))
        self.flip = flip
        self.count_mode = count_mode            # "in" | "out" | "both"

        self._prev_side: Dict[int, int] = {}   # track_id → last side
        self._counted: Dict[int, str] = {}     # track_id → last event (dedup)
        self.count_in = 0
        self.count_out = 0

    def update(self, track_id: int, centroid: Tuple[int, int]) -> Optional[str]:
        """
        Return "IN", "OUT", or None depending on crossing.
        """
        current_side = _side(centroid, self.p1, self.p2)
        if current_side == 0:
            return None   # exactly on the line — skip

        prev = self._prev_side.get(track_id)
        self._prev_side[track_id] = current_side

        if prev is None or prev == current_side:
            return None   # first appearance or no crossing

        # Crossing detected
        # side transition: prev=+1 → now=-1 or prev=-1 → now=+1
        if prev > 0 and current_side < 0:
            event = "OUT" if not self.flip else "IN"
        else:
            event = "IN" if not self.flip else "OUT"

        # Respect count_mode filter
        if self.count_mode == "in" and event != "IN":
            return None
        if self.count_mode == "out" and event != "OUT":
            return None

        # Dedup: don't re-count same event for same track without a reversal
        if self._counted.get(track_id) == event:
            return None
        self._counted[track_id] = event

        if event == "IN":
            self.count_in += 1
        else:
            self.count_out += 1

        logger.debug("Track %d crossed line → %s  (total IN=%d OUT=%d)",
                     track_id, event, self.count_in, self.count_out)
        return event

    def remove_track(self, track_id: int):
        self._prev_side.pop(track_id, None)
        self._counted.pop(track_id, None)

    @property
    def occupancy(self) -> int:
        return max(0, self.count_in - self.count_out)


class ROICounter:
    """Rectangle / Polygon occupancy counter."""

    def __init__(self, roi_type: str, roi_data: dict):
        self.roi_type = roi_type  # "rectangle" | "polygon"
        self.roi_data = roi_data
        if roi_type == "rectangle":
            r = roi_data.get("rect")
            if not r or len(r) < 4:
                r = [100, 100, 400, 400]
            self._rect = (int(r[0]), int(r[1]), int(r[2]), int(r[3]))
        else:
            pts = roi_data.get("polygon")
            if not pts:
                pts = [[100,100],[300,100],[300,300],[100,300]]
            self._polygon = [(int(p[0]), int(p[1])) for p in pts]
        self._inside: set = set()

    def update(self, track_id: int, centroid: Tuple[int, int]) -> Optional[str]:
        if self.roi_type == "rectangle":
            is_in = _point_in_rect(centroid, self._rect)
        else:
            is_in = _point_in_polygon(centroid, self._polygon)

        was_in = track_id in self._inside
        if is_in and not was_in:
            self._inside.add(track_id)
            return "ROI_ENTER"
        elif not is_in and was_in:
            self._inside.discard(track_id)
            return "ROI_EXIT"
        return None

    @property
    def occupancy(self) -> int:
        return len(self._inside)


class CounterFactory:
    @staticmethod
    def from_camera(camera: dict):
        roi_type = camera.get("roi_type", "line")
        try:
            roi_data = json.loads(camera.get("roi_data") or "{}")
        except Exception:
            roi_data = {}
        flip = bool(camera.get("flip_direction", False))
        count_mode = camera.get("count_mode", "both")

        if roi_type == "line":
            return LineCrossCounter(roi_data, flip=flip, count_mode=count_mode)
        else:
            return ROICounter(roi_type, roi_data)
