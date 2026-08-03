"""App settings API."""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict
import database as db

router = APIRouter()


class SettingItem(BaseModel):
    key: str
    value: str


@router.get("")
async def get_all_settings():
    with db.get_db() as conn:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


@router.post("")
async def save_setting(item: SettingItem):
    db.upsert_setting(item.key, item.value)
    return {"key": item.key, "value": item.value}


@router.post("/bulk")
async def save_bulk(data: Dict[str, str]):
    for k, v in data.items():
        db.upsert_setting(k, v)
    return {"saved": len(data)}
