"""Camera CRUD + live status API."""

import json
import logging
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import database as db

router = APIRouter()
logger = logging.getLogger(__name__)


class CameraCreate(BaseModel):
    name: str
    location: Optional[str] = ""
    rtsp_url: str
    roi_type: Optional[str] = "line"
    roi_data: Optional[str] = "{}"
    selected_classes: Optional[str] = "[]"
    model_id: Optional[int] = None
    confidence: Optional[float] = 0.4
    iou: Optional[float] = 0.5
    flip_direction: Optional[int] = 0
    count_mode: Optional[str] = "both"
    enabled: Optional[int] = 1


@router.get("")
async def list_cameras():
    return db.list_cameras()


@router.get("/status")
async def camera_status(request: Request):
    cm = request.app.state.camera_manager
    return cm.status_all()


@router.get("/{camera_id}")
async def get_camera(camera_id: int):
    cam = db.get_camera(camera_id)
    if not cam:
        raise HTTPException(404, "Camera not found")
    return cam


@router.post("")
async def create_camera(body: CameraCreate, request: Request):
    with db.get_db() as conn:
        cur = conn.execute(
            "INSERT INTO cameras (name,location,rtsp_url,roi_type,roi_data,"
            "selected_classes,model_id,confidence,iou,flip_direction,count_mode,enabled) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (body.name, body.location, body.rtsp_url, body.roi_type, body.roi_data,
             body.selected_classes, body.model_id, body.confidence, body.iou,
             body.flip_direction, body.count_mode, body.enabled),
        )
        camera_id = cur.lastrowid

    cam = db.get_camera(camera_id)
    if body.enabled:
        cm = request.app.state.camera_manager
        cm.add_camera(cam)

    return cam


@router.put("/{camera_id}")
async def update_camera(camera_id: int, body: CameraCreate, request: Request):
    with db.get_db() as conn:
        conn.execute(
            "UPDATE cameras SET name=?,location=?,rtsp_url=?,roi_type=?,roi_data=?,"
            "selected_classes=?,model_id=?,confidence=?,iou=?,flip_direction=?,count_mode=?,enabled=? "
            "WHERE id=?",
            (body.name, body.location, body.rtsp_url, body.roi_type, body.roi_data,
             body.selected_classes, body.model_id, body.confidence, body.iou,
             body.flip_direction, body.count_mode, body.enabled, camera_id),
        )
    cam = db.get_camera(camera_id)
    if not cam:
        raise HTTPException(404, "Camera not found")

    cm = request.app.state.camera_manager
    if body.enabled:
        cm.reload_camera(cam)
    else:
        cm.remove_camera(camera_id)

    return cam



@router.delete("/{camera_id}")
async def delete_camera(camera_id: int, request: Request):
    cm = request.app.state.camera_manager
    cm.remove_camera(camera_id)
    with db.get_db() as conn:
        conn.execute("DELETE FROM cameras WHERE id=?", (camera_id,))
    return {"deleted": camera_id}


@router.post("/{camera_id}/toggle")
async def toggle_camera(camera_id: int, request: Request):
    cam = db.get_camera(camera_id)
    if not cam:
        raise HTTPException(404)
    new_state = 0 if cam["enabled"] else 1
    with db.get_db() as conn:
        conn.execute("UPDATE cameras SET enabled=? WHERE id=?", (new_state, camera_id))
    cam = db.get_camera(camera_id)
    cm = request.app.state.camera_manager
    if new_state:
        cm.add_camera(cam)
    else:
        cm.remove_camera(camera_id)
    return {"enabled": new_state}
