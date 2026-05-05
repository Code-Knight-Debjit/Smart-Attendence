# Smart Attendance System — context.md
> Complete system context for continued development in any session.

---

## Stack

| Layer | Technology |
|-------|-----------|
| Backend | FastAPI (Python 3.11), Uvicorn |
| Database | MongoDB via Motor + Beanie ODM |
| Face Detection | RetinaFace (InsightFace `buffalo_l`) |
| Face Embedding | ArcFace (InsightFace `buffalo_l`) |
| Vector Search | FAISS `IndexFlatIP` (cosine similarity on L2-normed embeddings) |
| Auth | JWT (PyJWT) + bcrypt (passlib) |
| Frontend | React 18 + Vite + TailwindCSS + TanStack Query |
| Deployment | Docker Compose (CPU + GPU variants) |

---

## Architecture Overview

```
Browser (React)
    │
    ▼
Nginx (port 80) ──proxy /api/v1──▶ FastAPI (port 8000)
                                        │
                    ┌───────────────────┼───────────────────┐
                    ▼                   ▼                   ▼
              MongoDB             FAISS Index          /uploads /faces
           (students,           (in-memory +          (face crops,
           sessions,            persisted to          registration
           users,               faiss_store/)         images)
           review_queue)
```

---

## Face Recognition Pipeline (CRITICAL)

### Root causes of original failure
1. `HIGH_CONF=0.75` — ArcFace cosine similarity rarely reaches 0.75 on real photos
2. `LOW_CONF=0.50` — meant everything went to review
3. `MIN_FACE_SIZE=2500` (50×50px) — too strict, small classroom faces rejected
4. `BLUR_THRESH=80.0` — Laplacian variance of 80 is very strict; classroom photos fail

### Fixed thresholds (in `config.py` and `.env`)
```
HIGH_CONF    = 0.45   # auto-PRESENT if cosine similarity ≥ this
LOW_CONF     = 0.28   # send to REVIEW if cosine similarity ≥ this
MARGIN_THRESH= 0.03   # normalised margin between best and 2nd-best student
MIN_FACE_SIZE= 900    # 30×30 px minimum bounding box area
BLUR_THRESH  = 30.0   # Laplacian variance minimum
```

### Pipeline steps
```
Input image (BGR)
    │
    ▼
RetinaFace detection (InsightFace buffalo_l)
    │  → det_score, bbox
    ▼
Quality Gate
    │  face_size = (x2-x1)*(y2-y1)
    │  blur_score = Laplacian variance of grayscale crop
    │  FAIL → send to review queue directly
    ▼
ArcFace embedding (InsightFace buffalo_l)
    │  → normed_embedding (512-dim float32, already L2-normalised)
    │  SAME pipeline at registration AND recognition → no mismatch
    ▼
FAISS IndexFlatIP search (top_k=10)
    │  → list of (student_id, cosine_similarity) pairs
    ▼
Identity-aware aggregation
    │  → group scores by student_id
    ▼
Top-2 smoothing per student
    │  smoothed = 0.7*top1 + 0.3*top2
    ▼
Best vs Second-best
    │  margin = (best - second) / max(best, 1e-6)
    ▼
Decision
    │  score >= HIGH_CONF and margin >= MARGIN_THRESH → PRESENT
    │  score >= LOW_CONF                               → REVIEW
    │  else                                            → UNKNOWN
```

### Key invariant
`insightface.app.get(image_bgr)` is called identically at both registration
(`extract_embeddings_from_image`) and recognition (`process_frame`).
`face.normed_embedding` is L2-normalised by InsightFace internally.
**Do NOT convert BGR→RGB** — InsightFace expects BGR natively.

---

## Authentication & RBAC

### Roles
| Role | Permissions |
|------|------------|
| `admin` | All operations: register students, upload media, view all sessions, review queue, rename sessions, export CSV |
| `student` | View own attendance only (`/my-attendance`, `/attendance/session/:id` filtered to own record) |

### First Login Flow
1. Admin registers student with name + roll_number
2. System auto-generates password: `first3(name) + last5(roll_number)`
   - Example: name=`Rahul`, roll=`CS20234` → password=`Rah20234`
3. `must_change_password = True` in DB
4. On login, JWT contains `must_change_password: true`
5. Frontend intercepts and redirects to `/change-password`
6. After change, `must_change_password = False`, new JWT issued

### JWT payload
```json
{
  "sub": "user_id",
  "role": "admin|student",
  "must_change_password": false,
  "exp": 1234567890,
  "iat": 1234567890
}
```

### Backend enforcement
All admin routes use `Depends(require_admin)`.
Student-facing routes use `Depends(get_current_user)` with role check in handler.
**Security is enforced at backend middleware level, NOT frontend.**

---

## API Routes

### Auth
```
POST  /api/v1/auth/login              { username, password } → { access_token, role, must_change_password }
GET   /api/v1/auth/me                 → current user info
POST  /api/v1/auth/change-password    { current_password, new_password }
POST  /api/v1/auth/create-admin       { username, password } (only if no admin exists)
GET   /api/v1/auth/users              [ADMIN] list all users
PATCH /api/v1/auth/users/{id}/deactivate [ADMIN]
```

### Students (ADMIN ONLY)
```
POST   /api/v1/students/register           multipart: name, roll_number, images[]
GET    /api/v1/students/                   list students
GET    /api/v1/students/{id}               get student
DELETE /api/v1/students/{id}               remove student + FAISS entries
GET    /api/v1/students/system/faiss-stats current thresholds + index size
```

