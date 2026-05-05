from beanie import Document
from pydantic import Field
from typing import Optional
from datetime import datetime
import uuid
from enum import Enum


class ReviewStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REASSIGNED = "reassigned"


class ReviewItem(Document):
    review_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    face_crop_path: str                 # saved cropped face image
    suggested_student_id: Optional[str] = None
    suggested_student_name: Optional[str] = None
    confidence: float = 0.0
    second_best_id: Optional[str] = None
    second_best_name: Optional[str] = None
    second_confidence: float = 0.0
    frame_index: Optional[int] = None
    bbox: Optional[list] = None         # [x1, y1, x2, y2]
    status: ReviewStatus = ReviewStatus.PENDING
    admin_action_by: Optional[str] = None
    assigned_student_id: Optional[str] = None
    reason: Optional[str] = None        # "low_conf" | "low_margin" | "quality"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    resolved_at: Optional[datetime] = None

    class Settings:
        name = "review_queue"
        indexes = ["session_id", "status", "review_id"]
