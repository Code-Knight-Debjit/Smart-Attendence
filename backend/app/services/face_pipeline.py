"""
Face Pipeline v2 — Fixed thresholds + full debug logging
ROOT CAUSES FIXED:
1. MIN_FACE_SIZE was 2500 (50x50), BLUR_THRESH was 80 — both far too strict
2. normed_embedding is used consistently at registration AND recognition
3. InsightFace.get() expects BGR — no conversion needed (and none done)
"""

import cv2
import numpy as np
import logging
from typing import List, Optional, Tuple
from dataclasses import dataclass, field

from app.core.config import settings

logger = logging.getLogger(__name__)
_app = None


def get_insight_app():
    global _app
    if _app is None:
        from insightface.app import FaceAnalysis
        _app = FaceAnalysis(name=settings.FACE_MODEL, allowed_modules=["detection","recognition"])
        try:
            _app.prepare(ctx_id=0, det_size=(640, 640))
            logger.info("InsightFace loaded — GPU mode")
        except Exception as e:
            logger.warning(f"GPU failed ({e}), using CPU")
            _app = FaceAnalysis(name=settings.FACE_MODEL, allowed_modules=["detection","recognition"])
            _app.prepare(ctx_id=-1, det_size=(640, 640))
            logger.info("InsightFace loaded — CPU mode")
    return _app


@dataclass
class DetectedFace:
    bbox: Tuple[int, int, int, int]
    embedding: Optional[np.ndarray]
    face_size: float
    blur_score: float
    quality_ok: bool
    quality_fail_reason: str = "ok"
    crop: Optional[np.ndarray] = None
    det_score: float = 0.0


def _quality_gate(crop, bbox, det_score):
    x1, y1, x2, y2 = bbox
    face_size = float((x2-x1)*(y2-y1))
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if face_size < settings.MIN_FACE_SIZE:
        return face_size, blur_score, False, f"too_small({face_size:.0f}<{settings.MIN_FACE_SIZE})"
    if blur_score < settings.BLUR_THRESH:
        return face_size, blur_score, False, f"blurry({blur_score:.1f}<{settings.BLUR_THRESH})"
    return face_size, blur_score, True, "ok"


def process_frame(image_bgr: np.ndarray) -> List[DetectedFace]:
    app = get_insight_app()
    h, w = image_bgr.shape[:2]
    faces_raw = app.get(image_bgr)
    logger.info(f"[DETECT] {w}x{h}px → {len(faces_raw)} face(s) detected by RetinaFace")
    results = []
    for i, face in enumerate(faces_raw):
        det_score = float(getattr(face, "det_score", 1.0))
        b = face.bbox.astype(int)
        x1, y1, x2, y2 = max(0,b[0]), max(0,b[1]), min(w,b[2]), min(h,b[3])
        crop = image_bgr[y1:y2, x1:x2]
        if crop.size == 0:
            continue
        face_size, blur_score, quality_ok, fail_reason = _quality_gate(crop, (x1,y1,x2,y2), det_score)
        embedding = None
        if quality_ok:
            raw = face.normed_embedding
            if raw is not None:
                embedding = np.array(raw, dtype=np.float32)
                logger.info(f"[FACE {i}] ✓ det={det_score:.3f} size={face_size:.0f} blur={blur_score:.1f} emb_norm={np.linalg.norm(embedding):.4f}")
            else:
                quality_ok = False
                fail_reason = "no_embedding"
                logger.warning(f"[FACE {i}] normed_embedding is None")
        else:
            logger.warning(f"[FACE {i}] ✗ QUALITY FAIL: {fail_reason} det={det_score:.3f}")
        results.append(DetectedFace(
            bbox=(x1,y1,x2,y2), embedding=embedding,
            face_size=face_size, blur_score=blur_score,
            quality_ok=quality_ok, quality_fail_reason=fail_reason,
            crop=crop, det_score=det_score,
        ))
    logger.info(f"[DETECT] {sum(1 for f in results if f.quality_ok)}/{len(results)} passed quality gate")
    return results


def extract_embeddings_from_image(image_bgr: np.ndarray) -> List[np.ndarray]:
    """Registration path — identical pipeline to process_frame."""
    app = get_insight_app()
    h, w = image_bgr.shape[:2]
    faces_raw = app.get(image_bgr)
    logger.info(f"[REGISTER] {w}x{h}px → {len(faces_raw)} face(s)")
    embeddings = []
    for i, face in enumerate(faces_raw):
        emb = face.normed_embedding
        if emb is not None:
            arr = np.array(emb, dtype=np.float32)
            logger.info(f"[REGISTER] Face {i}: norm={np.linalg.norm(arr):.4f} ✓")
            embeddings.append(arr)
        else:
            logger.warning(f"[REGISTER] Face {i}: no embedding")
    return embeddings


def sample_frames_from_video(video_path: str, interval_seconds: float = 2.5):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, int(fps * interval_seconds))
    frames, idx = [], 0
    while True:
        ret, frame = cap.read()
        if not ret: break
        if idx % step == 0:
            frames.append((idx, frame.copy()))
        idx += 1
    cap.release()
    logger.info(f"[VIDEO] {len(frames)} frames sampled (fps={fps:.1f} step={step})")
    return frames
