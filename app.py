"""
Multi-Camera Object/Product Counter System
Main Application Entry Point
"""

import os
import sys
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import uvicorn

from config import settings
from database import init_db
from services.camera_service import CameraManager

# ── Logging ──────────────────────────────────────────────────────────────────
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("logs/app.log"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)

# ── Camera manager (global) ───────────────────────────────────────────────────
camera_manager = CameraManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("Initializing database …")
    init_db()
    logger.info("Starting camera manager …")
    await camera_manager.start()
    yield
    logger.info("Stopping camera manager …")
    await camera_manager.stop()


# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="OBT Counter — Multi-Camera Object Counter",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Static / templates ────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Store camera_manager on app state so routes can access it
app.state.camera_manager = camera_manager

# ── Route registration ────────────────────────────────────────────────────────
from routes import dashboard, cameras, models, analytics, settings_route, stream

app.include_router(dashboard.router)
app.include_router(cameras.router, prefix="/api/cameras", tags=["cameras"])
app.include_router(models.router, prefix="/api/models", tags=["models"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["analytics"])
app.include_router(settings_route.router, prefix="/api/settings", tags=["settings"])
app.include_router(stream.router, prefix="/stream", tags=["stream"])


@app.get("/health")
async def health():
    return {"status": "ok", "active_cameras": camera_manager.active_count()}


if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=False,
        workers=1,
    )
