"""
Orchestrator Agent - Coordinates workflow between specialized agents
"""
import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional

from app.agents.ingestion_agent import IngestionAgent
from app.agents.timeline_agent import TimelineAgent
from app.agents.rag_agent import RAGAgent
from app.agents.critic_agent import CriticAgent

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3
_RETRY_DELAYS = [1, 2, 4]  # exponential backoff in seconds

# Circuit breaker configuration
_CIRCUIT_BREAKER_THRESHOLD = 5   # consecutive failures before opening circuit
_CIRCUIT_BREAKER_COOLDOWN = 60   # seconds before attempting to close circuit


class WorkflowStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class WorkflowState:
    workflow_id: str
    workflow_type: str
    status: WorkflowStatus = WorkflowStatus.PENDING
    current_step: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Circuit Breaker state (class-level, shared across Orchestrator instances)
# ---------------------------------------------------------------------------

@dataclass
class _CircuitBreakerState:
    """Tracks circuit breaker state for a named service."""
    consecutive_failures: int = 0
    opened_at: Optional[datetime] = None

    def is_open(self) -> bool:
        """Return True if the circuit is open (service should be bypassed)."""
        if self.opened_at is None:
            return False
        elapsed = (datetime.now(timezone.utc) - self.opened_at).total_seconds()
        if elapsed >= _CIRCUIT_BREAKER_COOLDOWN:
            # Cooldown elapsed — reset and allow a probe attempt
            self.consecutive_failures = 0
            self.opened_at = None
            return False
        return True

    def record_failure(self) -> None:
        self.consecutive_failures += 1
        if self.consecutive_failures >= _CIRCUIT_BREAKER_THRESHOLD:
            if self.opened_at is None:
                self.opened_at = datetime.now(timezone.utc)
                logger.error(
                    "Circuit breaker OPENED after %d consecutive failures",
                    self.consecutive_failures,
                )

    def record_success(self) -> None:
        if self.consecutive_failures > 0:
            logger.info("Circuit breaker CLOSED after successful call")
        self.consecutive_failures = 0
        self.opened_at = None


# ---------------------------------------------------------------------------
# Retry helper
# ---------------------------------------------------------------------------

async def _with_retry(coro_fn, label: str):
    """
    Execute an async callable with up to _MAX_RETRIES attempts and exponential backoff.

    Args:
        coro_fn: Zero-argument async callable that returns the coroutine to run.
        label: Human-readable label used in log messages.

    Returns:
        The result of the successful call.

    Raises:
        The last exception if all attempts fail.
    """
    last_exc: Optional[Exception] = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            return await coro_fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < _MAX_RETRIES:
                delay = _RETRY_DELAYS[attempt - 1]
                logger.warning(
                    "%s failed on attempt %d/%d: %s. Retrying in %ds…",
                    label,
                    attempt,
                    _MAX_RETRIES,
                    exc,
                    delay,
                )
                await asyncio.sleep(delay)
            else:
                logger.error(
                    "%s failed after %d attempts: %s",
                    label,
                    _MAX_RETRIES,
                    exc,
                )
    raise last_exc  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Structured error logging helper
# ---------------------------------------------------------------------------

def _log_error(
    event: str,
    error: Exception,
    *,
    user_id: Optional[str] = None,
    request_id: Optional[str] = None,
    error_type: Optional[str] = None,
    **extra: Any,
) -> None:
    """
    Log a structured error with timestamp, user_id, request_id, and error type.
    Stack traces are only included in logs, never exposed to users.
    """
    record: Dict[str, Any] = {
        "event": event,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type or type(error).__name__,
        "error_message": str(error),
        "user_id": str(user_id) if user_id else None,
        "request_id": str(request_id) if request_id else None,
    }
    record.update(extra)
    logger.error("Orchestrator error: %s", record, exc_info=True)


# ---------------------------------------------------------------------------
# User-friendly error message mapping
# ---------------------------------------------------------------------------