### Attendance
```
POST  /api/v1/attendance/upload              [ADMIN] upload image/video → async processing
GET   /api/v1/attendance/session/{id}        [ALL]  admin sees all, student sees own record only
GET   /api/v1/attendance/sessions            [ALL]  list sessions
PATCH /api/v1/attendance/session/{id}/rename [ADMIN] rename session
GET   /api/v1/attendance/session/{id}/export-csv [ADMIN]
GET   /api/v1/attendance/my-attendance       [STUDENT] own history + stats
```

### Review (ADMIN ONLY)
```
GET  /api/v1/review/queue              pending review items
GET  /api/v1/review/face-image/{id}    serve face crop image
POST /api/v1/review/{id}/action        { action: approve|reject|reassign, student_id? }
POST /api/v1/review/batch-action       batch resolve
```

---

## Database Models

### User
```python
user_id, username, email, hashed_password, role (admin|student),
student_id (link), must_change_password, is_active, created_at, last_login
```

### Student
```python
student_id, name, roll_number, email, photo_paths[],
embedding_count, faiss_indices[], created_at, updated_at, is_active
```

### AttendanceSession
```python
session_id, class_name, date, media_path, media_type (image|video),
status (pending|processing|completed|failed), records[AttendanceRecord],
present_count, absent_count, review_count, total_students,
processing_progress, error_message, completed_at
```

### AttendanceRecord (embedded in Session)
```python
student_id, student_name, roll_number, status (present|absent|review|unknown),
confidence, marked_at, source_frame
```

### ReviewItem
```python
review_id, session_id, face_crop_path, suggested_student_id, suggested_student_name,
confidence, second_best_id, second_best_name, second_confidence,
frame_index, bbox[], status (pending|approved|rejected|reassigned),
admin_action_by, assigned_student_id, reason, created_at, resolved_at
```

---

## FAISS Index

- **Type**: `IndexFlatIP` (inner product = cosine on L2-normalised vectors)
- **Dimension**: 512 (ArcFace output)
- **Storage**: `faiss_store/index.bin` + `faiss_store/mapping.pkl`
- **Mapping**: `faiss_row_index → student_id`
- **Thread safety**: `threading.RLock`
- **Delete**: Rebuild index via `index.reconstruct(row)` per remaining row

### Important
- Embeddings are stored **individually** (never averaged)
- All embeddings are L2-normalised before insertion
- Reviewed/corrected face crops are added back to FAISS to improve future accuracy

---

## Frontend Pages

| Route | Role | Page |
|-------|------|------|
| `/login` | All | Login form |
| `/change-password` | All (forced) | Password change |
| `/` | Admin | Dashboard (upload + stats) |
| `/register` | Admin | Register student with face images |
| `/students` | Admin | Student list + delete |
| `/sessions` | Admin | Session list + rename |
| `/sessions/:id` | Admin | Session result + CSV export |
| `/review` | Admin | Face review queue |
| `/my-attendance` | Student | Own attendance history |

---

## Environment Variables

```env
PORT=8000
DATABASE_URL=mongodb://localhost:27017
JWT_SECRET=<long random string>
JWT_EXPIRE_MINUTES=480
FACE_MATCH_THRESHOLD=0.45
HIGH_CONF=0.45
LOW_CONF=0.28
MARGIN_THRESH=0.03
FACE_MODEL=buffalo_l
MIN_FACE_SIZE=900
BLUR_THRESH=30.0
UPLOAD_DIR=uploads
FACES_DIR=faces
MAX_IMAGE_SIZE=10485760
CLASS_SIZE=50
```

---

## Docker

```bash
# CPU build
docker compose up --build

# GPU build (CUDA 12.4 + onnxruntime-gpu 1.19.2)
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build

# Clear everything
docker exec -it sas_mongo mongosh smart_attendance --eval "db.dropDatabase()"
docker exec sas_backend rm -rf /app/uploads /app/faces /app/faiss_store
docker exec sas_backend mkdir -p /app/uploads/media /app/uploads/students /app/faces /app/faiss_store
docker restart sas_backend
```

---

## Debug Checklist (face recognition)

When faces go to review unexpectedly, check backend logs for:

```
[DETECT] 1920x1080px → N face(s) detected by RetinaFace
[FACE 0] ✓ det=0.998 size=12500.0 blur=85.3 emb_norm=1.0000
[RECOG] Top-5 FAISS hits: John=0.4823, Jane=0.3102, ...
[RECOG] Best: John=0.4823  2nd: Jane=0.3102  margin=0.3567
[RECOG] → PRESENT: John
```

If `[FACE 0] ✗ QUALITY FAIL: blurry(25.3<30.0)` → lower `BLUR_THRESH`
If `[RECOG] Best score 0.21 below LOW_CONF=0.28` → lower `LOW_CONF` or re-register with better photos
If `[DETECT] 0 face(s)` → image quality too low or face not visible

---

## Known Issues & Notes

1. **GPU in Docker on Windows/WSL2**: Docker Desktop BuildKit has no GPU access during build. Models are downloaded via `curl` (no Python invocation during build). GPU is used at runtime via `ctx_id=0` with CPU fallback.
2. **`WARNING: NVIDIA Driver not detected`**: Means the container started without `--gpus all`. The system will work in CPU mode (slightly slower, same accuracy).
3. **First-time startup**: InsightFace loads models on first face request (~10-15s). Subsequent requests are fast.
4. **Review item face crops**: If DB is cleared without clearing `/app/faces`, review items will 404 on face image requests. Clear both together.
5. **Roll number minimum 5 chars**: Enforced at API level. Shorter roll numbers will be rejected with HTTP 400.
