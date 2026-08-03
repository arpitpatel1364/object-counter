"""
Camera service.

Manages per-camera async pipelines:
  • RTSP capture with auto-reconnect
  • Detection + tracking
  • Counting
  • JPEG frame buffer for streaming
"""

import asyncio
import cv2
import json
import logging
import time
import threading
import numpy as np
from typing import Dict, Optional, List, Tuple
from pathlib import Path
from collections import deque

import database as db
from config import settings
from detection.detector import YOLODetector
from tracker.tracker import get_tracker, Track
from services.counting_service import CounterFactory, LineCrossCounter

logger = logging.getLogger(__name__)


class FrameBuffer:
    """Thread-safe single-frame buffer for MJPEG streaming."""

    def __init__(self):
        self._frame: Optional[bytes] = None
        self._lock = threading.Lock()

    def put(self, jpeg: bytes):
        with self._lock:
            self._frame = jpeg

    def get(self) -> Optional[bytes]:
        with self._lock:
            return self._frame


class CameraPipeline:
    """
    One camera = one pipeline thread.
    Reads frames → detects → tracks → counts → stores JPEG.
    """

    def __init__(self, camera: dict):
        self.camera_id: int = camera["id"]
        self.camera = camera
        self.name: str = camera["name"]
        self.rtsp_url: str = camera["rtsp_url"]

        # Per-camera params
        self.confidence: float = float(camera.get("confidence") or settings.CONFIDENCE)
        self.iou: float = float(camera.get("iou") or settings.IOU)

        # Allowed classes
        raw = camera.get("selected_classes") or "[]"
        try:
            self.allowed_classes: List[str] = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            self.allowed_classes = []

        # Load detector
        model_path = self._resolve_model(camera.get("model_id"))
        self.detector = YOLODetector(model_path, self.confidence, self.iou)

        # Tracker & counter
        self.tracker = get_tracker()
        self.counter = CounterFactory.from_camera(camera)

        # Frame buffer for streaming
        self.frame_buffer = FrameBuffer()

        # Stats
        self.fps: float = 0.0
        self.status: str = "idle"
        self.total_in: int = 0
        self.total_out: int = 0
        self.active_tracks: int = 0

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._frame_skip = settings.FRAME_SKIP

    def _resolve_model(self, model_id) -> str:
        if model_id:
            with db.get_db() as conn:
                row = conn.execute("SELECT file_path FROM models WHERE id=?", (model_id,)).fetchone()
            if row and Path(row["file_path"]).exists():
                return row["file_path"]
        return settings.MODEL_PATH

    # ── Start / stop ──────────────────────────────────────────────────────────

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"cam-{self.camera_id}")
        self._thread.start()
        logger.info("Camera %d (%s) pipeline started", self.camera_id, self.name)

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.status = "stopped"
        logger.info("Camera %d stopped", self.camera_id)

    # ── Main loop ─────────────────────────────────────────────────────────────

    def _run(self):
        while not self._stop_event.is_set():
            self.status = "connecting"
            cap = self._open_stream()
            if cap is None:
                time.sleep(5)
                continue

            self.status = "running"
            frame_idx = 0
            t0 = time.time()
            fps_frames = 0

            while not self._stop_event.is_set():
                ret, frame = cap.read()
                if not ret:
                    logger.warning("Camera %d: stream lost — reconnecting", self.camera_id)
                    break

                frame_idx += 1
                fps_frames += 1
                elapsed = time.time() - t0
                if elapsed >= 1.0:
                    self.fps = fps_frames / elapsed
                    fps_frames = 0
                    t0 = time.time()

                # Skip frames for performance
                if frame_idx % self._frame_skip != 0:
                    self._push_overlay(frame)
                    continue

                # Detect
                allowed = self.allowed_classes if self.allowed_classes else None
                detections = self.detector.detect(frame, allowed_classes=allowed)

                # Track
                tracks = self.tracker.update(detections)
                self.active_tracks = len(tracks)

                # Count
                for track in tracks:
                    event = self.counter.update(track.track_id, track.centroid)
                    if event in ("IN", "OUT"):
                        if event == "IN":
                            self.total_in += 1
                        else:
                            self.total_out += 1
                        db.log_event(self.camera_id, track.track_id,
                                     track.class_name, event)

                # Overlay and buffer
                annotated = self._draw_overlay(frame, tracks)
                self._push_overlay(annotated)

            cap.release()

        self.status = "stopped"

    def _open_stream(self) -> Optional[cv2.VideoCapture]:
        url = self.rtsp_url
        # Support demo webcam  
        if url.startswith("webcam:"):
            idx = int(url.split(":")[1]) if ":" in url else 0
            cap = cv2.VideoCapture(idx)
        else:
            cap = cv2.VideoCapture(url)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not cap.isOpened():
            logger.error("Camera %d: cannot open %s", self.camera_id, url)
            return None
        logger.info("Camera %d: stream opened %s", self.camera_id, url)
        return cap

    def _draw_overlay(self, frame: np.ndarray, tracks: List[Track]) -> np.ndarray:
        out = frame.copy()
        h, w = out.shape[:2]

        # Draw ROI
        self._draw_roi(out, w, h)

        # Draw tracks
        for t in tracks:
            x1, y1, x2, y2 = t.bbox
            cx, cy = t.centroid
            cv2.rectangle(out, (x1, y1), (x2, y2), (114, 171, 82), 2)
            label = f"{t.class_name} #{t.track_id}"
            cv2.putText(out, label, (x1, max(y1 - 8, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (114, 171, 82), 1, cv2.LINE_AA)
            cv2.circle(out, (cx, cy), 4, (255, 255, 255), -1)

        # Count overlay
        cv2.rectangle(out, (0, 0), (220, 80), (33, 33, 33), -1)
        cv2.putText(out, f"IN: {self.total_in}   OUT: {self.total_out}",
                    (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (114, 171, 82), 2)
        cv2.putText(out, f"FPS: {self.fps:.1f}   Tracks: {self.active_tracks}",
                    (8, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (180, 180, 180), 1)
        cv2.putText(out, self.name,
                    (8, 72), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (120, 120, 120), 1)

        return out

    def _draw_roi(self, frame: np.ndarray, w: int, h: int):
        try:
            roi_data = json.loads(self.camera.get("roi_data") or "{}")
        except Exception:
            roi_data = {}

        roi_type = self.camera.get("roi_type", "line")

        if roi_type == "line":
            pts = roi_data.get("line")
            if not pts or len(pts) < 2:
                pts = [[0, h // 2], [w, h // 2]]
            p1 = (int(pts[0][0]), int(pts[0][1]))
            p2 = (int(pts[1][0]), int(pts[1][1]))
            cv2.line(frame, p1, p2, (0, 200, 255), 2)
            cv2.putText(frame, "IN→", (p1[0] + 4, p1[1] - 6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 200, 255), 1)
        elif roi_type == "rectangle":
            r = roi_data.get("rect")
            if not r or len(r) < 4:
                r = [100, 100, 400, 400]
            p1 = (int(r[0]), int(r[1]))
            p2 = (int(r[2]), int(r[3]))
            cv2.rectangle(frame, p1, p2, (0, 200, 255), 2)
        elif roi_type == "polygon":
            pts = roi_data.get("polygon")
            if pts:
                poly = np.array([[int(p[0]), int(p[1])] for p in pts], np.int32).reshape(-1, 1, 2)
                cv2.polylines(frame, [poly], True, (0, 200, 255), 2)


    def _push_overlay(self, frame: np.ndarray):
        _, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        self.frame_buffer.put(jpeg.tobytes())

    def reload_config(self, camera: dict):
        """Hot-reload camera config without restart."""
        self.camera = camera
        self.confidence = float(camera.get("confidence") or settings.CONFIDENCE)
        self.iou = float(camera.get("iou") or settings.IOU)
        raw = camera.get("selected_classes") or "[]"
        try:
            self.allowed_classes = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            self.allowed_classes = []
        self.counter = CounterFactory.from_camera(camera)
        logger.info("Camera %d config reloaded", self.camera_id)


# ── Camera Manager ─────────────────────────────────────────────────────────────

class CameraManager:
    """Manages all active CameraPipelines."""

    def __init__(self):
        self._pipelines: Dict[int, CameraPipeline] = {}
        self._lock = threading.Lock()

    async def start(self):
        cameras = db.list_cameras()
        for cam in cameras:
            if cam.get("enabled", 1):
                self.add_camera(cam)
        logger.info("CameraManager started with %d cameras", len(self._pipelines))

    async def stop(self):
        with self._lock:
            for p in self._pipelines.values():
                p.stop()
            self._pipelines.clear()

    def add_camera(self, camera: dict):
        cid = camera["id"]
        with self._lock:
            if cid in self._pipelines:
                self._pipelines[cid].stop()
            p = CameraPipeline(camera)
            p.start()
            self._pipelines[cid] = p
        logger.info("Added camera %d", cid)

    def remove_camera(self, camera_id: int):
        with self._lock:
            p = self._pipelines.pop(camera_id, None)
        if p:
            p.stop()

    def get_pipeline(self, camera_id: int) -> Optional[CameraPipeline]:
        return self._pipelines.get(camera_id)

    def active_count(self) -> int:
        return len(self._pipelines)

    def status_all(self) -> List[dict]:
        result = []
        with self._lock:
            for cid, p in self._pipelines.items():
                result.append({
                    "camera_id": cid,
                    "name": p.name,
                    "status": p.status,
                    "fps": round(p.fps, 1),
                    "total_in": p.total_in,
                    "total_out": p.total_out,
                    "active_tracks": p.active_tracks,
                })
        return result

    def reload_camera(self, camera: dict):
        cid = camera["id"]
        with self._lock:
            p = self._pipelines.get(cid)
        if p:
            if p.rtsp_url != camera.get("rtsp_url") or p.camera.get("model_id") != camera.get("model_id"):
                self.add_camera(camera)
            else:
                p.reload_config(camera)
        else:
            self.add_camera(camera)

