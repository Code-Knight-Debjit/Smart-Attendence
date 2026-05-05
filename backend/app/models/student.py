from beanie import Document
from pydantic import Field
from typing import List, Optional
from datetime import datetime
import uuid


class Student(Document):
    student_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    roll_number: str
    email: Optional[str] = None
    photo_paths: List[str] = []
    embedding_count: int = 0
    faiss_indices: List[int] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    is_active: bool = True

    class Settings:
        name = "students"
        indexes = ["student_id", "roll_number"]
