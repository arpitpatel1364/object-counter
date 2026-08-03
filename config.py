"""
Configuration — reads from .env, provides typed settings object.
"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Camera
    MAX_CAMERAS: int = 5
    STREAM_TIMEOUT: int = 10
    FRAME_SKIP: int = 2          # Process every Nth frame

    # Detection defaults (overridable per-camera)
    CONFIDENCE: float = 0.4
    IOU: float = 0.5

    # Model
    MODEL_PATH: str = "models/default.pt"
    TRACKER: str = "bytetrack.yaml"

    # Database
    DATABASE: str = "obt-counter.db"

    # Paths
    MODELS_DIR: str = "models"
    LOGS_DIR: str = "logs"

    # Upload size limit (MB)
    MAX_UPLOAD_MB: int = 500


settings = Settings()

# Ensure directories exist
for d in [settings.MODELS_DIR, settings.LOGS_DIR, "static/uploads"]:
    Path(d).mkdir(parents=True, exist_ok=True)
