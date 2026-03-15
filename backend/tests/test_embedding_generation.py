"""
Unit tests for embedding generation pipeline.
Covers Requirements 6.1-6.5, Property 15.
"""
import json
import pytest
import numpy as np
from unittest.mock import patch, MagicMock, call


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_embedding(dim: int = 384) -> np.ndarray:
    """Return a deterministic unit-norm embedding vector."""
    rng = np.random.default_rng(42)
    v = rng.random(dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _make_embedding_result(
    chunk_index: int = 0,
    text_chunk: str = "sample text",
    report_id: str = "report-1",
    user_id: str = "user-1",
    dim: int = 384,
) -> dict:
    """Return a minimal embedding result dict as produced by generate_embeddings."""
    return {
        "chunk_index": chunk_index,
        "text_chunk": text_chunk,
        "report_id": report_id,
        "user_id": user_id,
        "embedding": _make_embedding(dim),
    }


# ===========================================================================
# TestChunkText — Requirements 6.3, 5.5
# ===========================================================================

class TestChunkText:
    """Tests for the module-level chunk_text() function."""

    def test_empty_string_returns_empty_list(self):
        """Empty string input must return an empty list (no chunks)."""
        import app.agents.ingestion_agent as module
        assert module.chunk_text("") == []

    def test_none_input_returns_empty_list(self):
        """None input must return an empty list."""
        import app.agents.ingestion_agent as module
        assert module.chunk_text(None) == []

    def test_whitespace_only_returns_empty_list(self):
        """Whitespace-only string has no words and must return an empty list."""
        import app.agents.ingestion_agent as module
        assert module.chunk_text("   \n\t  ") == []

    def test_short_text_returns_single_chunk(self):
        """Text with <= min_chunk_size words is returned as a single chunk."""
        import app.agents.ingestion_agent as module
        # 10 words — well below default min_chunk_size=200
        text = " ".join(["word"] * 10)
        result = module.chunk_text(text)
        assert len(result) == 1
        assert result[0] == text

    def test_text_exactly_at_min_chunk_size_is_single_chunk(self):
        """Text with exactly min_chunk_size words is returned as a single chunk."""
        import app.agents.ingestion_agent as module
        text = " ".join(["word"] * 200)
        result = module.chunk_text(text, min_chunk_size=200)
        assert len(result) == 1

    def test_long_text_produces_multiple_chunks(self):
        """Text longer than min_chunk_size must be split into multiple chunks."""
        import app.agents.ingestion_agent as module
        text = " ".join([f"word{i}" for i in range(600)])
        result = module.chunk_text(text, chunk_size=300, overlap=50)
        assert len(result) > 1

    def test_chunk_size_respected(self):
        """Each chunk (except possibly the last) must have at most chunk_size words."""
        import app.agents.ingestion_agent as module
        text = " ".join([f"w{i}" for i in range(700)])
        chunks = module.chunk_text(text, chunk_size=300, overlap=50)
        for chunk in chunks[:-1]:
            assert len(chunk.split()) <= 300

    def test_overlap_between_consecutive_chunks(self):
        """Consecutive chunks must share exactly `overlap` words at the boundary."""
        import app.agents.ingestion_agent as module
        words = [f"w{i}" for i in range(700)]
        text = " ".join(words)
        chunks = module.chunk_text(text, chunk_size=300, overlap=50)
        # The last `overlap` words of chunk[0] should equal the first `overlap` words of chunk[1]
        tail = chunks[0].split()[-50:]
        head = chunks[1].split()[:50]
        assert tail == head

    def test_all_words_covered(self):
        """Every word in the original text must appear in at least one chunk."""
        import app.agents.ingestion_agent as module
        words = [f"unique{i}" for i in range(500)]
        text = " ".join(words)
        chunks = module.chunk_text(text, chunk_size=300, overlap=50)
        combined = " ".join(chunks)
        for word in words:
            assert word in combined

    def test_custom_chunk_size_and_overlap(self):
        """Custom chunk_size and overlap parameters are honoured."""
        import app.agents.ingestion_agent as module
        text = " ".join([f"t{i}" for i in range(500)])
        chunks = module.chunk_text(text, chunk_size=100, overlap=20, min_chunk_size=50)
        assert len(chunks) > 1
        # step = 100 - 20 = 80; first chunk ends at word 100, second starts at word 80
        tail = chunks[0].split()[-20:]
        head = chunks[1].split()[:20]
        assert tail == head


# ===========================================================================
# TestGenerateEmbeddings — Requirements 6.2, 6.3
# ===========================================================================

class TestGenerateEmbeddings:
    """Tests for IngestionAgent.generate_embeddings()."""

    def _make_agent_with_mock_model(self, embeddings: np.ndarray):
        """Return an IngestionAgent whose embedding_model is a MagicMock."""
        import app.agents.ingestion_agent as module
        with patch.object(module, "SENTENCE_TRANSFORMERS_AVAILABLE", False):
            from app.agents.ingestion_agent import IngestionAgent
            agent = IngestionAgent()
        mock_model = MagicMock()
        mock_model.encode.return_value = embeddings
        agent.embedding_model = mock_model
        return agent

    def test_empty_text_returns_empty_list(self):
        """generate_embeddings('') must return [] without calling the model."""
        import app.agents.ingestion_agent as module
        with patch.object(module, "SENTENCE_TRANSFORMERS_AVAILABLE", False):
            from app.agents.ingestion_agent import IngestionAgent
            agent = IngestionAgent()
        agent.embedding_model = MagicMock()
        result = agent.generate_embeddings("", "r1", "u1")
        assert result == []
        agent.embedding_model.encode.assert_not_called()

    def test_none_text_returns_empty_list(self):
        """generate_embeddings(None) must return []."""
        import app.agents.ingestion_agent as module
        with patch.object(module, "SENTENCE_TRANSFORMERS_AVAILABLE", False):
            from app.agents.ingestion_agent import IngestionAgent
            agent = IngestionAgent()
        agent.embedding_model = MagicMock()
        result = agent.generate_embeddings(None, "r1", "u1")
        assert result == []

    def test_whitespace_only_text_returns_empty_list(self):
        """Whitespace-only text has no words and must return []."""
        import app.agents.ingestion_agent as module
        with patch.object(module, "SENTENCE_TRANSFORMERS_AVAILABLE", False):
            from app.agents.ingestion_agent import IngestionAgent
            agent = IngestionAgent()
        agent.embedding_model = MagicMock()
        result = agent.generate_embeddings("   \n  ", "r1", "u1")
        assert result == []

    def test_model_unavailable_raises_runtime_error(self):
        """RuntimeError is raised when embedding_model is None."""
        import app.agents.ingestion_agent as module
        with patch.object(module, "SENTENCE_TRANSFORMERS_AVAILABLE", False):
            from app.agents.ingestion_agent import IngestionAgent
            agent = IngestionAgent()
        assert agent.embedding_model is None
        with pytest.raises(RuntimeError, match="Sentence Transformer"):
            agent.generate_embeddings("some text " * 50, "r1", "u1")

    def test_output_has_required_keys(self):
        """Each result dict must contain chunk_index, text_chunk, report_id, user_id, embedding."""
        text = " ".join(["word"] * 50)  # short — single chunk
        fake_emb = np.zeros((1, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        results = agent.generate_embeddings(text, "rep-1", "usr-1")
        assert len(results) == 1
        keys = {"chunk_index", "text_chunk", "report_id", "user_id", "embedding"}
        assert keys == set(results[0].keys())

    def test_embedding_dimension_is_384(self):
        """Each embedding must be a numpy array of shape (384,)."""
        text = " ".join(["word"] * 50)
        fake_emb = np.zeros((1, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        results = agent.generate_embeddings(text, "rep-1", "usr-1")
        assert results[0]["embedding"].shape == (384,)

    def test_embedding_is_numpy_array(self):
        """The embedding value must be a numpy ndarray."""
        text = " ".join(["word"] * 50)
        fake_emb = np.zeros((1, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        results = agent.generate_embeddings(text, "rep-1", "usr-1")
        assert isinstance(results[0]["embedding"], np.ndarray)

    def test_chunk_index_values_are_sequential(self):
        """chunk_index values must be 0, 1, 2, … for multi-chunk text."""
        text = " ".join([f"w{i}" for i in range(600)])
        # Patch chunk_text to return 3 chunks so we control the count
        fake_emb = np.zeros((3, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        with patch.object(agent, "chunk_text", return_value=["chunk0", "chunk1", "chunk2"]):
            results = agent.generate_embeddings(text, "r1", "u1")
        assert [r["chunk_index"] for r in results] == [0, 1, 2]

    def test_report_id_propagated_to_all_results(self):
        """report_id must be set to the provided value in every result."""
        text = " ".join(["word"] * 50)
        fake_emb = np.zeros((1, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        results = agent.generate_embeddings(text, "my-report-uuid", "u1")
        assert all(r["report_id"] == "my-report-uuid" for r in results)

    def test_user_id_propagated_to_all_results(self):
        """user_id must be set to the provided value in every result."""
        text = " ".join(["word"] * 50)
        fake_emb = np.zeros((1, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        results = agent.generate_embeddings(text, "r1", "my-user-uuid")
        assert all(r["user_id"] == "my-user-uuid" for r in results)

    def test_text_chunk_matches_chunked_text(self):
        """text_chunk in each result must match the corresponding chunk string."""
        text = " ".join(["word"] * 50)
        fake_emb = np.zeros((1, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        with patch.object(agent, "chunk_text", return_value=["hello world"]) as mock_chunk:
            results = agent.generate_embeddings(text, "r1", "u1")
        assert results[0]["text_chunk"] == "hello world"

    def test_encode_called_with_all_chunks(self):
        """The model's encode() must be called once with the full list of chunks."""
        text = " ".join(["word"] * 50)
        fake_emb = np.zeros((2, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        chunks = ["chunk A", "chunk B"]
        with patch.object(agent, "chunk_text", return_value=chunks):
            agent.generate_embeddings(text, "r1", "u1")
        agent.embedding_model.encode.assert_called_once_with(chunks, convert_to_numpy=True)

    def test_result_count_matches_chunk_count(self):
        """Number of results must equal number of chunks produced."""
        text = " ".join(["word"] * 50)
        n_chunks = 4
        fake_emb = np.zeros((n_chunks, 384), dtype=np.float32)
        agent = self._make_agent_with_mock_model(fake_emb)
        chunks = [f"chunk {i}" for i in range(n_chunks)]
        with patch.object(agent, "chunk_text", return_value=chunks):
            results = agent.generate_embeddings(text, "r1", "u1")
        assert len(results) == n_chunks


# ===========================================================================
# TestFAISSVectorStoreAddEmbeddings — Requirements 6.4
# ===========================================================================

class TestFAISSVectorStoreAddEmbeddings:
    """Tests for FAISSVectorStore.add_embeddings()."""

    def _make_store(self, dim: int = 384):
        """Return a FAISSVectorStore with a mocked faiss index."""
        mock_index = MagicMock()
        mock_index.ntotal = 0

        def _add_side_effect(vectors):
            mock_index.ntotal += len(vectors)

        mock_index.add.side_effect = _add_side_effect

        mock_faiss = MagicMock()
        mock_faiss.IndexFlatL2.return_value = mock_index

        import app.core.vector_store as vs_module
        with patch.dict("sys.modules", {"faiss": mock_faiss}):
            # Re-import to pick up the mock
            import importlib
            import sys
            # Patch at module level instead
            pass

        # Build store directly with patched faiss
        with patch("app.core.vector_store.faiss", mock_faiss):
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore.__new__(FAISSVectorStore)
            store._dimension = dim
            store._index_path = "/tmp/test_faiss"
            store._index = mock_index
            store._metadata = []
        return store, mock_index

    def test_empty_list_returns_empty_list(self):
        """add_embeddings([]) must return [] and not touch the index."""
        store, mock_index = self._make_store()
        result = store.add_embeddings([])
        assert result == []
        mock_index.add.assert_not_called()

    def test_single_embedding_returns_index_zero(self):
        """Adding one embedding to an empty index must return [0]."""
        store, mock_index = self._make_store()
        result = store.add_embeddings([_make_embedding_result()])
        assert result == [0]

    def test_multiple_embeddings_returns_sequential_indices(self):
        """Adding N embeddings must return indices [0, 1, …, N-1]."""
        store, mock_index = self._make_store()
        results_in = [_make_embedding_result(chunk_index=i) for i in range(5)]
        indices = store.add_embeddings(results_in)
        assert indices == [0, 1, 2, 3, 4]

    def test_second_batch_indices_continue_from_first(self):
        """Indices from a second add_embeddings call continue from where the first left off."""
        store, mock_index = self._make_store()
        first = [_make_embedding_result(chunk_index=i) for i in range(3)]
        store.add_embeddings(first)
        second = [_make_embedding_result(chunk_index=i) for i in range(2)]
        indices = store.add_embeddings(second)
        assert indices == [3, 4]

    def test_index_size_grows_after_add(self):
        """get_index_size must reflect the number of vectors added."""
        store, mock_index = self._make_store()
        store.add_embeddings([_make_embedding_result(chunk_index=i) for i in range(3)])
        assert store.get_index_size == 3

    def test_metadata_stored_for_each_embedding(self):
        """Metadata list must have one entry per added embedding."""
        store, mock_index = self._make_store()
        items = [_make_embedding_result(chunk_index=i, text_chunk=f"chunk {i}") for i in range(4)]
        store.add_embeddings(items)
        assert len(store._metadata) == 4

    def test_metadata_fields_correct(self):
        """Stored metadata must contain user_id, report_id, chunk_index, text_chunk."""
        store, mock_index = self._make_store()
        item = _make_embedding_result(
            chunk_index=7, text_chunk="hello", report_id="rep-X", user_id="usr-Y"
        )
        store.add_embeddings([item])
        meta = store._metadata[0]
        assert meta["user_id"] == "usr-Y"
        assert meta["report_id"] == "rep-X"
        assert meta["chunk_index"] == 7
        assert meta["text_chunk"] == "hello"

    def test_faiss_add_called_with_float32_array(self):
        """Vectors passed to faiss index.add() must be float32."""
        store, mock_index = self._make_store()
        store.add_embeddings([_make_embedding_result()])
        call_args = mock_index.add.call_args[0][0]
        assert call_args.dtype == np.float32


# ===========================================================================
# TestFAISSVectorStoreSearch — Requirements 6.7
# ===========================================================================

class TestFAISSVectorStoreSearch:
    """Tests for FAISSVectorStore.search() — user isolation, threshold, ordering."""

    def _make_populated_store(self, entries: list[dict]):
        """
        Build a FAISSVectorStore with a real-ish mock index that returns
        pre-configured distances/indices for search().

        entries: list of dicts with keys: user_id, report_id, chunk_index,
                 text_chunk, dist (L2 distance to return).
        """
        from app.core.vector_store import FAISSVectorStore

        store = FAISSVectorStore.__new__(FAISSVectorStore)
        store._dimension = 384
        store._index_path = "/tmp/test_faiss"
        store._metadata = [
            {
                "user_id": e["user_id"],
                "report_id": e["report_id"],
                "chunk_index": e["chunk_index"],
                "text_chunk": e["text_chunk"],
            }
            for e in entries
        ]

        dists = np.array([[e["dist"] for e in entries]], dtype=np.float32)
        idxs = np.array([[i for i in range(len(entries))]], dtype=np.int64)

        mock_index = MagicMock()
        mock_index.ntotal = len(entries)
        mock_index.search.return_value = (dists, idxs)
        store._index = mock_index
        return store

    def test_empty_index_returns_empty_list(self):
        """search() on an empty index must return []."""
        from app.core.vector_store import FAISSVectorStore
        store = FAISSVectorStore.__new__(FAISSVectorStore)
        store._dimension = 384
        store._index_path = "/tmp/test"
        store._metadata = []
        mock_index = MagicMock()
        mock_index.ntotal = 0
        store._index = mock_index
        result = store.search(_make_embedding(), user_id="u1", threshold=0.0)
        assert result == []

    def test_user_isolation_excludes_other_users(self):
        """Results belonging to a different user_id must be excluded."""
        entries = [
            {"user_id": "user-A", "report_id": "r1", "chunk_index": 0, "text_chunk": "A", "dist": 0.1},
            {"user_id": "user-B", "report_id": "r2", "chunk_index": 0, "text_chunk": "B", "dist": 0.1},
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="user-A", threshold=0.0)
        assert all(r["user_id"] == "user-A" for r in results)
        assert len(results) == 1

    def test_user_isolation_returns_only_own_results(self):
        """Only results for the querying user are returned, even when others score higher."""
        entries = [
            {"user_id": "user-X", "report_id": "r1", "chunk_index": 0, "text_chunk": "X", "dist": 0.0},
            {"user_id": "user-Y", "report_id": "r2", "chunk_index": 0, "text_chunk": "Y", "dist": 0.5},
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="user-Y", threshold=0.0)
        assert len(results) == 1
        assert results[0]["user_id"] == "user-Y"

    def test_threshold_filters_low_score_results(self):
        """Results with score below threshold must be excluded."""
        # dist=10 → score = 1/(1+10) ≈ 0.091 — below threshold 0.5
        entries = [
            {"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "low", "dist": 10.0},
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="u1", threshold=0.5)
        assert results == []

    def test_threshold_includes_high_score_results(self):
        """Results with score at or above threshold must be included."""
        # dist=0 → score = 1/(1+0) = 1.0 — above any reasonable threshold
        entries = [
            {"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "perfect", "dist": 0.0},
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="u1", threshold=0.5)
        assert len(results) == 1
        assert results[0]["score"] == pytest.approx(1.0)

    def test_results_sorted_by_score_descending(self):
        """Results must be sorted by score in descending order."""
        entries = [
            {"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "low", "dist": 5.0},
            {"user_id": "u1", "report_id": "r1", "chunk_index": 1, "text_chunk": "high", "dist": 0.1},
            {"user_id": "u1", "report_id": "r1", "chunk_index": 2, "text_chunk": "mid", "dist": 1.0},
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="u1", threshold=0.0)
        scores = [r["score"] for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_returns_at_most_top_k_retrieval(self):
        """search() must return at most settings.TOP_K_RETRIEVAL results."""
        from app.core.vector_store import FAISSVectorStore
        from app.config import settings

        n = settings.TOP_K_RETRIEVAL + 3
        entries = [
            {"user_id": "u1", "report_id": "r1", "chunk_index": i, "text_chunk": f"c{i}", "dist": float(i) * 0.01}
            for i in range(n)
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="u1", threshold=0.0)
        assert len(results) <= settings.TOP_K_RETRIEVAL

    def test_result_dict_has_required_keys(self):
        """Each result dict must contain faiss_index, user_id, report_id, chunk_index, text_chunk, score."""
        entries = [
            {"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "hello", "dist": 0.0},
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="u1", threshold=0.0)
        assert len(results) == 1
        expected_keys = {"faiss_index", "user_id", "report_id", "chunk_index", "text_chunk", "score"}
        assert expected_keys == set(results[0].keys())

    def test_score_formula_l2_to_similarity(self):
        """score must equal 1 / (1 + dist) for each result."""
        dist_val = 3.0
        entries = [
            {"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "x", "dist": dist_val},
        ]
        store = self._make_populated_store(entries)
        results = store.search(_make_embedding(), user_id="u1", threshold=0.0)
        expected_score = 1.0 / (1.0 + dist_val)
        assert results[0]["score"] == pytest.approx(expected_score)

    def test_default_threshold_from_settings(self):
        """When threshold is not passed, settings.SIMILARITY_THRESHOLD is used."""
        from app.config import settings
        # dist that produces score just below the default threshold
        low_dist = (1.0 / settings.SIMILARITY_THRESHOLD) - 1.0 + 0.1
        entries = [
            {"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "x", "dist": low_dist},
        ]
        store = self._make_populated_store(entries)
        # No threshold arg — should use settings.SIMILARITY_THRESHOLD and filter this out
        results = store.search(_make_embedding(), user_id="u1")
        assert results == []


# ===========================================================================
# TestFAISSVectorStorePersistence — Requirements 6.5
# ===========================================================================

class TestFAISSVectorStorePersistence:
    """Tests for FAISSVectorStore.save() and load()."""

    def _make_store_with_real_faiss_or_mock(self):
        """
        Return a FAISSVectorStore instance, using real faiss if available,
        otherwise a mock that simulates write_index / read_index.
        """
        try:
            import faiss as _faiss  # noqa: F401
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore(dimension=384)
            return store, False  # (store, is_mocked)
        except Exception:
            pass

        # Fallback: mock faiss entirely
        mock_faiss = MagicMock()
        mock_index = MagicMock()
        mock_index.ntotal = 0
        mock_faiss.IndexFlatL2.return_value = mock_index

        with patch("app.core.vector_store.faiss", mock_faiss):
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore.__new__(FAISSVectorStore)
            store._dimension = 384
            store._index_path = "/tmp/test_faiss"
            store._index = mock_index
            store._metadata = []
        return store, True

    def test_save_writes_index_file(self, tmp_path):
        """save() must create a .index file at the given path."""
        mock_faiss = MagicMock()
        mock_index = MagicMock()
        mock_index.ntotal = 0
        mock_faiss.IndexFlatL2.return_value = mock_index

        with patch("app.core.vector_store.faiss", mock_faiss):
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore.__new__(FAISSVectorStore)
            store._dimension = 384
            store._index_path = str(tmp_path / "idx")
            store._index = mock_index
            store._metadata = []

            save_path = str(tmp_path / "idx")
            store.save(save_path)

        mock_faiss.write_index.assert_called_once_with(mock_index, f"{save_path}.index")

    def test_save_writes_meta_json_file(self, tmp_path):
        """save() must create a .meta.json file with the metadata list."""
        mock_faiss = MagicMock()
        mock_index = MagicMock()
        mock_index.ntotal = 0
        mock_faiss.IndexFlatL2.return_value = mock_index

        with patch("app.core.vector_store.faiss", mock_faiss):
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore.__new__(FAISSVectorStore)
            store._dimension = 384
            store._index_path = str(tmp_path / "idx")
            store._index = mock_index
            store._metadata = [{"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "hi"}]

            save_path = str(tmp_path / "idx")
            store.save(save_path)

        meta_file = tmp_path / "idx.meta.json"
        assert meta_file.exists()
        loaded = json.loads(meta_file.read_text())
        assert loaded == store._metadata

    def test_load_restores_index_and_metadata(self, tmp_path):
        """load() must restore the index and metadata from disk."""
        meta = [{"user_id": "u1", "report_id": "r1", "chunk_index": 0, "text_chunk": "restored"}]
        meta_file = tmp_path / "idx.meta.json"
        meta_file.write_text(json.dumps(meta))

        # Create a dummy .index file so Path.exists() returns True
        index_file = tmp_path / "idx.index"
        index_file.write_bytes(b"fake")

        mock_faiss = MagicMock()
        restored_index = MagicMock()
        restored_index.ntotal = 1
        mock_faiss.read_index.return_value = restored_index

        with patch("app.core.vector_store.faiss", mock_faiss):
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore.__new__(FAISSVectorStore)
            store._dimension = 384
            store._index_path = str(tmp_path / "idx")
            store._index = MagicMock()
            store._metadata = []

            store.load(str(tmp_path / "idx"))

        mock_faiss.read_index.assert_called_once_with(str(index_file))
        assert store._metadata == meta

    def test_load_missing_index_file_keeps_empty_index(self, tmp_path):
        """load() with no .index file must leave the index unchanged (empty)."""
        mock_faiss = MagicMock()
        empty_index = MagicMock()
        empty_index.ntotal = 0
        mock_faiss.IndexFlatL2.return_value = empty_index

        with patch("app.core.vector_store.faiss", mock_faiss):
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore.__new__(FAISSVectorStore)
            store._dimension = 384
            store._index_path = str(tmp_path / "nonexistent")
            store._index = empty_index
            store._metadata = []

            store.load(str(tmp_path / "nonexistent"))

        mock_faiss.read_index.assert_not_called()
        assert store._metadata == []

    def test_load_missing_meta_json_sets_empty_metadata(self, tmp_path):
        """load() with a .index file but no .meta.json must set metadata to []."""
        index_file = tmp_path / "idx.index"
        index_file.write_bytes(b"fake")

        mock_faiss = MagicMock()
        restored_index = MagicMock()
        restored_index.ntotal = 0
        mock_faiss.read_index.return_value = restored_index

        with patch("app.core.vector_store.faiss", mock_faiss):
            from app.core.vector_store import FAISSVectorStore
            store = FAISSVectorStore.__new__(FAISSVectorStore)
            store._dimension = 384
            store._index_path = str(tmp_path / "idx")
            store._index = MagicMock()
            store._metadata = [{"stale": True}]

            store.load(str(tmp_path / "idx"))

        assert store._metadata == []
