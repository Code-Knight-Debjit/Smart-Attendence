from beanie import Document
from pydantic import Field
from typing import Optional
from datetime import datetime
import uuid
from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    STUDENT = "student"


class User(Document):
    user_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    username: str                          # roll_number for students, chosen for admin
    email: Optional[str] = None
    hashed_password: str
    role: UserRole = UserRole.STUDENT
    student_id: Optional[str] = None       # linked Student document id
    must_change_password: bool = True      # True on first login
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_login: Optional[datetime] = None

    class Settings:
        name = "users"
        indexes = ["user_id", "username", "role"]
