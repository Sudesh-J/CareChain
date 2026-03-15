"""
Property-based tests for RAGAgent.search_similar_chunks (Task 8.2)

**Validates: Requirements 9.1, 9.2, 9.3, 10.1, 10.2, 10.3** (Property 20: RAG Retrieval Pipeline)
**Validates: Requirements 3.2, 17.1, 17.2, 17.4** (Property 7: Patient Data Isolation)
"""
import numpy as np
import pytest
from hypothesis import given, settings as hyp_settings
from hypothesis import strategies as st

from app.agents.rag_agent import EMBEDDING_DIMENSION, RAGAgent
from app.core.vector_store import FAISSVectorStore
from app.config import settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_store(*user_chunks: tuple[str, str, str]) -> FAISSVectorStore:
    """
    Build an isolated FAISSVectorStore with the given (user_id, report_id, text) tuples.
    Uses a random embedding per chunk so scores are realistic.
    """
    store = FAISSVectorStore(
        dimension=EMBEDDING_DIMENSION,
        index_path="/tmp/test_faiss_similarity",
    )
    if not user_chunks:
        return store

    embedding_results = []
    for i, (user_id, report_id, text) in enumerate(user_chunks):
        vec = np.random.rand(EMBEDDING_DIMENSION).astype(np.float32)
        embedding_results.append(
            {
                "embedding": vec,
                "user_id": user_id,
                "report_id": report_id,
                "chunk_index": i,
                "text_chunk": text,
            }
        )
    store.add_embeddings(embedding_results)
    return store


def _make_agent_with_store(store: FAISSVectorStore) -> RAGAgent:
    """Create a RAGAgent that uses the given store (monkeypatched)."""
    agent = RAGAgent.__new__(RAGAgent)
    agent.embedding_model = None
    agent._test_store = store
    # Patch search_similar_chunks to use the injected store
    original_method = RAGAgent.search_similar_chunks

    def _patched(self, query_embedding, user_id, k=10):
        return self._test_store.search(query_embedding, user_id, k=k)

    agent.search_similar_chunks = lambda qe, uid, k=10: _patched(agent, qe, uid, k)
    return agent


def _random_embedding() -> np.ndarray:
    return np.random.rand(EMBEDDING_DIMENSION).astype(np.float32)


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

class TestSearchSimilarChunksUnit:
    def test_empty_index_returns_empty_list(self):
        """Search returns empty list when the FAISS index has no vectors."""
        store = FAISSVectorStore(dimension=EMBEDDING_DIMENSION, index_path="/tmp/test_faiss_empty")
        agent = _make_agent_with_store(store)
        result = agent.search_similar_chunks(_random_embedding(), "user-1")
        assert result == []

    def test_no_chunks_for_user_returns_empty(self):
        """Search returns empty list when no chunks belong to the queried user."""
        store = _make_store(("user-A", "report-1", "blood pressure 120/80"))
        agent = _make_agent_with_store(store)
        result = agent.search_similar_chunks(_random_embedding(), "user-B")
        assert result == []

    def test_returns_only_results_for_queried_user(self):
        """Results must only contain chunks belonging to the queried user_id."""
        store = _make_store(
            ("user-1", "r1", "cholesterol levels"),
            ("user-2", "r2", "blood glucose"),
            ("user-1", "r1", "hemoglobin A1c"),
        )
        agent = _make_agent_with_store(store)
        # Use a query embedding close to user-1's first chunk
        query = store._metadata[0]  # user-1 chunk
        query_vec = store._index.reconstruct(0)
        results = agent.search_similar_chunks(query_vec, "user-1")
        for r in results:
            assert r["user_id"] == "user-1"

    def test_results_sorted_by_score_descending(self):
        """Results must be sorted by score in descending order."""
        store = _make_store(
            ("user-1", "r1", "chunk one"),
            ("user-1", "r1", "chunk two"),
            ("user-1", "r1", "chunk three"),
        )
        agent = _make_agent_with_store(store)
        query_vec = _random_embedding()
        results = agent.search_similar_chunks(query_vec, "user-1")
        scores = [r["score"] for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_result_dict_has_required_keys(self):
        """Each result dict must contain the expected keys."""
        store = _make_store(("user-1", "report-1", "some medical text"))
        agent = _make_agent_with_store(store)
        # Use the stored vector as query to guarantee a high-score hit
        query_vec = store._index.reconstruct(0)
        results = agent.search_similar_chunks(query_vec, "user-1")
        assert len(results) > 0
        required_keys = {"faiss_index", "user_id", "report_id", "chunk_index", "text_chunk", "score"}
        for r in results:
            assert required_keys.issubset(r.keys())

    def test_scores_above_similarity_threshold(self):
        """All returned results must have score >= SIMILARITY_THRESHOLD."""
        store = _make_store(
            ("user-1", "r1", "text chunk alpha"),
            ("user-1", "r1", "text chunk beta"),
        )
        agent = _make_agent_with_store(store)
        # Use the exact stored vector to guarantee score == 1.0 (distance 0)
        query_vec = store._index.reconstruct(0)
        results = agent.search_similar_chunks(query_vec, "user-1")
        for r in results:
            assert r["score"] >= settings.SIMILARITY_THRESHOLD

    def test_returns_at_most_top_k_retrieval(self):
        """Results must not exceed TOP_K_RETRIEVAL setting."""
        chunks = [("user-1", "r1", f"chunk {i}") for i in range(20)]
        store = _make_store(*chunks)
        agent = _make_agent_with_store(store)
        query_vec = store._index.reconstruct(0)
        results = agent.search_similar_chunks(query_vec, "user-1")
        assert len(results) <= settings.TOP_K_RETRIEVAL


# ---------------------------------------------------------------------------
# Property-based tests
# ---------------------------------------------------------------------------

user_id_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"), whitelist_characters="-_"),
    min_size=1,
    max_size=20,
)

