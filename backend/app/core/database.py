from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from app.core.config import settings
from app.models.student import Student
from app.models.attendance import AttendanceSession
from app.models.review import ReviewItem
from app.models.user import User
import logging

logger = logging.getLogger(__name__)
client = None


async def connect_db():
    global client
    client = AsyncIOMotorClient(settings.MONGODB_URL)
    await init_beanie(
        database=client[settings.DB_NAME],
        document_models=[Student, AttendanceSession, ReviewItem, User],
    )
    logger.info("Connected to MongoDB")


async def disconnect_db():
    global client
    if client:
        client.close()
        logger.info("Disconnected from MongoDB")
