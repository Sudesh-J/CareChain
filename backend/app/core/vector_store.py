"""
FAISS vector store for semantic similarity search over medical record embeddings.

Uses IndexFlatL2 (exact L2 search) with in-memory metadata for user isolation.
"""
import json
import logging
import threading
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import faiss
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "faiss-cpu is required but not installed. "
        "Install it with: pip install faiss-cpu"
    ) from exc

from app.config import settings

logger = logging.getLogger(__name__)


class FAISSVectorStore:
    """
    Wraps a FAISS IndexFlatL2 index with per-vector metadata for user isolation.

    Metadata list index positions correspond 1-to-1 with FAISS vector positions.
    """

    def __init__(
        self,
        dimension: int = None,
        index_path: str = None,
    ) -> None:
        self._dimension = dimension or settings.EMBEDDING_DIMENSION
        self._index_path = index_path or settings.FAISS_INDEX_PATH
        self._index: faiss.IndexFlatL2 = faiss.IndexFlatL2(self._dimension)
        # Each entry: {user_id, report_id, chunk_index, text_chunk}
        self._metadata: list[dict] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_embeddings(self, embedding_results: list[dict]) -> list[int]:
        """
        Add vectors to the index and record their metadata.

        Args:
            embedding_results: Output of IngestionAgent.generate_embeddings() —
                list of dicts with keys: embedding (np.ndarray 384,),
                user_id, report_id, chunk_index, text_chunk.

        Returns:
            List of FAISS index integers assigned to each embedding (in order).
        """
        if not embedding_results:
            return []

        vectors = np.array(
            [r["embedding"] for r in embedding_results], dtype=np.float32
        )
        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)

        start_idx = self._index.ntotal
        self._index.add(vectors)

        assigned = list(range(start_idx, start_idx + len(embedding_results)))

        for result in embedding_results:
            self._metadata.append(
                {
                    "user_id": result["user_id"],
                    "report_id": result["report_id"],
                    "chunk_index": result["chunk_index"],
                    "text_chunk": result["text_chunk"],
                }
            )

        logger.debug("Added %d vectors; index size now %d", len(assigned), self._index.ntotal)
        return assigned

    def search(
        self,
        query_embedding: np.ndarray,
        user_id: str,
        k: int = 10,
        threshold: float = None,
    ) -> list[dict]:
        """
        Similarity search with user isolation and threshold filtering.

        Args:
            query_embedding: 1-D numpy array of shape (384,).
            user_id: Only return results belonging to this user.
            k: Initial number of candidates to retrieve from FAISS.
            threshold: Minimum similarity score (0-1). Defaults to settings value.

        Returns:
            Up to TOP_K_RETRIEVAL results sorted by score descending.
            Each dict has: faiss_index, user_id, report_id, chunk_index,
            text_chunk, score.
        """
        if threshold is None:
            threshold = settings.SIMILARITY_THRESHOLD

        if self._index.ntotal == 0:
            return []

        query = np.array(query_embedding, dtype=np.float32).reshape(1, -1)
        actual_k = min(k, self._index.ntotal)
        distances, indices = self._index.search(query, actual_k)

        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx < 0:  # FAISS sentinel for "not enough results"
                continue
            meta = self._metadata[idx]
            if meta["user_id"] != user_id:
                continue
            score = 1.0 / (1.0 + float(dist))
            if score < threshold:
                continue
            results.append(
                {
                    "faiss_index": int(idx),
                    "user_id": meta["user_id"],
                    "report_id": meta["report_id"],
                    "chunk_index": meta["chunk_index"],
                    "text_chunk": meta["text_chunk"],
                    "score": score,
                }
            )

        results.sort(key=lambda r: r["score"], reverse=True)
        return results[: settings.TOP_K_RETRIEVAL]

    def save(self, path: str = None) -> None:
        """
        Persist the FAISS index and companion metadata to disk.

        Writes:
          {path}.index  — FAISS binary
          {path}.meta.json — JSON metadata list
        """
        save_path = path or self._index_path
        Path(save_path).parent.mkdir(parents=True, exist_ok=True)

        faiss.write_index(self._index, f"{save_path}.index")
        with open(f"{save_path}.meta.json", "w", encoding="utf-8") as fh:
            json.dump(self._metadata, fh)

        logger.info("Saved FAISS index (%d vectors) to %s", self._index.ntotal, save_path)

    def load(self, path: str = None) -> None:
        """
        Load the FAISS index and metadata from disk.

        If the index file does not exist, keeps the current (empty) index.
        """
        load_path = path or self._index_path
        index_file = f"{load_path}.index"
        meta_file = f"{load_path}.meta.json"

        if not Path(index_file).exists():
            logger.info("No existing FAISS index at %s — starting fresh.", index_file)
            return

        self._index = faiss.read_index(index_file)

        if Path(meta_file).exists():
            with open(meta_file, "r", encoding="utf-8") as fh:
                self._metadata = json.load(fh)
        else:
            logger.warning("Metadata file %s missing; metadata will be empty.", meta_file)
            self._metadata = []

        logger.info("Loaded FAISS index (%d vectors) from %s", self._index.ntotal, load_path)

    @property
    def get_index_size(self) -> int:
        """Total number of vectors currently in the index."""
        return self._index.ntotal


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_vector_store: Optional[FAISSVectorStore] = None
_lock = threading.Lock()


def get_vector_store() -> FAISSVectorStore:
    """Return the module-level FAISSVectorStore singleton (lazy, thread-safe)."""
    global _vector_store
    if _vector_store is None:
        with _lock:
            if _vector_store is None:
                store = FAISSVectorStore()
                store.load()
                _vector_store = store
    return _vector_store
