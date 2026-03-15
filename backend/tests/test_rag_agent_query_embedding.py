"""
Tests for RAGAgent.generate_query_embedding (Task 8.1)
"""
import numpy as np
import pytest

from app.agents.rag_agent import EMBEDDING_DIMENSION, RAGAgent


@pytest.fixture(scope="module")
def rag_agent():
    """Shared RAGAgent instance (model load is expensive)."""
    return RAGAgent()


class TestGenerateQueryEmbedding:
    def test_returns_numpy_array(self, rag_agent):
        embedding = rag_agent.generate_query_embedding("What is my blood pressure?")
        assert isinstance(embedding, np.ndarray)

    def test_correct_dimension(self, rag_agent):
        embedding = rag_agent.generate_query_embedding("What medications am I taking?")
        assert embedding.shape == (EMBEDDING_DIMENSION,)

    def test_float32_dtype(self, rag_agent):
        embedding = rag_agent.generate_query_embedding("Show me my lab results.")
        assert embedding.dtype == np.float32

    def test_different_queries_produce_different_embeddings(self, rag_agent):
        e1 = rag_agent.generate_query_embedding("What is my cholesterol level?")
        e2 = rag_agent.generate_query_embedding("When was my last surgery?")
        assert not np.allclose(e1, e2)

    def test_same_query_produces_same_embedding(self, rag_agent):
        query = "What is my blood glucose level?"
        e1 = rag_agent.generate_query_embedding(query)
        e2 = rag_agent.generate_query_embedding(query)
        np.testing.assert_array_equal(e1, e2)

    def test_whitespace_stripped_before_encoding(self, rag_agent):
        e1 = rag_agent.generate_query_embedding("blood pressure")
        e2 = rag_agent.generate_query_embedding("  blood pressure  ")
        np.testing.assert_array_equal(e1, e2)

    def test_empty_string_raises_value_error(self, rag_agent):
        with pytest.raises(ValueError):
            rag_agent.generate_query_embedding("")

    def test_whitespace_only_raises_value_error(self, rag_agent):
        with pytest.raises(ValueError):
            rag_agent.generate_query_embedding("   ")

    def test_embedding_is_not_all_zeros(self, rag_agent):
        embedding = rag_agent.generate_query_embedding("What are my allergies?")
        assert not np.all(embedding == 0)

    def test_model_unavailable_raises_runtime_error(self):
        agent = RAGAgent.__new__(RAGAgent)
        agent.embedding_model = None
        with pytest.raises(RuntimeError, match="Sentence Transformer model is not available"):
            agent.generate_query_embedding("test query")
