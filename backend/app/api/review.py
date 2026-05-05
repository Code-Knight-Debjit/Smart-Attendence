from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import logging
import cv2
import numpy as np

from app.models.review import ReviewItem, ReviewStatus
from app.models.attendance import AttendanceSession, AttendanceRecord, AttendanceStatus
from app.models.student import Student
from app.services.faiss_manager import faiss_manager
from app.services.face_pipeline import extract_embeddings_from_image

router = APIRouter(prefix="/review", tags=["review"])
logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class ReviewActionRequest(BaseModel):
    action: str                           # "approve" | "reject" | "reassign"
    student_id: Optional[str] = None      # required for "reassign"
    admin_id: Optional[str] = "admin"


# ------------------------------------------------------------------
# Get review queue
# ------------------------------------------------------------------

@router.get("/queue", summary="Get all pending review items")
async def get_review_queue(session_id: Optional[str] = None, skip: int = 0, limit: int = 50):
    query = ReviewItem.find(ReviewItem.status == ReviewStatus.PENDING)
    if session_id:
        query = ReviewItem.find(
            ReviewItem.session_id == session_id,
            ReviewItem.status == ReviewStatus.PENDING,
        )

    items = await query.skip(skip).limit(limit).to_list()
    total = await ReviewItem.find(ReviewItem.status == ReviewStatus.PENDING).count()

    return {
        "total_pending": total,
        "items": [
            {
                "review_id": item.review_id,
                "session_id": item.session_id,
                "face_crop_url": f"/review/face-image/{item.review_id}",
                "suggested_student_id": item.suggested_student_id,
                "suggested_student_name": item.suggested_student_name,
                "confidence": round(item.confidence, 4),
                "second_best_id": item.second_best_id,
                "second_best_name": item.second_best_name,
                "second_confidence": round(item.second_confidence, 4),
                "frame_index": item.frame_index,
                "bbox": item.bbox,
                "reason": item.reason,
                "created_at": item.created_at,
            }
            for item in items
        ],
    }


# ------------------------------------------------------------------
# Serve face crop image
# ------------------------------------------------------------------

@router.get("/face-image/{review_id}", summary="Serve the cropped face image for a review item")
async def get_face_image(review_id: str):
    item = await ReviewItem.find_one(ReviewItem.review_id == review_id)
    if not item:
        raise HTTPException(404, "Review item not found")
    return FileResponse(item.face_crop_path, media_type="image/jpeg")


# ------------------------------------------------------------------
# Perform review action
# ------------------------------------------------------------------

@router.post("/{review_id}/action", summary="Approve, reject, or reassign a review item")
async def review_action(review_id: str, request: ReviewActionRequest):
    item = await ReviewItem.find_one(ReviewItem.review_id == review_id)
    if not item:
        raise HTTPException(404, "Review item not found")
    if item.status != ReviewStatus.PENDING:
        raise HTTPException(400, f"Item already resolved: {item.status}")

    action = request.action.lower()

    if action == "approve":
        if not item.suggested_student_id:
            raise HTTPException(400, "No suggested student to approve")

        await _mark_present_in_session(
            item.session_id, item.suggested_student_id, item.confidence
        )
        await _add_crop_to_embeddings(item, item.suggested_student_id)
        item.status = ReviewStatus.APPROVED
        item.assigned_student_id = item.suggested_student_id

    elif action == "reject":
        item.status = ReviewStatus.REJECTED

    elif action == "reassign":
        if not request.student_id:
            raise HTTPException(400, "student_id required for reassign")

        student = await Student.find_one(Student.student_id == request.student_id)
        if not student:
            raise HTTPException(404, f"Student {request.student_id} not found")

        await _mark_present_in_session(
            item.session_id, request.student_id, item.confidence
        )
        # For reassign: human confirmed the correct identity — highest value embedding to add
        await _add_crop_to_embeddings(item, request.student_id)
        item.status = ReviewStatus.REASSIGNED
        item.assigned_student_id = request.student_id

    else:
        raise HTTPException(400, f"Unknown action: {action}. Use approve/reject/reassign")

    item.admin_action_by = request.admin_id
    item.resolved_at = datetime.utcnow()
    await item.save()

    return {"success": True, "review_id": review_id, "action": action}