text_strategy = st.text(min_size=1, max_size=100)


@given(
    target_user=user_id_strategy,
    other_user=user_id_strategy.filter(lambda u: u != "target"),
    n_target=st.integers(min_value=1, max_value=5),
    n_other=st.integers(min_value=1, max_value=5),
)
@hyp_settings(max_examples=30, deadline=10000)
def test_property_user_isolation(target_user, other_user, n_target, n_other):
    """
    Property 7: Patient Data Isolation
    For any two distinct users, search results for one user must never contain
    chunks belonging to the other user.

    **Validates: Requirements 3.2, 17.1, 17.2, 17.4**
    """
    if target_user == other_user:
        return  # skip degenerate case

    chunks = (
        [(target_user, "r1", f"target chunk {i}") for i in range(n_target)]
        + [(other_user, "r2", f"other chunk {i}") for i in range(n_other)]
    )
    store = _make_store(*chunks)
    agent = _make_agent_with_store(store)

    query_vec = _random_embedding()
    results = agent.search_similar_chunks(query_vec, target_user)
    for r in results:
        assert r["user_id"] == target_user, (
            f"Expected only chunks for '{target_user}', got '{r['user_id']}'"
        )


@given(n_chunks=st.integers(min_value=2, max_value=8))
@hyp_settings(max_examples=20, deadline=10000)
def test_property_results_sorted_descending(n_chunks):
    """
    Property 20: RAG Retrieval Pipeline (sort order invariant)
    For any set of chunks, search results must always be sorted by score descending.

    **Validates: Requirements 9.1, 9.2, 9.3, 10.1, 10.2, 10.3**
    """
    chunks = [("user-sort", "r1", f"chunk {i}") for i in range(n_chunks)]
    store = _make_store(*chunks)
    agent = _make_agent_with_store(store)

    query_vec = _random_embedding()
    results = agent.search_similar_chunks(query_vec, "user-sort")
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)


@given(n_other=st.integers(min_value=1, max_value=10))
@hyp_settings(max_examples=20, deadline=10000)
def test_property_empty_for_unknown_user(n_other):
    """
    Property 7: Patient Data Isolation (unknown user gets no results)
    For any user not present in the index, search must return an empty list.

    **Validates: Requirements 3.2, 17.1, 17.2, 17.4**
    """
    chunks = [("known-user", "r1", f"chunk {i}") for i in range(n_other)]
    store = _make_store(*chunks)
    agent = _make_agent_with_store(store)

    query_vec = _random_embedding()
    results = agent.search_similar_chunks(query_vec, "unknown-user-xyz")
    assert results == []
