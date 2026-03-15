"""
Tests for FAISS index persistence (save/load) — Task 6.5
Validates Property 15: Embedding Generation Pipeline (save/load round-trip)
"""
import json
import tempfile
from pathlib import Path

import numpy as np
import pytest

from app.core.vector_store import FAISSVectorStore


DIM = 384


def _make_embedding(seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.random(DIM).astype(np.float32)


def _make_results(n: int = 3, user_id: str = "user-1", report_id: str = "report-1") -> list[dict]:
    return [
        {
            "embedding": _make_embedding(i),
            "user_id": user_id,
            "report_id": report_id,
            "chunk_index": i,
            "text_chunk": f"chunk text {i}",
        }
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Save / Load round-trip
# ---------------------------------------------------------------------------

class TestFAISSPersistence:
    def test_save_creates_index_and_meta_files(self, tmp_path):
        store = FAISSVectorStore(dimension=DIM, index_path=str(tmp_path / "idx"))
        store.add_embeddings(_make_results(2))
        store.save()

        assert Path(f"{tmp_path}/idx.index").exists()
        assert Path(f"{tmp_path}/idx.meta.json").exists()

    def test_load_restores_vector_count(self, tmp_path):
        path = str(tmp_path / "idx")
        store = FAISSVectorStore(dimension=DIM, index_path=path)
        store.add_embeddings(_make_results(5))
        store.save()

        store2 = FAISSVectorStore(dimension=DIM, index_path=path)
        store2.load()

        assert store2.get_index_size == 5

    def test_load_restores_metadata(self, tmp_path):
        path = str(tmp_path / "idx")
        store = FAISSVectorStore(dimension=DIM, index_path=path)
        results = _make_results(3, user_id="u-42", report_id="r-99")
        store.add_embeddings(results)
        store.save()

        store2 = FAISSVectorStore(dimension=DIM, index_path=path)
        store2.load()

        assert len(store2._metadata) == 3
        assert store2._metadata[0]["user_id"] == "u-42"
        assert store2._metadata[2]["chunk_index"] == 2

    def test_search_works_after_load(self, tmp_path):
        path = str(tmp_path / "idx")
        store = FAISSVectorStore(dimension=DIM, index_path=path)
        results = _make_results(3, user_id="u-1")
        store.add_embeddings(results)
        store.save()

        store2 = FAISSVectorStore(dimension=DIM, index_path=path)
        store2.load()

        query = _make_embedding(0)  # same as first chunk — should score high
        hits = store2.search(query, user_id="u-1", threshold=0.0)
        assert len(hits) > 0
        assert hits[0]["user_id"] == "u-1"

    def test_load_missing_index_starts_fresh(self, tmp_path):
        """If no index file exists, load() should silently keep an empty index."""
        path = str(tmp_path / "nonexistent")
        store = FAISSVectorStore(dimension=DIM, index_path=path)
        store.load()  # should not raise

        assert store.get_index_size == 0

    def test_load_missing_meta_file_keeps_empty_metadata(self, tmp_path):
        """If .index exists but .meta.json is missing, metadata should be empty."""
        path = str(tmp_path / "idx")
        store = FAISSVectorStore(dimension=DIM, index_path=path)
        store.add_embeddings(_make_results(2))
        store.save()

        # Remove metadata file
        Path(f"{path}.meta.json").unlink()

        store2 = FAISSVectorStore(dimension=DIM, index_path=path)
        store2.load()

        assert store2.get_index_size == 2
        assert store2._metadata == []

    def test_save_creates_parent_directories(self, tmp_path):
        nested = str(tmp_path / "a" / "b" / "c" / "idx")
        store = FAISSVectorStore(dimension=DIM, index_path=nested)
        store.add_embeddings(_make_results(1))
        store.save()  # should not raise

        assert Path(f"{nested}.index").exists()

    def test_multiple_save_load_cycles_preserve_data(self, tmp_path):
        path = str(tmp_path / "idx")
        store = FAISSVectorStore(dimension=DIM, index_path=path)
        store.add_embeddings(_make_results(2, user_id="u-a"))
        store.save()

        # Second cycle: load, add more, save again
        store2 = FAISSVectorStore(dimension=DIM, index_path=path)
        store2.load()
        store2.add_embeddings(_make_results(3, user_id="u-b"))
        store2.save()

        store3 = FAISSVectorStore(dimension=DIM, index_path=path)
        store3.load()

        assert store3.get_index_size == 5
        assert store3._metadata[0]["user_id"] == "u-a"
        assert store3._metadata[2]["user_id"] == "u-b"

    def test_user_isolation_preserved_after_load(self, tmp_path):
        path = str(tmp_path / "idx")
        store = FAISSVectorStore(dimension=DIM, index_path=path)
        store.add_embeddings(_make_results(2, user_id="alice"))
        store.add_embeddings(_make_results(2, user_id="bob"))
        store.save()

        store2 = FAISSVectorStore(dimension=DIM, index_path=path)
        store2.load()

        alice_hits = store2.search(_make_embedding(0), user_id="alice", threshold=0.0)
        bob_hits = store2.search(_make_embedding(0), user_id="bob", threshold=0.0)

        assert all(h["user_id"] == "alice" for h in alice_hits)
        assert all(h["user_id"] == "bob" for h in bob_hits)


# ---------------------------------------------------------------------------
# Task 6.7: User-isolated vector search with filtering
# Validates Property 36: Vector Database User Isolation
# ---------------------------------------------------------------------------

class TestUserIsolatedSearch:
    """
    Verify that similarity searches only return results belonging to the
    requesting user (Property 36: Vector Database User Isolation).
    """

    def test_search_does_not_return_other_users_results(self):
        """User A's search must NOT return embeddings belonging to user B."""
        store = FAISSVectorStore(dimension=DIM)
        store.add_embeddings(_make_results(3, user_id="user-A"))
        store.add_embeddings(_make_results(3, user_id="user-B"))

        hits = store.search(_make_embedding(0), user_id="user-A", threshold=0.0)

        assert all(h["user_id"] == "user-A" for h in hits), (
            "Search returned results belonging to a different user"
        )

    def test_search_returns_own_results(self):
        """User A's search DOES return embeddings belonging to user A."""
        store = FAISSVectorStore(dimension=DIM)
        store.add_embeddings(_make_results(3, user_id="user-A"))
        store.add_embeddings(_make_results(3, user_id="user-B"))

        hits = store.search(_make_embedding(0), user_id="user-A", threshold=0.0)

        assert len(hits) > 0, "Search returned no results for the requesting user"
        assert all(h["user_id"] == "user-A" for h in hits)

    def test_search_empty_when_no_embeddings_for_user(self):
        """Search for a user with no stored embeddings returns empty list."""
        store = FAISSVectorStore(dimension=DIM)
        store.add_embeddings(_make_results(3, user_id="user-A"))

        hits = store.search(_make_embedding(0), user_id="user-B", threshold=0.0)

        assert hits == []

    def test_similarity_threshold_filters_low_score_results(self):
        """Results with similarity score below threshold are excluded."""
        store = FAISSVectorStore(dimension=DIM)
        # Add a vector that is very different from the query (high L2 distance)
        rng = np.random.default_rng(999)
        far_vector = rng.random(DIM).astype(np.float32) * 100  # large magnitude → high L2 distance
        store.add_embeddings([{
            "embedding": far_vector,
            "user_id": "user-A",
            "report_id": "report-1",
            "chunk_index": 0,
            "text_chunk": "distant chunk",
        }])

        # Use a high threshold — the far vector should not pass
        query = np.zeros(DIM, dtype=np.float32)
        hits = store.search(query, user_id="user-A", threshold=0.99)

        assert hits == [], "Low-similarity result should be filtered by threshold"

    def test_similarity_threshold_zero_returns_all_user_results(self):
        """With threshold=0.0, all user results are returned regardless of score."""
        store = FAISSVectorStore(dimension=DIM)
        store.add_embeddings(_make_results(3, user_id="user-A"))

        hits = store.search(_make_embedding(0), user_id="user-A", threshold=0.0)

        assert len(hits) == 3

    def test_results_capped_at_top_k(self):
        """Results are capped at TOP_K_RETRIEVAL (default 5) even if more match."""
        from app.config import settings
        store = FAISSVectorStore(dimension=DIM)
        # Add more embeddings than TOP_K_RETRIEVAL
        store.add_embeddings(_make_results(10, user_id="user-A"))

        hits = store.search(_make_embedding(0), user_id="user-A", threshold=0.0)

        assert len(hits) <= settings.TOP_K_RETRIEVAL

    def test_results_sorted_by_score_descending(self):
        """Returned results must be sorted by score in descending order."""
        store = FAISSVectorStore(dimension=DIM)
        store.add_embeddings(_make_results(5, user_id="user-A"))

        hits = store.search(_make_embedding(0), user_id="user-A", threshold=0.0)

        scores = [h["score"] for h in hits]
        assert scores == sorted(scores, reverse=True), "Results not sorted by score descending"

    def test_result_contains_required_metadata_fields(self):
        """Each result must include faiss_index, user_id, report_id, chunk_index, text_chunk, score."""
        store = FAISSVectorStore(dimension=DIM)
        store.add_embeddings(_make_results(1, user_id="user-A", report_id="report-X"))

        hits = store.search(_make_embedding(0), user_id="user-A", threshold=0.0)

        assert len(hits) == 1
        hit = hits[0]
        for field in ("faiss_index", "user_id", "report_id", "chunk_index", "text_chunk", "score"):
            assert field in hit, f"Missing field '{field}' in search result"
        assert hit["user_id"] == "user-A"
        assert hit["report_id"] == "report-X"

    def test_empty_index_returns_empty_list(self):
        """Searching an empty index returns an empty list without error."""
        store = FAISSVectorStore(dimension=DIM)
        hits = store.search(_make_embedding(0), user_id="user-A", threshold=0.0)
        assert hits == []
