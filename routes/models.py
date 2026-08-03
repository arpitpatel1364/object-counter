"""Model upload + class extraction API."""

import json
import logging
import shutil
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException
from config import settings
from detection.detector import YOLODetector
import database as db

router = APIRouter()
logger = logging.getLogger(__name__)

MODELS_DIR = Path(settings.MODELS_DIR)


@router.get("")
async def list_models():
    with db.get_db() as conn:
        rows = conn.execute("SELECT * FROM models ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


@router.get("/{model_id}")
async def get_model(model_id: int):
    with db.get_db() as conn:
        row = conn.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Model not found")
    return dict(row)


@router.post("/upload")
async def upload_model(file: UploadFile = File(...)):
    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".pt", ".onnx"):
        raise HTTPException(400, "Only .pt or .onnx models supported")

    dest = MODELS_DIR / file.filename
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    # Extract classes
    classes = YOLODetector.extract_classes_from_model(str(dest))
    if not classes:
        classes = ["person", "car", "bottle", "box"]   # demo fallback

    classes_json = json.dumps(classes)

    with db.get_db() as conn:
        cur = conn.execute(
            "INSERT INTO models (name,file_path,classes) VALUES (?,?,?)",
            (file.filename, str(dest), classes_json),
        )
        model_id = cur.lastrowid

    logger.info("Model uploaded: %s  classes=%d", file.filename, len(classes))
    return {
        "id": model_id,
        "name": file.filename,
        "file_path": str(dest),
        "classes": classes,
    }


@router.delete("/{model_id}")
async def delete_model(model_id: int):
    with db.get_db() as conn:
        row = conn.execute("SELECT file_path FROM models WHERE id=?", (model_id,)).fetchone()
        if not row:
            raise HTTPException(404)
        conn.execute("DELETE FROM models WHERE id=?", (model_id,))
    p = Path(row["file_path"])
    if p.exists():
        p.unlink()
    return {"deleted": model_id}
