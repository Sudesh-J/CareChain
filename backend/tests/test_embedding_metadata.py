"""
Tests for Task 6.6: Store embedding metadata in PostgreSQL embeddings table.

Validates Property 15: Embedding Generation Pipeline — that after FAISS indexing,
metadata (report_id, text_chunk, chunk_index, faiss_index) is persisted to the
PostgreSQL embeddings table with correct values and foreign-key linkage.
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch, call

import numpy as np
import pytest

from app.agents.ingestion_agent import IngestionAgent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_embedding_results(n: int = 3, report_id: str = None, user_id: str = None):
    report_id = report_id or str(uuid.uuid4())
    user_id = user_id or str(uuid.uuid4())
    return [
        {
            "chunk_index": i,
            "text_chunk": f"chunk text {i}",
            "report_id": report_id,
            "user_id": user_id,
            "embedding": np.random.rand(384).astype(np.float32),
        }
        for i in range(n)
    ]


def _make_agent():
    """Return an IngestionAgent with embedding model stubbed out."""
    agent = IngestionAgent.__new__(IngestionAgent)
    agent.ocr_language = "eng"
    agent.tesseract_cmd = ""
    agent.embedding_model = MagicMock()
    return agent


# ---------------------------------------------------------------------------
# store_embedding_metadata
# ---------------------------------------------------------------------------

class TestStoreEmbeddingMetadata:
    @pytest.mark.anyio
    async def test_creates_one_row_per_chunk(self):
        agent = _make_agent()
        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()

        results = _make_embedding_results(3)
        faiss_indices = [0, 1, 2]

        rows = await agent.store_embedding_metadata(results, faiss_indices, db)

        assert len(rows) == 3
        assert db.add.call_count == 3
        db.flush.assert_awaited_once()

    @pytest.mark.anyio
    async def test_row_fields_match_input(self):
        agent = _make_agent()
        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()

        report_id = str(uuid.uuid4())
        results = _make_embedding_results(2, report_id=report_id)
        faiss_indices = [10, 11]

        rows = await agent.store_embedding_metadata(results, faiss_indices, db)

        assert rows[0].chunk_index == 0
        assert rows[0].text_chunk == "chunk text 0"
        assert rows[0].faiss_index == 10
        assert str(rows[0].report_id) == report_id

        assert rows[1].chunk_index == 1
        assert rows[1].faiss_index == 11

    @pytest.mark.anyio
    async def test_empty_results_returns_empty_list(self):
        agent = _make_agent()
        db = AsyncMock()

        rows = await agent.store_embedding_metadata([], [], db)

        assert rows == []
        db.add.assert_not_called()

    @pytest.mark.anyio
    async def test_report_id_as_uuid_object_accepted(self):
        """report_id may arrive as a UUID object rather than a string."""
        agent = _make_agent()
        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()

        report_uuid = uuid.uuid4()
        results = _make_embedding_results(1, report_id=str(report_uuid))
        results[0]["report_id"] = report_uuid  # pass as UUID object

        rows = await agent.store_embedding_metadata(results, [0], db)

        assert rows[0].report_id == report_uuid

    @pytest.mark.anyio
    async def test_faiss_indices_stored_correctly(self):
        agent = _make_agent()
        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()

        results = _make_embedding_results(4)
        faiss_indices = [100, 101, 102, 103]

        rows = await agent.store_embedding_metadata(results, faiss_indices, db)

        for row, expected_idx in zip(rows, faiss_indices):
            assert row.faiss_index == expected_idx


# ---------------------------------------------------------------------------
# process_document embedding integration
# ---------------------------------------------------------------------------

class TestProcessDocumentEmbeddingIntegration:
    @pytest.mark.anyio
    async def test_embeddings_stored_when_text_extracted(self, tmp_path):
        """When text is extracted successfully, embeddings should be stored in DB."""
        agent = _make_agent()

        # Stub generate_embeddings to return 2 fake chunks
        report_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        fake_results = _make_embedding_results(2, report_id=report_id, user_id=user_id)
        agent.generate_embeddings = MagicMock(return_value=fake_results)
        agent.store_embedding_metadata = AsyncMock(return_value=[MagicMock(), MagicMock()])

        # Stub vector store
        mock_vs = MagicMock()
        mock_vs.add_embeddings = MagicMock(return_value=[0, 1])

        # Stub DB with a fake report
        from app.models.report import Report
        fake_report = Report(
            id=uuid.UUID(report_id),
            user_id=uuid.UUID(user_id),
            file_path="test.pdf",
            processing_status="processing",
        )
        db = AsyncMock()
        db.get = AsyncMock(return_value=fake_report)
        db.commit = AsyncMock()

        # Stub extraction
        agent._is_pdf = MagicMock(return_value=True)
        agent._is_image = MagicMock(return_value=False)
        agent.extract_text_from_pdf = MagicMock(
            return_value="Patient blood test results show normal values."
        )

        await agent.process_document(
            file_path="test.pdf",
            report_id=report_id,
            user_id=user_id,
            db=db,
            vector_store=mock_vs,
        )

        agent.generate_embeddings.assert_called_once()
        mock_vs.add_embeddings.assert_called_once_with(fake_results)
        agent.store_embedding_metadata.assert_awaited_once_with(fake_results, [0, 1], db)

    @pytest.mark.anyio
    async def test_embeddings_not_stored_on_extraction_failure(self):
        """If text extraction fails, embedding storage should not be attempted."""
        agent = _make_agent()
        agent.generate_embeddings = MagicMock()
        agent.store_embedding_metadata = AsyncMock()

        report_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())

        from app.models.report import Report
        fake_report = Report(
            id=uuid.UUID(report_id),
            user_id=uuid.UUID(user_id),
            file_path="bad.pdf",
            processing_status="processing",
        )
        db = AsyncMock()
        db.get = AsyncMock(return_value=fake_report)
        db.commit = AsyncMock()

        agent._is_pdf = MagicMock(return_value=True)
        agent._is_image = MagicMock(return_value=False)
        agent.extract_text_from_pdf = MagicMock(side_effect=RuntimeError("PDF parse error"))

        with pytest.raises(RuntimeError, match="PDF parse error"):
            await agent.process_document(
                file_path="bad.pdf",
                report_id=report_id,
                user_id=user_id,
                db=db,
            )

        agent.generate_embeddings.assert_not_called()
        agent.store_embedding_metadata.assert_not_called()

    @pytest.mark.anyio
    async def test_embedding_failure_does_not_fail_document_processing(self):
        """Embedding pipeline errors are non-fatal; text extraction result is still returned."""
        agent = _make_agent()
        agent.generate_embeddings = MagicMock(side_effect=RuntimeError("model error"))
        agent.store_embedding_metadata = AsyncMock()

        report_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())

        from app.models.report import Report
        fake_report = Report(
            id=uuid.UUID(report_id),
            user_id=uuid.UUID(user_id),
            file_path="test.pdf",
            processing_status="processing",
        )
        db = AsyncMock()
        db.get = AsyncMock(return_value=fake_report)
        db.commit = AsyncMock()

        agent._is_pdf = MagicMock(return_value=True)
        agent._is_image = MagicMock(return_value=False)
        extracted = "Some medical text here."
        agent.extract_text_from_pdf = MagicMock(return_value=extracted)

        result = await agent.process_document(
            file_path="test.pdf",
            report_id=report_id,
            user_id=user_id,
            db=db,
        )

        # Text extraction succeeded; embedding failure is logged but not raised
        assert result == extracted
        agent.store_embedding_metadata.assert_not_called()
