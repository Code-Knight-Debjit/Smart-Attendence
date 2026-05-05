from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

from app.models.user import User, UserRole
from app.services.auth_service import (
    hash_password, verify_password, create_access_token,
    get_current_user, require_admin,
)

router = APIRouter(prefix="/auth", tags=["auth"])


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class CreateAdminRequest(BaseModel):
    username: str
    password: str
    email: Optional[str] = None


# ------------------------------------------------------------------
# Login
# ------------------------------------------------------------------

@router.post("/login")
async def login(req: LoginRequest):
    user = await User.find_one(User.username == req.username.strip())
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(401, "Invalid username or password")
    if not user.is_active:
        raise HTTPException(403, "Account is deactivated")

    user.last_login = datetime.utcnow()
    await user.save()

    token = create_access_token(user.user_id, user.role, user.must_change_password)
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "must_change_password": user.must_change_password,
        "user_id": user.user_id,
        "username": user.username,
        "student_id": user.student_id,
    }


# ------------------------------------------------------------------
# Current user info
# ------------------------------------------------------------------

@router.get("/me")
async def me(current_user: User = Depends(get_current_user)):
    return {
        "user_id": current_user.user_id,
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role,
        "must_change_password": current_user.must_change_password,
        "student_id": current_user.student_id,
        "last_login": current_user.last_login,
    }


# ------------------------------------------------------------------
# Change password (enforced on first login)
# ------------------------------------------------------------------

@router.post("/change-password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
):
    if not verify_password(req.current_password, current_user.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if len(req.new_password) < 6:
        raise HTTPException(400, "New password must be at least 6 characters")

    current_user.hashed_password = hash_password(req.new_password)
    current_user.must_change_password = False
    await current_user.save()

    token = create_access_token(current_user.user_id, current_user.role, False)
    return {"success": True, "access_token": token, "message": "Password changed successfully"}


# ------------------------------------------------------------------
# Create admin (only callable by existing admin or if no admin exists)
# ------------------------------------------------------------------

@router.post("/create-admin")
async def create_admin(req: CreateAdminRequest):
    # Allow if no admin exists yet (bootstrap), otherwise require admin auth
    existing_admin = await User.find_one(User.role == UserRole.ADMIN)
    if existing_admin:
        raise HTTPException(
            403,
            "An admin already exists. Use admin panel to create more admins."
        )

    existing = await User.find_one(User.username == req.username)
    if existing:
        raise HTTPException(409, "Username already taken")

    admin = User(
        username=req.username,
        email=req.email,
        hashed_password=hash_password(req.password),
        role=UserRole.ADMIN,
        must_change_password=False,
    )
    await admin.insert()
    return {"success": True, "message": f"Admin '{req.username}' created"}


# ------------------------------------------------------------------
# Admin: list all users
# ------------------------------------------------------------------

@router.get("/users")
async def list_users(admin: User = Depends(require_admin)):
    users = await User.find().to_list()
    return [
        {
            "user_id": u.user_id,
            "username": u.username,
            "role": u.role,
            "student_id": u.student_id,
            "must_change_password": u.must_change_password,
            "is_active": u.is_active,
            "last_login": u.last_login,
        }
        for u in users
    ]


# ------------------------------------------------------------------
# Admin: deactivate user
# ------------------------------------------------------------------

@router.patch("/users/{user_id}/deactivate")
async def deactivate_user(user_id: str, admin: User = Depends(require_admin)):
    user = await User.find_one(User.user_id == user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.user_id == admin.user_id:
        raise HTTPException(400, "Cannot deactivate yourself")
    user.is_active = False
    await user.save()
    return {"success": True}
