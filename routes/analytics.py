"""Analytics API."""

from fastapi import APIRouter, Query
from typing import Optional
from services import analytics_service as svc

router = APIRouter()


@router.get("/totals")
async def totals(camera_id: Optional[int] = None):
    return svc.get_totals(camera_id)


@router.get("/hourly")
async def hourly(camera_id: Optional[int] = None, hours: int = 24):
    return svc.get_hourly(camera_id, hours)


@router.get("/daily")
async def daily(camera_id: Optional[int] = None, days: int = 30):
    return svc.get_daily(camera_id, days)


@router.get("/weekly")
async def weekly(camera_id: Optional[int] = None, weeks: int = 12):
    return svc.get_weekly(camera_id, weeks)


@router.get("/monthly")
async def monthly(camera_id: Optional[int] = None, months: int = 12):
    return svc.get_monthly(camera_id, months)


@router.get("/custom")
async def custom(
    date_from: str = Query(..., description="YYYY-MM-DD"),
    date_to: str = Query(..., description="YYYY-MM-DD"),
    camera_id: Optional[int] = None,
):
    return svc.get_custom(camera_id, date_from, date_to)


@router.get("/events")
async def events(camera_id: Optional[int] = None, limit: int = 100):
    return svc.get_recent_events(camera_id, limit)


@router.delete("/clear")
async def clear_logs():
    svc.clear_all_logs()
    return {"status": "cleared"}

