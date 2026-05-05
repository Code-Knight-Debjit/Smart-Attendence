"""
Attendance Processor
====================
Orchestrates:
- Image or video input
- Quality gating
- Face pipeline
- Recognition engine
- Review queue population
- Attendance session updating
"""

import cv2
import numpy as np
import logging
import os
import uuid
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

from app.core.config import settings
from app.models.attendance import AttendanceSession, AttendanceRecord, AttendanceStatus
from app.models.review import ReviewItem, ReviewStatus
from app.models.student import Student
from app.services.face_pipeline import (
    process_frame,
    sample_frames_from_video,
    extract_embeddings_from_image,
)
from app.services.faiss_manager import faiss_manager
from app.services.recognition_engine import (
    recognize_face,
    VideoRecognitionEngine,
    RecognitionResult,
)

logger = logging.getLogger(__name__)

FACES_DIR = Path(settings.FACES_DIR)
FACES_DIR.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

async def _load_student_lookup() -> Dict[str, str]:
    """student_id → name lookup from DB."""
    students = await Student.find(Student.is_active == True).to_list()
    return {s.student_id: s.name for s in students}


def _save_face_crop(crop: np.ndarray, prefix: str = "face") -> str:
    """Save a face crop to disk, return relative path."""
    filename = f"{prefix}_{uuid.uuid4().hex[:8]}.jpg"
    save_path = FACES_DIR / filename
    cv2.imwrite(str(save_path), crop)
    return str(save_path)


async def _create_review_item(
    session_id: str,
    result: RecognitionResult,
    crop: np.ndarray,
    bbox: tuple,
    frame_idx: Optional[int],
    reason: str,
    second_name: Optional[str] = None,
) -> ReviewItem:
    face_path = _save_face_crop(crop, prefix=f"review_{session_id[:8]}")
    # Convert bbox to plain Python ints — numpy int32/int64 are not JSON serializable
    bbox_list = [int(x) for x in bbox]
    item = ReviewItem(
        session_id=session_id,
        face_crop_path=face_path,
        suggested_student_id=result.student_id,
        suggested_student_name=result.student_name,
        confidence=float(result.confidence),
        second_best_id=result.second_student_id,
        second_best_name=second_name,
        second_confidence=float(result.second_confidence),
        frame_index=int(frame_idx) if frame_idx is not None else None,
        bbox=bbox_list,
        reason=reason,
    )
    await item.insert()
    return item


# ------------------------------------------------------------------
# Image processing
# ------------------------------------------------------------------

async def process_image_attendance(
    session: AttendanceSession, image_path: str
) -> AttendanceSession:
    """Process a single image for attendance."""
    student_lookup = await _load_student_lookup()
    all_students = await Student.find(Student.is_active == True).to_list()

    image_bgr = cv2.imread(image_path)
    if image_bgr is None:
        raise ValueError(f"Cannot read image: {image_path}")

    detected_faces = process_frame(image_bgr)
    session.processing_progress = 30.0
    await session.save()

    present_students: Dict[str, float] = {}   # student_id → confidence
    review_count = 0

    for face in detected_faces:
        # Quality gate failed → straight to review
        if not face.quality_ok or face.embedding is None:
            if face.crop is not None and face.crop.size > 0:
                dummy_result = RecognitionResult(
                    student_id=None,
                    student_name=None,
                    confidence=0.0,
                    second_student_id=None,
                    second_confidence=0.0,
                    normalized_margin=0.0,
                    decision="unknown",
                    reason="quality_failed",
                )
                await _create_review_item(
                    session_id=session.session_id,
                    result=dummy_result,
                    crop=face.crop,
                    bbox=face.bbox,
                    frame_idx=None,
                    reason="quality",
                )
                review_count += 1
            continue

        result = recognize_face(face.embedding, student_lookup)

        if result.decision == "present":
            sid = result.student_id
            if sid not in present_students or result.confidence > present_students[sid]:
                present_students[sid] = result.confidence

        elif result.decision == "review":
            await _create_review_item(
                session_id=session.session_id,
                result=result,
                crop=face.crop,
                bbox=face.bbox,
                frame_idx=None,
                reason="low_conf_or_margin",
            )
            review_count += 1

    # Build attendance records
    records: List[AttendanceRecord] = []
    for student in all_students:
        if student.student_id in present_students:
            records.append(
                AttendanceRecord(
                    student_id=student.student_id,
                    student_name=student.name,
                    roll_number=student.roll_number,
                    status=AttendanceStatus.PRESENT,
                    confidence=present_students[student.student_id],
                )
            )
        else:
            records.append(
                AttendanceRecord(
                    student_id=student.student_id,
                    student_name=student.name,
                    roll_number=student.roll_number,
                    status=AttendanceStatus.ABSENT,
                    confidence=0.0,
                )
            )

    session.records = records
    session.present_count = len(present_students)
    session.absent_count = len(all_students) - len(present_students)
    session.review_count = review_count
    session.total_students = len(all_students)
    session.status = "completed"
    session.processing_progress = 100.0
    session.completed_at = datetime.utcnow()
    await session.save()

    logger.info(
        f"Session {session.session_id}: {session.present_count} present, "
        f"{session.absent_count} absent, {review_count} in review"
    )
    return session


