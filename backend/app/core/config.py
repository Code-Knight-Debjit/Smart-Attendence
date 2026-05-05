from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    APP_NAME: str = "Smart Attendance System"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = False

    # Accept PORT / DATABASE_URL / FACE_MATCH_THRESHOLD from .env without errors
    PORT: int = 8000
    DATABASE_URL: Optional[str] = None          # alias for MONGODB_URL if set in .env
    FACE_MATCH_THRESHOLD: float = 0.45          # alias exposed in .env.example

    MONGODB_URL: str = "mongodb://localhost:27017"
    DB_NAME: str = "smart_attendance"

    # Auth
    JWT_SECRET: str = "change-me-in-production-use-long-random-string"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # ---------------------------------------------------------------
    # FACE RECOGNITION THRESHOLDS — fixed for ArcFace cosine similarity
    # ArcFace normed_embedding cosine ranges (real world):
    #   same person, good lighting : ~0.55–0.85
    #   same person, poor lighting : ~0.35–0.55
    #   different people           : ~0.10–0.35
    # Previous values (0.75/0.50/0.06) were WAY too strict.
    # ---------------------------------------------------------------
    HIGH_CONF: float = 0.45
    LOW_CONF: float = 0.28
    MARGIN_THRESH: float = 0.03
    TOP_K: int = 10

    # Quality gate — relaxed for real classroom images
    MIN_FACE_SIZE: int = 900    # 30x30 px (was 2500)
    BLUR_THRESH: float = 30.0   # Laplacian variance (was 80.0)

    TEMPORAL_WIN_THRESH: int = 2
    FRAME_SAMPLE_INTERVAL: float = 2.5

    UPLOAD_DIR: str = "uploads"
    FACES_DIR: str = "faces"
    CLASS_SIZE: int = 50
    FACE_MODEL: str = "buffalo_l"
    MAX_IMAGE_SIZE: int = 10485760  # 10MB

    class Config:
        env_file = ".env"
        extra = "ignore"   # silently ignore any extra keys in .env


settings = Settings()
