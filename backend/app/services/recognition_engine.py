"""
Recognition Engine v2
=====================
Fixed thresholds applied from config.
Added full debug logging for every recognition decision.
"""

import numpy as np
import logging
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from dataclasses import dataclass, field

from app.services.faiss_manager import faiss_manager
from app.core.config import settings

logger = logging.getLogger(__name__)
EPS = 1e-6


@dataclass
class RecognitionResult:
    student_id: Optional[str]
    student_name: Optional[str]
    confidence: float
    second_student_id: Optional[str]
    second_confidence: float
    normalized_margin: float
    decision: str   # "present" | "review" | "unknown"
    reason: str


@dataclass
class TemporalState:
    win_count: int = 0
    max_confidence: float = 0.0


def _faiss_retrieve(embedding: np.ndarray) -> List[Tuple[str, float]]:
    total = faiss_manager.total_embeddings()
    if total == 0:
        return []
    k = min(settings.TOP_K, total)
    raw = faiss_manager.search(embedding, top_k=k)
    return [(sid, score) for sid, score, _ in raw]


def _aggregate(raw: List[Tuple[str, float]]) -> Dict[str, List[float]]:
    grouped = defaultdict(list)
    for sid, score in raw:
        grouped[sid].append(score)
    return grouped


def _smooth(scores: List[float]) -> float:
    s = sorted(scores, reverse=True)
    return 0.7 * s[0] + 0.3 * s[1] if len(s) >= 2 else s[0]


def recognize_face(
    embedding: np.ndarray,
    student_lookup: Dict[str, str],
) -> RecognitionResult:
    raw = _faiss_retrieve(embedding)

    if not raw:
        logger.warning("[RECOG] FAISS index empty — no recognition possible")
        return RecognitionResult(None, None, 0.0, None, 0.0, 0.0, "unknown", "empty_index")

    # Debug: top raw hits
    top_hits = raw[:5]
    logger.info(f"[RECOG] Top-{len(top_hits)} FAISS hits: " +
        ", ".join(f"{student_lookup.get(sid,'?')}={score:.4f}" for sid, score, *_ in [(*h,) for h in top_hits]))

    grouped = _aggregate(raw)
    smoothed = sorted(
        [(sid, _smooth(scores)) for sid, scores in grouped.items()],
        key=lambda x: x[1], reverse=True
    )

    best_sid, best_score = smoothed[0]
    best_name = student_lookup.get(best_sid, "Unknown")

    second_sid, second_score = (smoothed[1][0], smoothed[1][1]) if len(smoothed) >= 2 else (None, 0.0)
    margin = (best_score - second_score) / max(best_score, EPS)

    logger.info(
        f"[RECOG] Best: {best_name}={best_score:.4f}  "
        f"2nd: {student_lookup.get(second_sid,'?') if second_sid else 'none'}={second_score:.4f}  "
        f"margin={margin:.4f}  "
        f"thresholds HIGH={settings.HIGH_CONF} LOW={settings.LOW_CONF} MARGIN={settings.MARGIN_THRESH}"
    )

    if best_score >= settings.HIGH_CONF and margin >= settings.MARGIN_THRESH:
        decision = "present"
        reason = f"high_conf={best_score:.4f} margin={margin:.4f}"
        logger.info(f"[RECOG] → PRESENT: {best_name}")
    elif best_score >= settings.LOW_CONF:
        decision = "review"
        reason = f"low_conf={best_score:.4f} margin={margin:.4f}"
        logger.info(f"[RECOG] → REVIEW: {best_name} (score ok but needs confirmation)")
    else:
        decision = "unknown"
        reason = f"score_too_low={best_score:.4f}"
        logger.info(f"[RECOG] → UNKNOWN (best score {best_score:.4f} below LOW_CONF={settings.LOW_CONF})")

    return RecognitionResult(
        student_id=best_sid,
        student_name=best_name,
        confidence=float(best_score),
        second_student_id=second_sid,
        second_confidence=float(second_score),
        normalized_margin=float(margin),
        decision=decision,
        reason=reason,
    )


class VideoRecognitionEngine:
    def __init__(self, student_lookup: Dict[str, str]):
        self.student_lookup = student_lookup
        self.temporal: Dict[str, TemporalState] = defaultdict(TemporalState)
        self.max_confidence: Dict[str, float] = defaultdict(float)
        self.review_candidates: Dict[str, RecognitionResult] = {}

    def process_face(self, embedding: np.ndarray) -> RecognitionResult:
        result = recognize_face(embedding, self.student_lookup)
        if result.student_id:
            state = self.temporal[result.student_id]
            if result.decision == "present":
                state.win_count += 1
                state.max_confidence = max(state.max_confidence, result.confidence)
                self.max_confidence[result.student_id] = state.max_confidence
            elif result.decision == "review":
                prev = self.max_confidence.get(result.student_id, 0.0)
                if result.confidence > prev:
                    self.max_confidence[result.student_id] = result.confidence
                    self.review_candidates[result.student_id] = result
        return result

    def finalize(self):
        confirmed = {}
        still_review = []
        for sid, state in self.temporal.items():
            if state.win_count >= settings.TEMPORAL_WIN_THRESH:
                confirmed[sid] = state.max_confidence
                self.review_candidates.pop(sid, None)
        for sid, result in self.review_candidates.items():
            if sid not in confirmed:
                still_review.append(result)
        logger.info(f"[VIDEO] Finalized: {len(confirmed)} confirmed, {len(still_review)} still in review")
        return confirmed, still_review
