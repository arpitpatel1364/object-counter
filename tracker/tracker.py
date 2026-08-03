"""
Lightweight object tracker.
Uses Ultralytics built-in ByteTrack when available; falls back to
a pure-Python centroid-IoU tracker for demo environments.
"""

import logging
import numpy as np
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, field
from detection.detector import Detection

logger = logging.getLogger(__name__)


@dataclass
class Track:
    track_id: int
    class_name: str
    bbox: Tuple[int, int, int, int]
    centroid: Tuple[int, int]
    age: int = 0
    hits: int = 1
    missed: int = 0
    history: List[Tuple[int, int]] = field(default_factory=list)

    def update(self, det: Detection):
        self.bbox = det.bbox
        self.centroid = det.centroid
        self.history.append(det.centroid)
        if len(self.history) > 60:
            self.history.pop(0)
        self.hits += 1
        self.missed = 0
        self.age += 1

    def mark_missed(self):
        self.missed += 1
        self.age += 1


class CentroidTracker:
    """
    Pure-Python IoU + centroid tracker.
    Used as fallback when ultralytics tracking is unavailable.
    """

    def __init__(self, max_missed: int = 20, iou_threshold: float = 0.3):
        self.max_missed = max_missed
        self.iou_threshold = iou_threshold
        self._next_id = 1
        self._tracks: Dict[int, Track] = {}

    def update(self, detections: List[Detection]) -> List[Track]:
        if not detections:
            for t in self._tracks.values():
                t.mark_missed()
            self._prune()
            return list(self._tracks.values())

        if not self._tracks:
            for det in detections:
                self._register(det)
            return list(self._tracks.values())

        track_ids = list(self._tracks.keys())
        track_bboxes = [self._tracks[tid].bbox for tid in track_ids]
        det_bboxes = [d.bbox for d in detections]

        iou_matrix = self._iou_matrix(track_bboxes, det_bboxes)

        matched_tracks = set()
        matched_dets = set()

        # Greedy match on highest IoU
        for _ in range(min(len(track_ids), len(detections))):
            if iou_matrix.size == 0:
                break
            idx = np.argmax(iou_matrix)
            ti, di = divmod(idx, iou_matrix.shape[1])
            if iou_matrix[ti, di] < self.iou_threshold:
                break
            self._tracks[track_ids[ti]].update(detections[di])
            matched_tracks.add(ti)
            matched_dets.add(di)
            iou_matrix[ti, :] = -1
            iou_matrix[:, di] = -1

        for ti, tid in enumerate(track_ids):
            if ti not in matched_tracks:
                self._tracks[tid].mark_missed()

        for di, det in enumerate(detections):
            if di not in matched_dets:
                self._register(det)

        self._prune()
        return list(self._tracks.values())

    def _register(self, det: Detection):
        t = Track(
            track_id=self._next_id,
            class_name=det.class_name,
            bbox=det.bbox,
            centroid=det.centroid,
        )
        t.history.append(det.centroid)
        self._tracks[self._next_id] = t
        self._next_id += 1

    def _prune(self):
        stale = [tid for tid, t in self._tracks.items() if t.missed > self.max_missed]
        for tid in stale:
            del self._tracks[tid]

    @staticmethod
    def _iou(a, b) -> float:
        ax1, ay1, ax2, ay2 = a
        bx1, by1, bx2, by2 = b
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
        inter = iw * ih
        union = (ax2-ax1)*(ay2-ay1) + (bx2-bx1)*(by2-by1) - inter
        return inter / union if union > 0 else 0.0

    def _iou_matrix(self, tracks, dets) -> np.ndarray:
        mat = np.zeros((len(tracks), len(dets)))
        for i, t in enumerate(tracks):
            for j, d in enumerate(dets):
                mat[i, j] = self._iou(t, d)
        return mat


class UltralyticsTracker:
    """
    Wraps ultralytics built-in ByteTrack/BoT-SORT tracking.
    """

    def __init__(self, tracker_cfg: str = "bytetrack.yaml"):
        self.tracker_cfg = tracker_cfg
        self._model = None
        self._available = False
        self._try_init()

    def _try_init(self):
        try:
            from ultralytics import YOLO
            self._available = True
            logger.info("Ultralytics tracker ready (%s)", self.tracker_cfg)
        except ImportError:
            logger.warning("ultralytics unavailable — using centroid tracker")

    def is_available(self) -> bool:
        return self._available


def get_tracker(tracker_cfg: str = "bytetrack.yaml") -> CentroidTracker:
    """
    Return best available tracker.
    Currently always returns CentroidTracker so we're not tied to GPU.
    The camera pipeline uses ultralytics track() directly when model is available.
    """
    return CentroidTracker(max_missed=20)
