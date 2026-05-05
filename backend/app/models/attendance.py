from beanie import Document
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime
import uuid
from enum import Enum


class AttendanceStatus(str, Enum):
    PRESENT = "present"
    ABSENT = "absent"
    REVIEW = "review"
    UNKNOWN = "unknown"


class AttendanceRecord(BaseModel):
    student_id: str
    student_name: str
    roll_number: str
    status: AttendanceStatus
    confidence: float
    marked_at: datetime = Field(default_factory=datetime.utcnow)
    source_frame: Optional[int] = None


class AttendanceSession(Document):
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    class_name: Optional[str] = None
    date: datetime = Field(default_factory=datetime.utcnow)
    media_path: Optional[str] = None
    media_type: str = "image"           # "image" | "video"
    status: str = "pending"             # pending | processing | completed | failed
    records: List[AttendanceRecord] = []
    total_students: int = 0
    present_count: int = 0
    absent_count: int = 0
    review_count: int = 0
    processing_progress: float = 0.0
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None

    class Settings:
        name = "attendance_sessions"
        indexes = ["session_id", "date"]