# ------------------------------------------------------------------
# Helper: extract embedding from face crop and add to FAISS + Student
# ------------------------------------------------------------------

async def _add_crop_to_embeddings(item: ReviewItem, student_id: str):
    """
    Read the saved face crop, extract ArcFace embedding, add to FAISS.
    This improves future recognition accuracy for this student.
    Skips silently if the crop is missing, unreadable, or no face is detected.
    """
    try:
        crop_bgr = cv2.imread(item.face_crop_path)
        if crop_bgr is None:
            logger.warning(f"Review crop not readable: {item.face_crop_path}")
            return

        embeddings = extract_embeddings_from_image(crop_bgr)
        if not embeddings:
            logger.info(f"No face detected in review crop for student {student_id} — skipping embedding update")
            return

        embedding_matrix = np.stack(embeddings, axis=0)
        new_rows = faiss_manager.add_embeddings(student_id, embedding_matrix)

        # Update student record in DB
        student = await Student.find_one(Student.student_id == student_id)
        if student:
            student.faiss_indices.extend(new_rows)
            student.embedding_count += len(new_rows)
            student.updated_at = datetime.utcnow()
            await student.save()

        logger.info(
            f"Added {len(new_rows)} embedding(s) from review crop to student {student_id}. "
            f"New FAISS index size: {faiss_manager.total_embeddings()}"
        )

    except Exception as e:
        # Never let embedding update break the review action
        logger.error(f"Failed to add review embedding for student {student_id}: {e}")


# ------------------------------------------------------------------
# Helper: mark a student present in a session
# ------------------------------------------------------------------

async def _mark_present_in_session(session_id: str, student_id: str, confidence: float):
    session = await AttendanceSession.find_one(
        AttendanceSession.session_id == session_id
    )
    if not session:
        return

    student = await Student.find_one(Student.student_id == student_id)
    if not student:
        return

    # Find existing record and update, or append
    updated = False
    for record in session.records:
        if record.student_id == student_id:
            record.status = AttendanceStatus.PRESENT
            record.confidence = max(record.confidence, confidence)
            record.marked_at = datetime.utcnow()
            updated = True
            break

    if not updated:
        session.records.append(
            AttendanceRecord(
                student_id=student_id,
                student_name=student.name,
                roll_number=student.roll_number,
                status=AttendanceStatus.PRESENT,
                confidence=confidence,
            )
        )

    # Recompute counts
    session.present_count = sum(
        1 for r in session.records if r.status == AttendanceStatus.PRESENT
    )
    session.absent_count = session.total_students - session.present_count
    await session.save()


# ------------------------------------------------------------------
# Batch action
# ------------------------------------------------------------------

@router.post("/batch-action", summary="Apply the same action to multiple review items")
async def batch_review_action(review_ids: list[str], action: str, student_id: Optional[str] = None):
    results = []
    for rid in review_ids:
        try:
            req = ReviewActionRequest(action=action, student_id=student_id)
            result = await review_action(rid, req)
            results.append({"review_id": rid, "success": True})
        except Exception as e:
            results.append({"review_id": rid, "success": False, "error": str(e)})
    return {"results": results}


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class ReviewActionRequest(BaseModel):
    action: str                           # "approve" | "reject" | "reassign"
    student_id: Optional[str] = None      # required for "reassign"
    admin_id: Optional[str] = "admin"


# ------------------------------------------------------------------
# Get review queue
# ------------------------------------------------------------------

@router.get("/queue", summary="Get all pending review items")
async def get_review_queue(session_id: Optional[str] = None, skip: int = 0, limit: int = 50):
    query = ReviewItem.find(ReviewItem.status == ReviewStatus.PENDING)
    if session_id:
        query = ReviewItem.find(
            ReviewItem.session_id == session_id,
            ReviewItem.status == ReviewStatus.PENDING,
        )

    items = await query.skip(skip).limit(limit).to_list()
    total = await ReviewItem.find(ReviewItem.status == ReviewStatus.PENDING).count()

    return {
        "total_pending": total,
        "items": [
            {
                "review_id": item.review_id,
                "session_id": item.session_id,
                "face_crop_url": f"/review/face-image/{item.review_id}",
                "suggested_student_id": item.suggested_student_id,
                "suggested_student_name": item.suggested_student_name,
                "confidence": round(item.confidence, 4),
                "second_best_id": item.second_best_id,
                "second_best_name": item.second_best_name,
                "second_confidence": round(item.second_confidence, 4),
                "frame_index": item.frame_index,
                "bbox": item.bbox,
                "reason": item.reason,
                "created_at": item.created_at,
            }
            for item in items
        ],
    }


