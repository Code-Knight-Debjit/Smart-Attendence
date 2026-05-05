from fastapi import APIRouter, File, Form, UploadFile, HTTPException, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse
from typing import Optional
from datetime import datetime
import aiofiles, os, uuid, logging, io
import pandas as pd

from app.models.attendance import AttendanceSession, AttendanceStatus
from app.models.user import User, UserRole
from app.services.attendance_processor import process_image_attendance, process_video_attendance
from app.services.auth_service import require_admin, get_current_user
from app.core.config import settings

router = APIRouter(prefix="/attendance", tags=["attendance"])
logger = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
os.makedirs(os.path.join(settings.UPLOAD_DIR, "media"), exist_ok=True)


# ------------------------------------------------------------------
# Upload + process (ADMIN ONLY)
# ------------------------------------------------------------------

@router.post("/upload", summary="[ADMIN] Upload image/video and process attendance")
async def upload_and_process(
    background_tasks: BackgroundTasks,
    class_name: Optional[str] = Form(None),
    media: UploadFile = File(...),
    admin: User = Depends(require_admin),
):
    ext = os.path.splitext(media.filename or "upload.jpg")[1].lower()
    media_type = "video" if ext in VIDEO_EXTS else "image"

    save_filename = f"{uuid.uuid4().hex}{ext}"
    save_path = os.path.join(settings.UPLOAD_DIR, "media", save_filename)
    async with aiofiles.open(save_path, "wb") as f:
        await f.write(await media.read())

    session = AttendanceSession(
        class_name=class_name,
        media_path=save_path,
        media_type=media_type,
        status="pending",
    )
    await session.insert()

    if media_type == "image":
        background_tasks.add_task(_run_image, session.session_id, save_path)
    else:
        background_tasks.add_task(_run_video, session.session_id, save_path)

    return {"session_id": session.session_id, "media_type": media_type, "status": "processing_started"}


async def _run_image(session_id, path):
    session = await AttendanceSession.find_one(AttendanceSession.session_id == session_id)
    if not session: return
    try:
        session.status = "processing"
        await session.save()
        await process_image_attendance(session, path)
    except Exception as e:
        logger.error(f"Image processing failed for {session_id}: {e}", exc_info=True)
        session.status = "failed"
        session.error_message = str(e)
        await session.save()


async def _run_video(session_id, path):
    session = await AttendanceSession.find_one(AttendanceSession.session_id == session_id)
    if not session: return
    try:
        session.status = "processing"
        await session.save()
        await process_video_attendance(session, path)
    except Exception as e:
        logger.error(f"Video processing failed for {session_id}: {e}", exc_info=True)
        session.status = "failed"
        session.error_message = str(e)
        await session.save()


# ------------------------------------------------------------------
# Get session (admin sees all details, student sees own record)
# ------------------------------------------------------------------

@router.get("/session/{session_id}")
async def get_session(session_id: str, current_user: User = Depends(get_current_user)):
    session = await AttendanceSession.find_one(AttendanceSession.session_id == session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    records = session.records
    if current_user.role == UserRole.STUDENT:
        # Student can only see their own record
        records = [r for r in records if r.student_id == current_user.student_id]

    return {
        "session_id": session.session_id,
        "class_name": session.class_name,
        "date": session.date,
        "media_type": session.media_type,
        "status": session.status,
        "processing_progress": session.processing_progress,
        "total_students": session.total_students,
        "present_count": session.present_count,
        "absent_count": session.absent_count,
        "review_count": session.review_count,
        "error_message": session.error_message,
        "completed_at": session.completed_at,
        "records": [
            {
                "student_id": r.student_id,
                "student_name": r.student_name,
                "roll_number": r.roll_number,
                "status": r.status,
                "confidence": round(r.confidence, 4) if current_user.role == UserRole.ADMIN else None,
                "marked_at": r.marked_at,
            }
            for r in records
        ],
    }


# ------------------------------------------------------------------
# List sessions
# ------------------------------------------------------------------

@router.get("/sessions")
async def list_sessions(
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
):
    sessions = (
        await AttendanceSession.find()
        .sort(-AttendanceSession.date)
        .skip(skip)
        .limit(limit)
        .to_list()
    )
    return {
        "total": await AttendanceSession.count(),
        "sessions": [
            {
                "session_id": s.session_id,
                "class_name": s.class_name,
                "date": s.date,
                "status": s.status,
                "media_type": s.media_type,
                "present_count": s.present_count,
                "absent_count": s.absent_count,
                "review_count": s.review_count,
                "total_students": s.total_students,
            }
            for s in sessions
        ],
    }


# ------------------------------------------------------------------
# Rename session (ADMIN ONLY)
# ------------------------------------------------------------------

@router.patch("/session/{session_id}/rename", summary="[ADMIN] Rename a session")
async def rename_session(
    session_id: str,
    class_name: str,
    admin: User = Depends(require_admin),
):
    session = await AttendanceSession.find_one(AttendanceSession.session_id == session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    session.class_name = class_name.strip()
    await session.save()
    return {"success": True, "session_id": session_id, "class_name": session.class_name}


# ------------------------------------------------------------------
# CSV Export (ADMIN ONLY)
# ------------------------------------------------------------------

@router.get("/session/{session_id}/export-csv")
async def export_csv(session_id: str, admin: User = Depends(require_admin)):
    session = await AttendanceSession.find_one(AttendanceSession.session_id == session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if session.status != "completed":
        raise HTTPException(400, "Session not yet completed")

    rows = [
        {
            "Roll Number": r.roll_number,
            "Name": r.student_name,
            "Status": r.status.value.upper(),
            "Confidence": round(r.confidence, 4) if r.confidence else "",
            "Marked At": r.marked_at.strftime("%Y-%m-%d %H:%M:%S") if r.marked_at else "",
        }
        for r in session.records
    ]
    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    buf.seek(0)
    filename = f"attendance_{session.class_name or session_id}_{session.date.strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        io.BytesIO(buf.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ------------------------------------------------------------------
# Student: view own attendance across all sessions
# ------------------------------------------------------------------

@router.get("/my-attendance", summary="[STUDENT] View own attendance history")
async def my_attendance(current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.STUDENT or not current_user.student_id:
        raise HTTPException(403, "Only students can access this endpoint")

    sessions = await AttendanceSession.find(
        AttendanceSession.status == "completed"
    ).sort(-AttendanceSession.date).to_list()

    result = []
    for s in sessions:
        my_record = next(
            (r for r in s.records if r.student_id == current_user.student_id), None
        )
        result.append({
            "session_id": s.session_id,
            "class_name": s.class_name or "Untitled Session",
            "date": s.date,
            "status": my_record.status if my_record else "absent",
        })

    present = sum(1 for r in result if r["status"] == "present")
    return {
        "total_sessions": len(result),
        "present": present,
        "absent": len(result) - present,
        "attendance_percentage": round(present / len(result) * 100, 1) if result else 0,
        "sessions": result,
    }
