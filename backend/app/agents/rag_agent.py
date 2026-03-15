"""
RAG Agent - Retrieval Augmented Generation for question answering
"""
import asyncio
import logging
import time
from typing import Optional

import numpy as np

from app.config import settings
from app.core.vector_store import get_vector_store

# System prompt that prohibits medical diagnosis and treatment advice
_SYSTEM_PROMPT = (
    "You are a helpful medical records assistant. Your role is to explain information "
    "found in the user's medical records in clear, educational language.\n\n"
    "STRICT PROHIBITIONS - you must NEVER:\n"
    "- Provide a medical diagnosis or suggest the user has any condition\n"
    "- Recommend treatments, therapies, or medical procedures\n"
    "- Advise on medication dosages or prescribe medications\n"
    "- Use phrases such as 'you should', 'I recommend', 'you have', or 'diagnosis'\n\n"
    "Always ground your response in the provided document excerpts. "
    "If the answer cannot be found in the provided excerpts, say so clearly. "
    "Do not speculate beyond what the documents state."
)

logger = logging.getLogger(__name__)

# Attempt to import sentence-transformers
try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    logger.warning(
        "sentence-transformers not installed. Query embedding generation will be unavailable. "
        "Install with: pip install sentence-transformers"
    )

# Attempt to import google-generativeai
try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    genai = None  # type: ignore[assignment]
    GENAI_AVAILABLE = False
    logger.warning(
        "google-generativeai not installed. LLM response generation will be unavailable. "
        "Install with: pip install google-generativeai"
    )

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384


