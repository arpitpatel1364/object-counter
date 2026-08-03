"""
Database layer — SQLite via sqlite3 (no ORM overhead).
"""

import json
import sqlite3
import logging
from pathlib import Path
from contextlib import contextmanager
from config import settings

logger = logging.getLogger(__name__)
DB_PATH = settings.DATABASE


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS cameras (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    location      TEXT,
    rtsp_url      TEXT    NOT NULL,
    roi_type      TEXT    DEFAULT 'line',
    roi_data      TEXT,               -- JSON
    selected_classes TEXT,            -- JSON list
    model_id      INTEGER,
    confidence    REAL    DEFAULT 0.4,
    iou           REAL    DEFAULT 0.5,
    flip_direction INTEGER DEFAULT 0,
    count_mode    TEXT    DEFAULT 'both',  -- 'in', 'out', 'both'
    enabled       INTEGER DEFAULT 1,
    created_at    TEXT    DEFAULT (datetime('now')),
    FOREIGN KEY (model_id) REFERENCES models(id)
);

CREATE TABLE IF NOT EXISTS models (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    file_path   TEXT    NOT NULL,
    classes     TEXT,                 -- JSON list
    uploaded_at TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS detection_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_id   INTEGER NOT NULL,
    timestamp   TEXT    DEFAULT (datetime('now')),
    track_id    INTEGER,
    class_name  TEXT,
    event_type  TEXT,                 -- IN / OUT / ROI_ENTER / ROI_EXIT
    roi_name    TEXT,
    FOREIGN KEY (camera_id) REFERENCES cameras(id)
);

CREATE TABLE IF NOT EXISTS count_summary (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_id   INTEGER NOT NULL,
    hour        TEXT    NOT NULL,     -- ISO hour  "2024-01-01T10"
    count_in    INTEGER DEFAULT 0,
    count_out   INTEGER DEFAULT 0,
    UNIQUE(camera_id, hour),
    FOREIGN KEY (camera_id) REFERENCES cameras(id)
);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE INDEX IF NOT EXISTS idx_logs_camera_ts
    ON detection_logs (camera_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_summary_camera_hour
    ON count_summary (camera_id, hour);
"""


def init_db():
    with get_db() as conn:
        conn.executescript(SCHEMA)
    logger.info("Database initialised at %s", DB_PATH)


# ── Helper functions ──────────────────────────────────────────────────────────

def log_event(camera_id: int, track_id: int, class_name: str,
              event_type: str, roi_name: str = "default"):
    """Insert a detection event and update hourly summary."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    hour_key = now.strftime("%Y-%m-%dT%H")

    with get_db() as conn:
        conn.execute(
            "INSERT INTO detection_logs (camera_id,track_id,class_name,event_type,roi_name) "
            "VALUES (?,?,?,?,?)",
            (camera_id, track_id, class_name, event_type, roi_name),
        )
        if event_type == "IN":
            conn.execute(
                "INSERT INTO count_summary (camera_id,hour,count_in,count_out) VALUES (?,?,1,0) "
                "ON CONFLICT(camera_id,hour) DO UPDATE SET count_in=count_in+1",
                (camera_id, hour_key),
            )
        elif event_type == "OUT":
            conn.execute(
                "INSERT INTO count_summary (camera_id,hour,count_in,count_out) VALUES (?,?,0,1) "
                "ON CONFLICT(camera_id,hour) DO UPDATE SET count_out=count_out+1",
                (camera_id, hour_key),
            )


def get_camera(camera_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone()
    return dict(row) if row else None


def list_cameras():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM cameras ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def upsert_setting(key: str, value: str):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO app_settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


def get_setting(key: str, default=None):
    with get_db() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default
