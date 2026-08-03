"""MJPEG streaming endpoint."""

import asyncio
import logging
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

router = APIRouter()
logger = logging.getLogger(__name__)

BOUNDARY = b"--frame\r\n"


async def _mjpeg_gen(request: Request, camera_id: int):
    cm = request.app.state.camera_manager
    while True:
        if await request.is_disconnected():
            break
        pipeline = cm.get_pipeline(camera_id)
        if pipeline is None:
            # Return placeholder
            import cv2, numpy as np
            img = np.zeros((240, 320, 3), dtype=np.uint8)
            cv2.putText(img, f"Camera {camera_id} offline", (20, 120),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 180, 80), 1)
            _, jpeg = cv2.imencode(".jpg", img)
            frame = jpeg.tobytes()
        else:
            frame = pipeline.frame_buffer.get()
            if frame is None:
                await asyncio.sleep(0.05)
                continue

        yield (
            BOUNDARY
            + b"Content-Type: image/jpeg\r\n\r\n"
            + frame
            + b"\r\n"
        )
        await asyncio.sleep(0.033)   # ~30 fps cap


@router.get("/{camera_id}")
async def stream(camera_id: int, request: Request):
    return StreamingResponse(
        _mjpeg_gen(request, camera_id),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )
