from fastapi import APIRouter, File, Form, UploadFile, HTTPException, Depends
from typing import List, Optional
from datetime import datetime
import aiofiles, os, uuid, cv2, numpy as np, logging

from app.models.student import Student
from app.models.user import User, UserRole
from app.services.faiss_manager import faiss_manager
from app.services.face_pipeline import extract_embeddings_from_image
from app.services.auth_service import require_admin, hash_password, generate_first_password
from app.core.config import settings

router = APIRouter(prefix="/students", tags=["students"])
logger = logging.getLogger(__name__)

UPLOAD_DIR = settings.UPLOAD_DIR
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/register", summary="[ADMIN] Register student + create login account")
async def register_student(
    name: str = Form(...),
    roll_number: str = Form(...),
    email: Optional[str] = Form(None),
    images: List[UploadFile] = File(...),
    admin: User = Depends(require_admin),   # ADMIN ONLY
):
    if len(roll_number) < 5:
        raise HTTPException(400, "Roll number must be at least 5 characters")
    if len(images) < 1:
        raise HTTPException(400, "At least 1 face image required")
    if len(images) > 10:
        raise HTTPException(400, "Maximum 10 face images allowed")

    existing = await Student.find_one(Student.roll_number == roll_number)
    if existing:
        raise HTTPException(409, f"Student with roll number '{roll_number}' already exists")

    student_id = str(uuid.uuid4())
    student_dir = os.path.join(UPLOAD_DIR, "students", student_id)
    os.makedirs(student_dir, exist_ok=True)

    photo_paths, all_embeddings = [], []

    for img_file in images:
        ext = os.path.splitext(img_file.filename or "face.jpg")[1] or ".jpg"
        save_path = os.path.join(student_dir, f"{uuid.uuid4().hex}{ext}")
        async with aiofiles.open(save_path, "wb") as f:
            await f.write(await img_file.read())
        photo_paths.append(save_path)

        img_data = cv2.imread(save_path)
        if img_data is None:
            logger.warning(f"Could not read {save_path}")
            continue

        embs = extract_embeddings_from_image(img_data)
        logger.info(f"Extracted {len(embs)} embedding(s) from {img_file.filename}")
        all_embeddings.extend(embs)

    if not all_embeddings:
        raise HTTPException(
            422,
            "No face embeddings extracted. Ensure images contain clear, front-facing faces."
        )

    embedding_matrix = np.stack(all_embeddings, axis=0)
    assigned_rows = faiss_manager.add_embeddings(student_id, embedding_matrix)

    student = Student(
        student_id=student_id,
        name=name,
        roll_number=roll_number,
        email=email,
        photo_paths=photo_paths,
        embedding_count=len(all_embeddings),
        faiss_indices=assigned_rows,
    )
    await student.insert()

    # Auto-create student login account
    first_password = generate_first_password(name, roll_number)
    existing_user = await User.find_one(User.username == roll_number)
    if not existing_user:
        user = User(
            username=roll_number,
            email=email,
            hashed_password=hash_password(first_password),
            role=UserRole.STUDENT,
            student_id=student_id,
            must_change_password=True,
        )
        await user.insert()
        logger.info(f"Created login for {roll_number} (first_password: {first_password})")

    return {
        "success": True,
        "student_id": student_id,
        "name": name,
        "roll_number": roll_number,
        "embeddings_extracted": len(all_embeddings),
        "faiss_index_size": faiss_manager.total_embeddings(),
        "login": {
            "username": roll_number,
            "first_password": first_password,
            "note": "Student must change password on first login",
        },
    }


@router.get("/", summary="[ADMIN] List all students")
async def list_students(
    skip: int = 0, limit: int = 100,
    admin: User = Depends(require_admin),
):
    students = await Student.find(Student.is_active == True).skip(skip).limit(limit).to_list()
    total = await Student.find(Student.is_active == True).count()
    return {
        "total": total,
        "students": [
            {
                "student_id": s.student_id,
                "name": s.name,
                "roll_number": s.roll_number,
                "email": s.email,
                "embedding_count": s.embedding_count,
                "created_at": s.created_at,
            }
            for s in students
        ],
    }


@router.get("/system/faiss-stats", summary="[ADMIN] FAISS index stats")
async def faiss_stats(admin: User = Depends(require_admin)):
    return {
        "total_embeddings": faiss_manager.total_embeddings(),
        "total_students_indexed": faiss_manager.student_count(),
        "thresholds": {
            "HIGH_CONF": settings.HIGH_CONF,
            "LOW_CONF": settings.LOW_CONF,
            "MARGIN_THRESH": settings.MARGIN_THRESH,
            "MIN_FACE_SIZE": settings.MIN_FACE_SIZE,
            "BLUR_THRESH": settings.BLUR_THRESH,
        }
    }


@router.get("/{student_id}", summary="[ADMIN] Get student details")
async def get_student(student_id: str, admin: User = Depends(require_admin)):
    student = await Student.find_one(Student.student_id == student_id)
    if not student:
        raise HTTPException(404, "Student not found")
    return student


@router.delete("/{student_id}", summary="[ADMIN] Remove student")
async def delete_student(student_id: str, admin: User = Depends(require_admin)):
    student = await Student.find_one(Student.student_id == student_id)
    if not student:
        raise HTTPException(404, "Student not found")
    faiss_manager.remove_student(student_id)
    student.is_active = False
    student.updated_at = datetime.utcnow()
    await student.save()
    # Deactivate user account too
    user = await User.find_one(User.student_id == student_id)
    if user:
        user.is_active = False
        await user.save()
    return {"success": True, "message": f"Student {student_id} removed"}