# ------------------------------------------------------------------
# Video processing
# ------------------------------------------------------------------

async def process_video_attendance(
    session: AttendanceSession, video_path: str
) -> AttendanceSession:
    """Process a video file for attendance."""
    student_lookup = await _load_student_lookup()
    all_students = await Student.find(Student.is_active == True).to_list()

    # Sample frames
    frames = sample_frames_from_video(video_path, settings.FRAME_SAMPLE_INTERVAL)
    if not frames:
        raise ValueError("No frames could be sampled from video")

    engine = VideoRecognitionEngine(student_lookup)
    total_frames = len(frames)
    review_count = 0

    for i, (frame_idx, frame_bgr) in enumerate(frames):
        detected_faces = process_frame(frame_bgr)

        for face in detected_faces:
            if not face.quality_ok or face.embedding is None:
                if face.crop is not None and face.crop.size > 0:
                    dummy = RecognitionResult(
                        student_id=None, student_name=None, confidence=0.0,
                        second_student_id=None, second_confidence=0.0,
                        normalized_margin=0.0, decision="unknown",
                        reason="quality_failed",
                    )
                    await _create_review_item(
                        session_id=session.session_id,
                        result=dummy,
                        crop=face.crop,
                        bbox=face.bbox,
                        frame_idx=frame_idx,
                        reason="quality",
                    )
                    review_count += 1
                continue

            engine.process_face(face.embedding)

        # Update progress
        session.processing_progress = 20.0 + (i / total_frames) * 70.0
        await session.save()

    # Finalise temporal consistency
    confirmed, still_review = engine.finalize()

    # Handle still-review faces (need crop – re-process last frame containing them)
    # We store review items from what we collected during processing above.
    # still_review are result objects; create review items for them.
    for result in still_review:
        if result.student_id:
            placeholder_crop = np.zeros((112, 112, 3), dtype=np.uint8)
            await _create_review_item(
                session_id=session.session_id,
                result=result,
                crop=placeholder_crop,
                bbox=(0, 0, 112, 112),
                frame_idx=None,
                reason="temporal_not_confirmed",
            )
            review_count += 1

    # Build attendance records
    records: List[AttendanceRecord] = []
    for student in all_students:
        sid = student.student_id
        if sid in confirmed:
            records.append(
                AttendanceRecord(
                    student_id=sid,
                    student_name=student.name,
                    roll_number=student.roll_number,
                    status=AttendanceStatus.PRESENT,
                    confidence=confirmed[sid],
                )
            )
        else:
            records.append(
                AttendanceRecord(
                    student_id=sid,
                    student_name=student.name,
                    roll_number=student.roll_number,
                    status=AttendanceStatus.ABSENT,
                    confidence=0.0,
                )
            )

    session.records = records
    session.present_count = len(confirmed)
    session.absent_count = len(all_students) - len(confirmed)
    session.review_count = review_count
    session.total_students = len(all_students)
    session.status = "completed"
    session.processing_progress = 100.0
    session.completed_at = datetime.utcnow()
    await session.save()

    logger.info(
        f"Video session {session.session_id}: {session.present_count} present, "
        f"{session.absent_count} absent, {review_count} in review"
    )
    return session
