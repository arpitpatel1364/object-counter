"""
YOLO-based object detector.
Supports .pt (Ultralytics) and .onnx models.
"""

import logging
import numpy as np
from pathlib import Path
from typing import List, Tuple, Optional

logger = logging.getLogger(__name__)


class Detection:
    """Single detection result."""
    __slots__ = ("bbox", "confidence", "class_id", "class_name")

    def __init__(self, bbox: Tuple[int, int, int, int],
                 confidence: float, class_id: int, class_name: str):
        self.bbox = bbox            # (x1, y1, x2, y2)
        self.confidence = confidence
        self.class_id = class_id
        self.class_name = class_name

    @property
    def centroid(self) -> Tuple[int, int]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) // 2, (y1 + y2) // 2)

    @property
    def tlwh(self) -> Tuple[int, int, int, int]:
        x1, y1, x2, y2 = self.bbox
        return (x1, y1, x2 - x1, y2 - y1)


class YOLODetector:
    """
    Wraps Ultralytics YOLO for inference.
    Falls back gracefully when ultralytics is not installed (demo mode).
    """

    def __init__(self, model_path: str, confidence: float = 0.4, iou: float = 0.5):
        self.model_path = model_path
        self.confidence = confidence
        self.iou = iou
        self.model = None
        self.class_names: List[str] = []
        self._demo_mode = False
        self._load_model()

    def _load_model(self):
        try:
            from ultralytics import YOLO
            self.model = YOLO(self.model_path)
            self.class_names = list(self.model.names.values())
            logger.info("YOLO model loaded: %s  classes=%d", self.model_path, len(self.class_names))
        except ImportError:
            logger.warning("ultralytics not installed — running in demo mode")
            self._demo_mode = True
            self.class_names = ["person", "car", "bottle", "box", "bag"]
        except Exception as e:
            logger.error("Failed to load model %s: %s", self.model_path, e)
            self._demo_mode = True
            self.class_names = ["person", "car", "bottle", "box", "bag"]

    def detect(self, frame: np.ndarray,
               allowed_classes: Optional[List[str]] = None) -> List[Detection]:
        """Run inference and return filtered detections."""
        if self._demo_mode:
            return self._demo_detections(frame, allowed_classes)

        try:
            results = self.model(
                frame,
                conf=self.confidence,
                iou=self.iou,
                verbose=False,
            )[0]
        except Exception as e:
            logger.error("Inference error: %s", e)
            return []

        detections = []
        for box in results.boxes:
            cid = int(box.cls[0])
            cname = self.class_names[cid] if cid < len(self.class_names) else str(cid)
            if allowed_classes and cname not in allowed_classes:
                continue
            conf = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            detections.append(Detection((x1, y1, x2, y2), conf, cid, cname))
        return detections

    def _demo_detections(self, frame: np.ndarray,
                         allowed_classes: Optional[List[str]]) -> List[Detection]:
        """Synthetic detections for demo / no-model mode."""
        import random, time
        h, w = frame.shape[:2]
        t = time.time()
        results = []
        # Animate a couple of "objects" across the frame
        for i in range(2):
            phase = (t * 0.3 + i * 1.5) % 1.0
            cx = int(w * phase)
            cy = int(h * (0.4 + i * 0.2))
            size = 60
            cname = (allowed_classes or self.class_names)[i % max(len(allowed_classes or self.class_names), 1)]
            results.append(Detection(
                (cx - size, cy - size, cx + size, cy + size),
                0.85, 0, cname,
            ))
        return results

    @staticmethod
    def extract_classes_from_model(model_path: str) -> List[str]:
        """Extract class names without loading for inference."""
        try:
            from ultralytics import YOLO
            m = YOLO(model_path)
            return list(m.names.values())
        except Exception as e:
            logger.error("Cannot extract classes: %s", e)
            return []
