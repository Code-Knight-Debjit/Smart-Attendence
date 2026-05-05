# Smart Attendance System

High-accuracy face recognition attendance system for classroom environments (50 students).  
**Stack**: FastAPI · InsightFace (ArcFace + RetinaFace) · FAISS · MongoDB · React

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                         RECOGNITION PIPELINE                    │
│                                                                 │
│  Media Input                                                    │
│  (Image/Video)                                                  │
│       │                                                         │
│       ▼                                                         │
│  ┌─────────────┐    fail     ┌──────────────┐                  │
│  │ Quality Gate│────────────▶│ Review Queue │                  │
│  │ size + blur │             └──────────────┘                  │
│  └──────┬──────┘                    ▲                          │
│         │ pass                      │ low conf / low margin     │
│         ▼                           │                          │
│  ┌─────────────┐             ┌──────┴──────┐                   │
│  │  RetinaFace │             │  Threshold  │                   │
│  │  Detection  │             │  Decision   │                   │
│  └──────┬──────┘             └──────┬──────┘                   │
│         │                           │ high conf + margin        │
│         ▼                           ▼                          │
│  ┌─────────────┐             ┌──────────────┐                  │
│  │   ArcFace   │             │    PRESENT   │                  │
│  │  Embedding  │             └──────────────┘                  │
│  └──────┬──────┘                                               │
│         │                                                       │
│         ▼                                                       │
│  ┌─────────────┐    ┌──────────────────────────────────┐       │
│  │    FAISS    │    │   Identity-Aware Aggregation      │       │
│  │ IndexFlatIP │───▶│   Top-2 Smoothing per student     │       │
│  │  top-k=10   │    │   Best vs Second-best margin      │       │
│  └─────────────┘    └──────────────────────────────────┘       │
│                                                                 │
│  Video only:  Temporal Consistency (win_count ≥ 2)             │
└─────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites

- Docker & Docker Compose
- 4 GB RAM minimum (8 GB recommended)
- Optional: NVIDIA GPU + CUDA 12.1 for faster inference

### CPU (default)

```bash
git clone <repo>
cd smart-attendance
docker compose up --build
```

- Frontend: http://localhost
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

### GPU

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

---

## Local Development (without Docker)

### Backend

```bash
cd backend

# Create virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start MongoDB (or use Atlas)
# Update .env with your MONGODB_URL

# Run
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev         # http://localhost:3000
```

---

## Configuration

Copy `.env.example` to `.env` in `/backend` and adjust:

| Variable              | Default   | Description                                    |
|-----------------------|-----------|------------------------------------------------|
| `HIGH_CONF`           | `0.75`    | Min cosine sim for auto-PRESENT                |
| `LOW_CONF`            | `0.50`    | Min cosine sim to send to review               |
| `MARGIN_THRESH`       | `0.06`    | Min normalised margin between top-2 students   |
| `MIN_FACE_SIZE`       | `2500`    | Bounding box area in px² (50×50 px)            |
| `BLUR_THRESH`         | `80.0`    | Laplacian variance threshold                   |
| `TOP_K`               | `10`      | FAISS nearest-neighbour count                  |
| `TEMPORAL_WIN_THRESH` | `2`       | Frames a student must win to be marked present |
| `FRAME_SAMPLE_INTERVAL` | `2.5`  | Seconds between sampled video frames           |
| `CLASS_SIZE`          | `50`      | Maximum class size                             |
| `MONGODB_URL`         | `mongodb://localhost:27017` | MongoDB connection string   |

---

## API Reference

### Student Management

```
POST   /api/v1/students/register          Register student (multipart: name, roll_number, images[])
GET    /api/v1/students/                  List all students
GET    /api/v1/students/{student_id}      Get student details
DELETE /api/v1/students/{student_id}      Deactivate + remove from FAISS
GET    /api/v1/students/system/faiss-stats  FAISS index stats
```

### Attendance

```
POST   /api/v1/attendance/upload          Upload image/video, start processing (async)
GET    /api/v1/attendance/session/{id}    Poll session status + results
GET    /api/v1/attendance/sessions        List all sessions
GET    /api/v1/attendance/session/{id}/export-csv  Download CSV
```

### Review Queue

```
GET    /api/v1/review/queue               Get pending review items
GET    /api/v1/review/face-image/{id}     Serve face crop image
POST   /api/v1/review/{id}/action         Action: approve / reject / reassign
POST   /api/v1/review/batch-action        Batch action
```

---

## Recognition Pipeline — Full Detail