def _user_friendly_message(exc: Exception) -> str:
    """
    Map an internal exception to a user-friendly message.
    Never exposes stack traces or internal implementation details.
    """
    # Check by type first (e.g. asyncio.TimeoutError has empty str())
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return "The request timed out. Please try again."

    exc_str = str(exc).lower()
    if "circuit" in exc_str or "service unavailable" in exc_str:
        return "The AI service is temporarily unavailable. Please try again later."
    if "timeout" in exc_str or "timed out" in exc_str:
        return "The request timed out. Please try again."
    if "no relevant" in exc_str or "not found" in exc_str:
        return "No relevant information found in your medical records for this query."
    if "rate limit" in exc_str or "quota" in exc_str:
        return "The AI service is busy. Please try again in a moment."
    if "extraction" in exc_str or "ocr" in exc_str or "pdf" in exc_str:
        return "Document processing encountered an issue. Please try uploading again."
    if "embedding" in exc_str:
        return "Document indexing encountered an issue. Please try again."
    # Generic fallback — never expose internal details
    return "An unexpected error occurred. Please try again or contact support."


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class Orchestrator:
    """
    Coordinates execution of specialized agents for document processing and Q&A workflows.

    Class-level circuit breaker state is shared across all instances to correctly
    track consecutive Gemini API failures.
    """

    # Class-level circuit breaker for Gemini API
    _gemini_circuit: _CircuitBreakerState = _CircuitBreakerState()

    def __init__(self):
        """Initialize orchestrator with agent references."""
        self.ingestion_agent = IngestionAgent()
        self.timeline_agent = TimelineAgent()
        self.rag_agent = RAGAgent()
        self.critic_agent = CriticAgent()
        self._workflow_states: Dict[str, WorkflowState] = {}

    def get_workflow_state(self, workflow_id: str) -> Optional[WorkflowState]:
        """Return the WorkflowState for the given workflow_id, or None if not found."""
        return self._workflow_states.get(workflow_id)

    def _create_workflow(self, workflow_type: str) -> WorkflowState:
        """Create and register a new workflow in PENDING state."""
        workflow_id = str(uuid.uuid4())
        state = WorkflowState(workflow_id=workflow_id, workflow_type=workflow_type)
        self._workflow_states[workflow_id] = state
        return state

    def _start_workflow(self, state: WorkflowState) -> None:
        state.status = WorkflowStatus.RUNNING
        state.started_at = datetime.now(timezone.utc)

    def _complete_workflow(self, state: WorkflowState) -> None:
        state.status = WorkflowStatus.COMPLETED
        state.completed_at = datetime.now(timezone.utc)
        state.current_step = None

    def _fail_workflow(self, state: WorkflowState, error: Exception) -> None:
        state.status = WorkflowStatus.FAILED
        state.completed_at = datetime.now(timezone.utc)
        state.error = str(error)

    # ---------------------------------------------------------------------------
    # FAISS fallback: PostgreSQL full-text search
    # ---------------------------------------------------------------------------

    async def _fallback_pg_search(self, question: str, user_id: str, db) -> list[dict]:
        """
        Fall back to PostgreSQL full-text search on extracted_text when FAISS fails.

        Searches the reports table using PostgreSQL's to_tsvector / plainto_tsquery
        full-text search on the extracted_text column, filtered by user_id.

        Returns a list of chunk-like dicts compatible with the RAG pipeline.
        """
        if db is None:
            logger.warning("FAISS fallback: no DB session available, returning empty results")
            return []

        try:
            from sqlalchemy import text as sa_text

            # Sanitise question for use in plainto_tsquery (strip special chars)
            safe_query = " ".join(question.split())

            sql = sa_text(
                """
                SELECT id::text AS report_id,
                       extracted_text AS text_chunk,
                       ts_rank(to_tsvector('english', COALESCE(extracted_text, '')),
                               plainto_tsquery('english', :query)) AS score
                FROM reports
                WHERE user_id = :user_id
                  AND extracted_text IS NOT NULL
                  AND to_tsvector('english', COALESCE(extracted_text, ''))
                      @@ plainto_tsquery('english', :query)
                ORDER BY score DESC
                LIMIT 5
                """
            )
            result = await db.execute(sql, {"query": safe_query, "user_id": user_id})
            rows = result.fetchall()

            chunks = []
            for row in rows:
                chunks.append({
                    "report_id": row.report_id,
                    "text_chunk": (row.text_chunk or "")[:2000],  # cap chunk size
                    "score": float(row.score),
                    "chunk_index": 0,
                    "faiss_index": -1,
                    "user_id": user_id,
                })
            logger.info(
                "FAISS fallback: PostgreSQL full-text search returned %d results for user %s",
                len(chunks),
                user_id,
            )
            return chunks
        except Exception as exc:
            _log_error(
                "faiss_fallback_pg_search_failed",
                exc,
                user_id=user_id,
            )
            return []

    # ---------------------------------------------------------------------------
    # Circuit-breaker-aware RAG call
    # ---------------------------------------------------------------------------

    async def _call_rag_with_circuit_breaker(
        self, question: str, user_id: str, db=None
    ) -> Optional[dict]:
        """
        Call RAG agent with circuit breaker protection for the Gemini API.

        If the circuit is open, raises RuntimeError immediately without calling
        the API. On success, resets the failure counter. On failure, increments
        the counter and may open the circuit.

        Falls back to PostgreSQL full-text search if FAISS raises an exception.
        """
        if Orchestrator._gemini_circuit.is_open():
            raise RuntimeError(
                "circuit breaker open: Gemini API service unavailable. "
                "Please try again later."
            )

        # Attempt FAISS-based RAG; fall back to PG search on FAISS infrastructure failure
        try:
            result = await self.rag_agent.answer_question(question, user_id)
        except Exception as exc:
            exc_lower = str(exc).lower()
            # Detect FAISS infrastructure failures specifically.
            # We check for FAISSVectorStore / vector_store module errors by inspecting
            # the exception type name and module, not just the message string.
            exc_type_name = type(exc).__name__.lower()
            exc_module = getattr(type(exc), "__module__", "") or ""
            is_faiss_error = (
                "vector_store" in exc_module
                or "faiss" in exc_module
                or exc_type_name in ("faisserror", "faissexception")
                or "faiss index" in exc_lower
                or "vector store" in exc_lower
                or "similarity search failed" in exc_lower
            )
            if is_faiss_error:
                logger.warning(
                    "FAISS search failed for user %s, falling back to PostgreSQL full-text search: %s",
                    user_id,
                    exc,
                )
                chunks = await self._fallback_pg_search(question, user_id, db)
                if not chunks:
                    return None
                result = await self._generate_answer_from_chunks(question, user_id, chunks)
            else:
                # Gemini API failure — update circuit breaker
                Orchestrator._gemini_circuit.record_failure()
                raise

        # Record success for circuit breaker
        Orchestrator._gemini_circuit.record_success()
        return result

    async def _generate_answer_from_chunks(
        self, question: str, user_id: str, chunks: list[dict]
    ) -> Optional[dict]:
        """
        Generate a RAG answer from pre-retrieved chunks (used after FAISS fallback).
        Calls Gemini via the RAG agent's internal prompt builder.
        """
        if not chunks:
            return None

        prompt_dict = self.rag_agent.build_rag_prompt(question, chunks)

        loop = asyncio.get_event_loop()
        try:
            import asyncio as _asyncio
            from app.config import settings
            answer = await _asyncio.wait_for(
                loop.run_in_executor(
                    None, self.rag_agent._call_gemini_with_backoff, prompt_dict
                ),
                timeout=settings.RAG_RESPONSE_TIMEOUT_SECONDS,
            )
        except Exception as exc:
            Orchestrator._gemini_circuit.record_failure()
            raise

        Orchestrator._gemini_circuit.record_success()
        sources = [
            {"report_id": c["report_id"], "relevance_score": c.get("score", 0.0)}
            for c in chunks
        ]
        return {
            "answer": answer,
            "sources": sources,
            "grounding_score": 1.0,
            "chunks": chunks,
        }

    # ---------------------------------------------------------------------------
    # process_document
    # ---------------------------------------------------------------------------

    async def process_document(
        self,
        report_id: str,
        user_id: str,
        db=None,
        vector_store=None,
    ) -> dict:
        """
        Coordinate document processing workflow: Ingestion -> Timeline.

        Graceful degradation:
        - If Timeline Agent fails, the document is flagged for manual review
          but the workflow still completes successfully (ingestion result is kept).

        Database transaction protection:
        - Multi-step write operations are wrapped so that failures trigger rollback.

        Args:
            report_id: UUID of the uploaded report.
            user_id: UUID of the user who uploaded the report.
            db: Optional async DB session for persisting results.
            vector_store: Optional vector store instance for embedding storage.

        Returns:
            dict with keys ``workflow_id``, ``report_id``, ``status``, ``dates``,
            and optionally ``warnings``.
        """
        state = self._create_workflow("process_document")
        self._start_workflow(state)

        try:
            # Resolve file_path from DB when a session is available
            file_path = ""
            if db is not None:
                try:
                    from sqlalchemy import select
                    from app.models.report import Report

                    result = await db.execute(
                        select(Report).where(Report.id == report_id)
                    )
                    report = result.scalar_one_or_none()
                    if report is not None:
                        file_path = report.file_path
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Could not look up file_path for report %s: %s", report_id, exc
                    )

            # Step 1: Ingestion (with retry)
            # Wrapped in a transaction: rollback on failure to maintain consistency.
            state.current_step = "ingestion"
            try:
                await _with_retry(
                    lambda: self.ingestion_agent.process_document(
                        file_path, report_id, user_id, db, vector_store
                    ),
                    label=f"IngestionAgent.process_document(report_id={report_id})",
                )
            except Exception as exc:
                _log_error(
                    "ingestion_failed",
                    exc,
                    user_id=user_id,
                    request_id=state.workflow_id,
                    report_id=report_id,
                )
                if db is not None:
                    try:
                        await db.rollback()
                    except Exception:
                        pass
                raise

            # Step 2: Timeline extraction (with retry + graceful degradation)
            state.current_step = "timeline"
            dates: list = []
            warnings: list = []
            try:
                dates = await _with_retry(
                    lambda: self.timeline_agent.extract_timeline_events(
                        report_id, user_id, db
                    ),
                    label=f"TimelineAgent.extract_timeline_events(report_id={report_id})",
                )
            except Exception as exc:
                # Graceful degradation: timeline failure does NOT fail the workflow.
                # Flag the report for manual review and continue.
                _log_error(
                    "timeline_extraction_failed",
                    exc,
                    user_id=user_id,
                    request_id=state.workflow_id,
                    report_id=report_id,
                )
                warnings.append(
                    "Timeline extraction failed; report flagged for manual review."
                )
                logger.warning(
                    "Timeline Agent failed for report %s (user %s); "
                    "flagging for manual review and continuing. Error: %s",
                    report_id,
                    user_id,
                    exc,
                )
                # Attempt to flag the report in the DB (best-effort)
                if db is not None:
                    try:
                        from sqlalchemy import select
                        from app.models.report import Report

                        res = await db.execute(
                            select(Report).where(Report.id == report_id)
                        )
                        rpt = res.scalar_one_or_none()
                        if rpt is not None:
                            rpt.processing_status = "manual_review"
                            await db.commit()
                    except Exception as flag_exc:
                        logger.warning(
                            "Could not flag report %s for manual review: %s",
                            report_id,
                            flag_exc,
                        )

            self._complete_workflow(state)
            result_dict: dict = {
                "workflow_id": state.workflow_id,
                "report_id": report_id,
                "status": "completed",
                "dates": dates or [],
            }
            if warnings:
                result_dict["warnings"] = warnings
            return result_dict

        except Exception as exc:
            self._fail_workflow(state, exc)
            raise

    # ---------------------------------------------------------------------------
    # process_question
    # ---------------------------------------------------------------------------

    async def process_question(
        self,
        question: str,
        user_id: str,
        db=None,
    ) -> dict:
        """
        Coordinate Q&A workflow: RAG -> Critic.

        Includes circuit breaker protection for Gemini API and FAISS fallback
        to PostgreSQL full-text search.

        Args:
            question: User's question about their medical records.
            user_id: UUID of the user asking the question.
            db: Optional async DB session (used for FAISS fallback PG search).

        Returns:
            dict with keys ``workflow_id``, ``answer``, ``sources``, and ``grounding_score``.
        """
        state = self._create_workflow("process_question")
        self._start_workflow(state)

        try:
            # Step 1: RAG retrieval + generation (with retry + circuit breaker)
            state.current_step = "rag"
            result = await _with_retry(
                lambda: self._call_rag_with_circuit_breaker(question, user_id, db),
                label=f"RAGAgent.answer_question(user_id={user_id})",
            )

            if result is None:
                self._complete_workflow(state)
                return {
                    "workflow_id": state.workflow_id,
                    "answer": "No relevant information found in your medical records.",
                    "sources": [],
                    "grounding_score": 0.0,
                }

            answer: str = result.get("answer", "")
            sources: list = result.get("sources", [])
            grounding_score: float = result.get("grounding_score", 0.0)

            # Step 2: Critic validation (with retry)
            state.current_step = "critic"
            source_text_chunks = [
                chunk.get("text_chunk", "") for chunk in result.get("chunks", [])
            ]
            validated_answer = await _with_retry(
                lambda: self.critic_agent.validate_response(
                    answer, source_text_chunks, question, user_id
                ),
                label=f"CriticAgent.validate_response(user_id={user_id})",
            )

            self._complete_workflow(state)
            return {
                "workflow_id": state.workflow_id,
                "answer": validated_answer,
                "sources": sources,
                "grounding_score": grounding_score,
            }

        except Exception as exc:
            _log_error(
                "process_question_failed",
                exc,
                user_id=user_id,
                request_id=state.workflow_id,
            )
            self._fail_workflow(state, exc)
            raise
