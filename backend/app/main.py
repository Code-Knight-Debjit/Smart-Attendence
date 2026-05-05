from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import logging, os

from app.core.config import settings
from app.core.database import connect_db, disconnect_db
from app.api import students, attendance, review, auth

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Smart Attendance System v2...")
    await connect_db()
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.FACES_DIR, exist_ok=True)
    yield
    await disconnect_db()
    logger.info("Shutdown complete.")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Smart Attendance — ArcFace + FAISS + RBAC",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if os.path.exists(settings.FACES_DIR):
    app.mount("/static/faces", StaticFiles(directory=settings.FACES_DIR), name="faces")

app.include_router(auth.router,       prefix="/api/v1")
app.include_router(students.router,   prefix="/api/v1")
app.include_router(attendance.router, prefix="/api/v1")
app.include_router(review.router,     prefix="/api/v1")


@app.get("/health")
async def health():
    from app.services.faiss_manager import faiss_manager
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "faiss_embeddings": faiss_manager.total_embeddings(),
        "thresholds": {
            "HIGH_CONF": settings.HIGH_CONF,
            "LOW_CONF": settings.LOW_CONF,
            "MARGIN_THRESH": settings.MARGIN_THRESH,
        }
    }