### 1. Quality Gating
Every detected face is checked before any embedding is computed:
```
face_size  = (x2-x1) × (y2-y1)              # bounding box area
blur_score = variance of Laplacian(gray_crop) # sharpness

if face_size < MIN_FACE_SIZE or blur_score < BLUR_THRESH:
    → skip recognition, send directly to review
```

### 2. FAISS Retrieval
- Index type: `IndexFlatIP` (inner product = cosine on L2-normed vectors)
- All embeddings stored individually — never averaged
- `top_k = min(10, total_embeddings_in_index)`

### 3. Identity-Aware Aggregation
Raw results grouped by student_id → list of cosine similarity scores.

### 4. Top-2 Smoothing
```python
if len(scores) >= 2:
    smoothed = 0.7 * sorted_scores[0] + 0.3 * sorted_scores[1]
else:
    smoothed = sorted_scores[0]
```

### 5. Normalised Margin
```python
eps = 1e-6
margin = (best_score - second_score) / max(best_score, eps)
```

### 6. Decision Logic
```python
if best_score >= HIGH_CONF and margin >= MARGIN_THRESH and (image or win_count >= 2):
    decision = PRESENT
elif best_score >= LOW_CONF:
    decision = REVIEW
else:
    decision = UNKNOWN
```

### 7. Temporal Consistency (video only)
Each frame updates `win_count` for the best-matching student.  
Only students with `win_count >= TEMPORAL_WIN_THRESH` are auto-marked present.

---

## Registration Best Practices

For best accuracy, capture 5–10 images per student:

| Angle         | Count |
|---------------|-------|
| Straight front | 2    |
| 15° left      | 1–2  |
| 15° right     | 1–2  |
| Slight up tilt | 1   |
| Slight down tilt | 1  |

Requirements:
- Face clearly visible, not occluded
- Good, consistent lighting
- No extreme shadows
- Minimum 50×50 px face bounding box

---

## FAISS Index Management

The FAISS index is persisted at `faiss_store/index.bin` + `faiss_store/mapping.pkl`.  
It is loaded into memory at startup and automatically updated on registration/deletion.

- Adding a student: embeddings appended to index, mapping updated
- Removing a student: index rebuilt (FAISS IndexFlatIP has no in-place deletion)
- Thread-safe via `threading.RLock`

---

## Project Structure

```
smart-attendance/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── students.py        # Registration + FAISS management
│   │   │   ├── attendance.py      # Upload, processing, export
│   │   │   └── review.py          # Review queue + admin actions
│   │   ├── core/
│   │   │   ├── config.py          # All thresholds + settings
│   │   │   └── database.py        # MongoDB/Beanie init
│   │   ├── models/
│   │   │   ├── student.py
│   │   │   ├── attendance.py
│   │   │   └── review.py
│   │   ├── services/
│   │   │   ├── faiss_manager.py   # FAISS singleton (IndexFlatIP)
│   │   │   ├── face_pipeline.py   # RetinaFace + ArcFace + quality gate
│   │   │   ├── recognition_engine.py  # Aggregation + smoothing + decisions
│   │   │   └── attendance_processor.py  # Orchestrates full pipeline
│   │   └── main.py
│   ├── Dockerfile
│   ├── Dockerfile.gpu
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── Dashboard.jsx      # Upload + stats
│   │   │   ├── RegisterStudent.jsx
│   │   │   ├── Students.jsx
│   │   │   ├── Sessions.jsx
│   │   │   ├── AttendanceResult.jsx  # Results + charts + CSV export
│   │   │   └── ReviewQueue.jsx    # Admin face review grid
│   │   ├── utils/api.js
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── Dockerfile
│   └── nginx.conf
└── docker-compose.yml
```

---

## Extending the System

### Add new camera source (RTSP stream)
In `face_pipeline.py`, add a new function:
```python
def stream_frames_from_rtsp(url: str, interval: float = 2.5):
    cap = cv2.VideoCapture(url)
    # same logic as sample_frames_from_video
```

### Swap to GPU FAISS
Replace `faiss-cpu` with `faiss-gpu` in requirements.txt and use `docker-compose.gpu.yml`.

### Adjust thresholds
Edit `HIGH_CONF`, `LOW_CONF`, `MARGIN_THRESH` in `.env` or docker-compose environment block.  
Lower `HIGH_CONF` → more auto-presents (more false positives risk).  
Raise `MARGIN_THRESH` → stricter separation required between top-2 students.

---

## License
MIT
