"""
FAISS Index Manager
===================
Uses IndexFlatIP (inner product) on L2-normalised embeddings → cosine similarity.
All embeddings are stored individually (NOT averaged).
Maintains a mapping: faiss_row_index → student_id
"""

import numpy as np
import faiss
import logging
import threading
from typing import List, Tuple, Dict, Optional
from pathlib import Path
import pickle

logger = logging.getLogger(__name__)

FAISS_SAVE_PATH = Path("faiss_store")
INDEX_FILE = FAISS_SAVE_PATH / "index.bin"
MAPPING_FILE = FAISS_SAVE_PATH / "mapping.pkl"

EMBEDDING_DIM = 512  # ArcFace/InsightFace output dimension


class FAISSManager:
    """Thread-safe FAISS index for face embeddings."""

    def __init__(self):
        self._lock = threading.RLock()
        self.index: Optional[faiss.IndexFlatIP] = None
        self.row_to_student: Dict[int, str] = {}   # faiss_row → student_id
        self._next_row: int = 0
        self._load_or_init()

    # ------------------------------------------------------------------
    # Init / Persistence
    # ------------------------------------------------------------------

    def _load_or_init(self):
        FAISS_SAVE_PATH.mkdir(parents=True, exist_ok=True)
        if INDEX_FILE.exists() and MAPPING_FILE.exists():
            try:
                self.index = faiss.read_index(str(INDEX_FILE))
                with open(MAPPING_FILE, "rb") as f:
                    data = pickle.load(f)
                    self.row_to_student = data["row_to_student"]
                    self._next_row = data["next_row"]
                logger.info(
                    f"Loaded FAISS index: {self.index.ntotal} embeddings, "
                    f"{len(set(self.row_to_student.values()))} students"
                )
                return
            except Exception as e:
                logger.warning(f"Failed to load existing index, reinitialising: {e}")

        self.index = faiss.IndexFlatIP(EMBEDDING_DIM)
        self.row_to_student = {}
        self._next_row = 0
        logger.info("Initialised fresh FAISS IndexFlatIP")

    def _save(self):
        """Persist index and mapping to disk (must be called under lock)."""
        faiss.write_index(self.index, str(INDEX_FILE))
        with open(MAPPING_FILE, "wb") as f:
            pickle.dump(
                {"row_to_student": self.row_to_student, "next_row": self._next_row},
                f,
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def normalize(embeddings: np.ndarray) -> np.ndarray:
        """L2-normalise rows so IP == cosine similarity."""
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1e-10, norms)
        return embeddings / norms

    def add_embeddings(self, student_id: str, embeddings: np.ndarray) -> List[int]:
        """
        Add multiple raw embeddings for a student.
        Returns the FAISS row indices assigned.
        """
        if embeddings.ndim == 1:
            embeddings = embeddings[np.newaxis, :]

        embeddings = embeddings.astype(np.float32)
        normed = self.normalize(embeddings)

        with self._lock:
            assigned_rows = []
            for vec in normed:
                self.index.add(vec[np.newaxis, :])
                self.row_to_student[self._next_row] = student_id
                assigned_rows.append(self._next_row)
                self._next_row += 1

            self._save()
            logger.info(
                f"Added {len(assigned_rows)} embeddings for student {student_id}. "
                f"Index size: {self.index.ntotal}"
            )
            return assigned_rows

    def remove_student(self, student_id: str):
        """
        Remove all embeddings for a student and rebuild the index.
        Uses index.reconstruct(i) — IndexFlatIP has no .xb attribute.
        """
        with self._lock:
            rows_to_remove = {
                r for r, sid in self.row_to_student.items() if sid == student_id
            }
            if not rows_to_remove:
                return

            new_index = faiss.IndexFlatIP(EMBEDDING_DIM)
            new_mapping: Dict[int, str] = {}
            new_next = 0

            for old_row in range(self._next_row):
                if old_row in rows_to_remove:
                    continue
                vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
                self.index.reconstruct(old_row, vec)
                new_index.add(vec[np.newaxis, :])
                new_mapping[new_next] = self.row_to_student[old_row]
                new_next += 1

            self.index = new_index
            self.row_to_student = new_mapping
            self._next_row = new_next
            self._save()
            logger.info(
                f"Removed student {student_id}. Index size: {self.index.ntotal}"
            )
            self._next_row = new_next
            self._save()
            logger.info(
                f"Removed student {student_id}. Index size: {self.index.ntotal}"
            )

    def search(
        self, query_embedding: np.ndarray, top_k: int = 10
    ) -> List[Tuple[str, float, int]]:
        """
        Search the index for the nearest embeddings.

        Returns: list of (student_id, similarity_score, faiss_row_index)
        sorted by descending similarity.
        """
        with self._lock:
            total = self.index.ntotal
            if total == 0:
                return []

            k = min(top_k, total)
            query = query_embedding.astype(np.float32).reshape(1, -1)
            query = self.normalize(query)

            distances, indices = self.index.search(query, k)
            results = []
            for dist, idx in zip(distances[0], indices[0]):
                if idx == -1:
                    continue
                student_id = self.row_to_student.get(int(idx))
                if student_id:
                    results.append((student_id, float(dist), int(idx)))

            return results

    def total_embeddings(self) -> int:
        with self._lock:
            return self.index.ntotal

    def student_count(self) -> int:
        with self._lock:
            return len(set(self.row_to_student.values()))


# Singleton
faiss_manager = FAISSManager()