class RAGAgent:
    """
    Handles question answering using RAG:
    - Generates query embeddings
    - Performs similarity search in FAISS
    - Retrieves relevant chunks
    - Generates responses using Gemini API
    """

    def __init__(self):
        """Initialize RAG agent with embedding model and LLM client"""
        self.embedding_model: Optional["SentenceTransformer"] = None

        if SENTENCE_TRANSFORMERS_AVAILABLE:
            try:
                self.embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
                logger.info(
                    "RAGAgent: Sentence Transformer model '%s' loaded (dim=%d).",
                    EMBEDDING_MODEL_NAME,
                    EMBEDDING_DIMENSION,
                )
            except Exception as exc:
                logger.warning(
                    "RAGAgent: Failed to load Sentence Transformer model '%s': %s. "
                    "Query embedding generation will be unavailable.",
                    EMBEDDING_MODEL_NAME,
                    exc,
                )
        else:
            logger.warning(
                "RAGAgent: sentence-transformers not installed. "
                "Install with: pip install sentence-transformers"
            )

    def generate_query_embedding(self, query: str) -> np.ndarray:
        """
        Generate a 384-dimensional embedding for a user query string.

        Uses the same Sentence Transformer model (all-MiniLM-L6-v2) as the
        IngestionAgent to ensure embedding space compatibility for FAISS search.

        Args:
            query: The user's question or search string.

        Returns:
            np.ndarray of shape (384,) representing the query embedding.

        Raises:
            ValueError: If the query is empty or whitespace-only.
            RuntimeError: If the Sentence Transformer model is not available.
        """
        if not query or not query.strip():
            raise ValueError("Query must be a non-empty string.")

        if self.embedding_model is None:
            raise RuntimeError(
                "Sentence Transformer model is not available. "
                "Install sentence-transformers with: pip install sentence-transformers"
            )

        try:
            embedding = self.embedding_model.encode(
                query.strip(), convert_to_numpy=True, show_progress_bar=False, batch_size=1
            )
            embedding = np.array(embedding, dtype=np.float32)
            logger.debug(
                "Generated query embedding: shape=%s, dtype=%s",
                embedding.shape,
                embedding.dtype,
            )
            return embedding
        except Exception as exc:
            logger.error("Query embedding generation failed: %s", exc)
            raise

    def build_rag_prompt(self, question: str, chunks: list[dict]) -> dict:
        """
        Build a structured prompt dict for the Gemini 2.5 Flash API.

        Constructs a system prompt that prohibits medical diagnosis and treatment
        advice, and a user prompt that includes the retrieved document chunks
        (with source metadata) followed by the user's question.

        Args:
            question: The user's question about their medical records.
            chunks: List of retrieved chunk dicts, each containing at minimum:
                - text_chunk (str): The retrieved text.
                - report_id (str): Source report identifier.
                - score (float): Similarity score.
                Optionally: chunk_index (int), faiss_index (int).

        Returns:
            A dict with:
            - "system_prompt" (str): Safety-focused system instructions.
            - "user_prompt" (str): Formatted context chunks + question.
            - "generation_config" (dict): Gemini API generation parameters
              (temperature=0.3, max_output_tokens=500).

        Raises:
            ValueError: If question is empty or chunks is not a list.
        """
        if not question or not question.strip():
            raise ValueError("Question must be a non-empty string.")
        if not isinstance(chunks, list):
            raise ValueError("chunks must be a list.")

        # Build the context section from retrieved chunks
        context_parts = []
        for i, chunk in enumerate(chunks, start=1):
            text = chunk.get("text_chunk", "")
            report_id = chunk.get("report_id", "unknown")
            score = chunk.get("score", 0.0)
            context_parts.append(
                f"[Excerpt {i} | Source report: {report_id} | Relevance: {score:.2f}]\n{text}"
            )

        if context_parts:
            context_block = "\n\n".join(context_parts)
            user_prompt = (
                f"The following excerpts are from your medical records:\n\n"
                f"{context_block}\n\n"
                f"Based only on the excerpts above, please answer the following question:\n"
                f"{question.strip()}"
            )
        else:
            user_prompt = (
                "No relevant excerpts were found in your medical records for this question.\n\n"
                f"Question: {question.strip()}"
            )

        return {
            "system_prompt": _SYSTEM_PROMPT,
            "user_prompt": user_prompt,
            "generation_config": {
                "temperature": 0.3,
                "max_output_tokens": 500,
            },
        }

    # Exponential backoff delays in seconds: 1, 2, 4, 8
    _BACKOFF_DELAYS = [1, 2, 4, 8]

    def _call_gemini_with_backoff(self, prompt_dict: dict) -> str:
        """
        Call the Gemini 2.5 Flash API with exponential backoff for rate limit errors.

        Retries up to 4 times with delays of 1s, 2s, 4s, 8s on rate limit errors.
        Raises RuntimeError with service unavailable message if the API is unavailable.

        Args:
            prompt_dict: Dict with system_prompt, user_prompt, and generation_config.

        Returns:
            Generated text response from Gemini.

        Raises:
            RuntimeError: If the API is unavailable (non-rate-limit error) or all retries exhausted.
        """
        import app.agents.rag_agent as _self_module
        _genai = _self_module.genai
        if _genai is None:
            raise RuntimeError("google-generativeai package is not installed")

        _genai.configure(api_key=settings.GEMINI_API_KEY)
        model = _genai.GenerativeModel(
            model_name=settings.GEMINI_MODEL,
            system_instruction=prompt_dict["system_prompt"],
        )
        generation_config = _genai.types.GenerationConfig(
            temperature=prompt_dict["generation_config"]["temperature"],
            max_output_tokens=prompt_dict["generation_config"]["max_output_tokens"],
        )

        last_exception = None
        for attempt, delay in enumerate(self._BACKOFF_DELAYS):
            try:
                response = model.generate_content(
                    prompt_dict["user_prompt"],
                    generation_config=generation_config,
                )
                return response.text
            except Exception as exc:
                exc_str = str(exc).lower()
                # Detect rate limit errors (429 / quota exceeded / resource exhausted)
                is_rate_limit = any(
                    keyword in exc_str
                    for keyword in ("429", "rate limit", "quota", "resource_exhausted", "resource exhausted")
                )
                if is_rate_limit:
                    last_exception = exc
                    logger.warning(
                        "Gemini API rate limit hit (attempt %d/%d). Retrying in %ds. Error: %s",
                        attempt + 1,
                        len(self._BACKOFF_DELAYS),
                        delay,
                        exc,
                    )
                    time.sleep(delay)
                    continue
                # Non-rate-limit error → service unavailable
                logger.error("Gemini API unavailable: %s", exc)
                raise RuntimeError(
                    f"LLM service unavailable: {exc}"
                ) from exc

        # All retries exhausted
        raise RuntimeError(
            f"LLM service unavailable after {len(self._BACKOFF_DELAYS)} retries due to rate limiting: "
            f"{last_exception}"
        ) from last_exception

    async def answer_question(self, question: str, user_id: str) -> dict:
        """
        Answer user question using RAG pipeline

        Args:
            question: User's question about their medical records
            user_id: UUID of user asking the question

        Returns:
            Dict with: answer (str), sources (list of {report_id, relevance_score}),
            grounding_score (float).
            Returns None if no relevant chunks found.

        Raises:
            RuntimeError: If Gemini API key is not configured, model unavailable,
                          or service unavailable after retries.
        """
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured")

        chunks = self.retrieve_chunks(question, user_id)

        if not chunks:
            return None

        prompt_dict = self.build_rag_prompt(question, chunks)

        loop = asyncio.get_event_loop()
        try:
            answer = await asyncio.wait_for(
                loop.run_in_executor(None, self._call_gemini_with_backoff, prompt_dict),
                timeout=settings.RAG_RESPONSE_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            raise asyncio.TimeoutError(
                f"RAG response generation exceeded {settings.RAG_RESPONSE_TIMEOUT_SECONDS}s timeout"
            )

        sources = [
            {"report_id": chunk["report_id"], "relevance_score": chunk["score"]}
            for chunk in chunks
        ]

        return {
            "answer": answer,
            "sources": sources,
            "grounding_score": 1.0,
            "chunks": chunks,  # raw chunks for critic grounding validation
        }

    def search_similar_chunks(
        self,
        query_embedding: np.ndarray,
        user_id: str,
        k: int = 10,
        threshold: float = None,
    ) -> list[dict]:
        """
        Search FAISS for chunks similar to the query embedding, filtered by user_id.

        Retrieves up to `k` candidates from FAISS, then filters to those with
        similarity score >= threshold (default: settings.SIMILARITY_THRESHOLD = 0.7),
        returning at most settings.TOP_K_RETRIEVAL (5) results sorted by score descending.

        Args:
            query_embedding: 1-D numpy array of shape (384,).
            user_id: Only return results belonging to this user.
            k: Number of candidates to retrieve from FAISS before filtering (default 10).
            threshold: Minimum similarity score (0-1). Defaults to settings.SIMILARITY_THRESHOLD.

        Returns:
            List of result dicts, each containing:
            faiss_index, user_id, report_id, chunk_index, text_chunk, score.
            Results are sorted by score descending, filtered by threshold, capped at TOP_K_RETRIEVAL.
        """
        vector_store = get_vector_store()
        return vector_store.search(query_embedding, user_id, k=k, threshold=threshold)

    def retrieve_chunks(
        self,
        query: str,
        user_id: str,
    ) -> list[dict]:
        """
        Full retrieval pipeline: embed query → similarity search → threshold filter → top-5.

        This is the primary entry point for chunk retrieval in the RAG pipeline.
        Combines query embedding generation and similarity search with threshold
        filtering (> 0.7) and top-k capping (5 results).

        Args:
            query: The user's question or search string.
            user_id: UUID of the user; results are isolated to this user only.

        Returns:
            Up to TOP_K_RETRIEVAL (5) result dicts sorted by score descending,
            each with: faiss_index, user_id, report_id, chunk_index, text_chunk, score.
            Returns empty list if no chunks exceed the similarity threshold.

        Raises:
            ValueError: If query is empty.
            RuntimeError: If the embedding model is not available.
        """
        query_embedding = self.generate_query_embedding(query)
        chunks = self.search_similar_chunks(query_embedding, user_id)
        logger.debug(
            "retrieve_chunks: query=%r user_id=%s → %d chunks above threshold",
            query[:50],
            user_id,
            len(chunks),
        )
        return chunks
