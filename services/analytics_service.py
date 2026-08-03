"""
Analytics service — queries count_summary for dashboard charts.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
import database as db

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def get_hourly(camera_id: Optional[int] = None, hours: int = 24) -> List[Dict]:
    cutoff = (_utc_now() - timedelta(hours=hours)).strftime("%Y-%m-%dT%H")
    q = "SELECT hour, SUM(count_in) as ci, SUM(count_out) as co FROM count_summary WHERE hour>=?"
    params: list = [cutoff]
    if camera_id:
        q += " AND camera_id=?"
        params.append(camera_id)
    q += " GROUP BY hour ORDER BY hour"
    with db.get_db() as conn:
        rows = conn.execute(q, params).fetchall()
    return [{"hour": r["hour"], "in": r["ci"], "out": r["co"]} for r in rows]


def get_daily(camera_id: Optional[int] = None, days: int = 30) -> List[Dict]:
    cutoff = (_utc_now() - timedelta(days=days)).strftime("%Y-%m-%d")
    q = ("SELECT substr(hour,1,10) as day, SUM(count_in) as ci, SUM(count_out) as co "
         "FROM count_summary WHERE substr(hour,1,10)>=?")
    params: list = [cutoff]
    if camera_id:
        q += " AND camera_id=?"
        params.append(camera_id)
    q += " GROUP BY day ORDER BY day"
    with db.get_db() as conn:
        rows = conn.execute(q, params).fetchall()
    return [{"day": r["day"], "in": r["ci"], "out": r["co"]} for r in rows]


def get_weekly(camera_id: Optional[int] = None, weeks: int = 12) -> List[Dict]:
    cutoff = (_utc_now() - timedelta(weeks=weeks)).strftime("%Y-%m-%d")
    q = ("SELECT strftime('%Y-W%W', substr(hour,1,10)) as week, "
         "SUM(count_in) as ci, SUM(count_out) as co "
         "FROM count_summary WHERE substr(hour,1,10)>=?")
    params: list = [cutoff]
    if camera_id:
        q += " AND camera_id=?"
        params.append(camera_id)
    q += " GROUP BY week ORDER BY week"
    with db.get_db() as conn:
        rows = conn.execute(q, params).fetchall()
    return [{"week": r["week"], "in": r["ci"], "out": r["co"]} for r in rows]


def get_monthly(camera_id: Optional[int] = None, months: int = 12) -> List[Dict]:
    q = ("SELECT substr(hour,1,7) as month, SUM(count_in) as ci, SUM(count_out) as co "
         "FROM count_summary")
    params: list = []
    if camera_id:
        q += " WHERE camera_id=?"
        params.append(camera_id)
    q += " GROUP BY month ORDER BY month DESC LIMIT ?"
    params.append(months)
    with db.get_db() as conn:
        rows = conn.execute(q, params).fetchall()
    return [{"month": r["month"], "in": r["ci"], "out": r["co"]} for r in reversed(rows)]


def get_custom(camera_id: Optional[int], date_from: str, date_to: str) -> List[Dict]:
    q = ("SELECT substr(hour,1,10) as day, SUM(count_in) as ci, SUM(count_out) as co "
         "FROM count_summary WHERE substr(hour,1,10) BETWEEN ? AND ?")
    params: list = [date_from, date_to]
    if camera_id:
        q += " AND camera_id=?"
        params.append(camera_id)
    q += " GROUP BY day ORDER BY day"
    with db.get_db() as conn:
        rows = conn.execute(q, params).fetchall()
    return [{"day": r["day"], "in": r["ci"], "out": r["co"]} for r in rows]


def get_totals(camera_id: Optional[int] = None) -> Dict[str, int]:
    q = "SELECT SUM(count_in) as ti, SUM(count_out) as to_ FROM count_summary"
    params: list = []
    if camera_id:
        q += " WHERE camera_id=?"
        params.append(camera_id)
    with db.get_db() as conn:
        row = conn.execute(q, params).fetchone()
    ti = row["ti"] or 0
    to_ = row["to_"] or 0
    return {"total_in": ti, "total_out": to_, "total": ti + to_, "occupancy": max(0, ti - to_)}


def get_recent_events(camera_id: Optional[int] = None, limit: int = 50) -> List[Dict]:
    q = "SELECT * FROM detection_logs"
    params: list = []
    if camera_id:
        q += " WHERE camera_id=?"
        params.append(camera_id)
    q += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with db.get_db() as conn:
        rows = conn.execute(q, params).fetchall()
    return [dict(r) for r in rows]


def clear_all_logs() -> bool:
    with db.get_db() as conn:
        conn.execute("DELETE FROM detection_logs")
        conn.execute("DELETE FROM count_summary")
    logger.info("Cleared all detection logs and count summaries")
    return True