# ------------------------------------------------------------------
# Serve face crop image
# ------------------------------------------------------------------

@router.get("/face-image/{review_id}", summary="Serve the cropped face image for a review item")
async def get_face_image(review_id: str):
    item = await ReviewItem.find_one(ReviewItem.review_id == review_id)
    if not item:
        raise HTTPException(404, "Review item not found")
    return FileResponse(item.face_crop_path, media_type="image/jpeg")


# ------------------------------------------------------------------
# Perform review action
# ------------------------------------------------------------------

@router.post("/{review_id}/action", summary="Approve, reject, or reassign a review item")
async def review_action(review_id: str, request: ReviewActionRequest):
    item = await ReviewItem.find_one(ReviewItem.review_id == review_id)
    if not item:
        raise HTTPException(404, "Review item not found")
    if item.status != ReviewStatus.PENDING:
        raise HTTPException(400, f"Item already resolved: {item.status}")

    action = request.action.lower()

    if action == "approve":
        if not item.suggested_student_id:
            raise HTTPException(400, "No suggested student to approve")

        await _mark_present_in_session(
            item.session_id, item.suggested_student_id, item.confidence
        )
        item.status = ReviewStatus.APPROVED
        item.assigned_student_id = item.suggested_student_id

    elif action == "reject":
        item.status = ReviewStatus.REJECTED

    elif action == "reassign":
        if not request.student_id:
            raise HTTPException(400, "student_id required for reassign")

        student = await Student.find_one(Student.student_id == request.student_id)
        if not student:
            raise HTTPException(404, f"Student {request.student_id} not found")

        await _mark_present_in_session(
            item.session_id, request.student_id, item.confidence
        )
        item.status = ReviewStatus.REASSIGNED
        item.assigned_student_id = request.student_id

    else:
        raise HTTPException(400, f"Unknown action: {action}. Use approve/reject/reassign")

    item.admin_action_by = request.admin_id
    item.resolved_at = datetime.utcnow()
    await item.save()

    return {"success": True, "review_id": review_id, "action": action}


# ------------------------------------------------------------------
# Helper: mark a student present in a session
# ------------------------------------------------------------------

async def _mark_present_in_session(session_id: str, student_id: str, confidence: float):
    session = await AttendanceSession.find_one(
        AttendanceSession.session_id == session_id
    )
    if not session:
        return

    student = await Student.find_one(Student.student_id == student_id)
    if not student:
        return

    # Find existing record and update, or append
    updated = False
    for record in session.records:
        if record.student_id == student_id:
            record.status = AttendanceStatus.PRESENT
            record.confidence = max(record.confidence, confidence)
            record.marked_at = datetime.utcnow()
            updated = True
            break

    if not updated:
        session.records.append(
            AttendanceRecord(
                student_id=student_id,
                student_name=student.name,
                roll_number=student.roll_number,
                status=AttendanceStatus.PRESENT,
                confidence=confidence,
            )
        )

    # Recompute counts
    session.present_count = sum(
        1 for r in session.records if r.status == AttendanceStatus.PRESENT
    )
    session.absent_count = session.total_students - session.present_count
    await session.save()


# ------------------------------------------------------------------
# Batch action
# ------------------------------------------------------------------

@router.post("/batch-action", summary="Apply the same action to multiple review items")
async def batch_review_action(review_ids: list[str], action: str, student_id: Optional[str] = None):
    results = []
    for rid in review_ids:
        try:
            req = ReviewActionRequest(action=action, student_id=student_id)
            result = await review_action(rid, req)
            results.append({"review_id": rid, "success": True})
        except Exception as e:
            results.append({"review_id": rid, "success": False, "error": str(e)})
    return {"results": results}
