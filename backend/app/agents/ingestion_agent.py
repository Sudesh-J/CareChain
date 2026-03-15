"""
Ingestion Agent - Handles document upload, text extraction, and embedding generation
"""
import logging
import re
import unicodedata
from pathlib import Path
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Supported image formats for OCR
SUPPORTED_IMAGE_FORMATS = {".jpg", ".jpeg", ".png"}

# Attempt to import OCR dependencies
try:
    import pytesseract
    from PIL import Image
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False
    logger.warning(
        "pytesseract or Pillow not installed. Image OCR will be unavailable. "
        "Install with: pip install pytesseract Pillow"
    )

# Attempt to import PDF dependencies
try:
    import pdfplumber
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    logger.warning(
        "pdfplumber not installed. PDF extraction will be unavailable. "
        "Install with: pip install pdfplumber"
    )

# Attempt to import sentence-transformers
try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    logger.warning(
        "sentence-transformers not installed. Embedding generation will be unavailable. "
        "Install with: pip install sentence-transformers"
    )

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


def _configure_tesseract(tesseract_cmd: str = "") -> None:
    """
    Configure pytesseract with the path to the Tesseract executable.

    Args:
        tesseract_cmd: Path to tesseract binary. If empty, uses system default.
    """
    if not OCR_AVAILABLE:
        return
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd


def clean_text(text: str) -> str:
    """
    Clean and normalize raw extracted text.

    - Returns empty string for None or empty input
    - Strips leading/trailing whitespace
    - Collapses multiple consecutive spaces/tabs into a single space
    - Collapses 3+ consecutive newlines into 2 newlines
    - Removes null bytes and non-printable control characters (except newlines and tabs)
    - Applies Unicode NFC normalization
    """
    if not text:
        return ""

    # Unicode NFC normalization
    text = unicodedata.normalize("NFC", text)

    # Remove null bytes and non-printable control characters (keep \n and \t)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Collapse multiple spaces/tabs into a single space
    text = re.sub(r"[ \t]+", " ", text)

    # Collapse 3+ consecutive newlines into 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def normalize_medical_text(text: str) -> str:
    """
    Clean and normalize text extracted from medical documents.

    Calls clean_text and additionally:
    - Strips page header/footer patterns (e.g. "Page 1 of 5", "- 3 -")
    - Removes separator lines made of 3+ dashes or underscores
    """
    text = clean_text(text)
    if not text:
        return ""

    lines = text.splitlines()
    cleaned_lines = []
    for line in lines:
        stripped = line.strip()
        # Remove page number patterns: "Page N of M", "- N -"
        if re.fullmatch(r"[Pp]age\s+\d+\s+of\s+\d+", stripped):
            continue
        if re.fullmatch(r"-\s*\d+\s*-", stripped):
            continue
        # Remove separator lines: 3+ dashes or underscores (optionally with spaces)
        if re.fullmatch(r"[-_\s]{3,}", stripped) and re.search(r"[-_]{3,}", stripped):
            cleaned_lines.append("")
            continue
        cleaned_lines.append(line)

    result = "\n".join(cleaned_lines)
    # Re-collapse any new excessive newlines introduced by removals
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def extract_text_from_image(
    image_path: str,
    language: str = "eng",
    tesseract_cmd: str = "",
) -> str:
    """
    Extract text from an image file using Tesseract OCR.

    Supports JPG and PNG formats. Configured for medical document OCR with
    page segmentation mode 3 (fully automatic page segmentation).

    Args:
        image_path: Path to the image file (JPG or PNG).
        language: Tesseract language code (default: "eng").
        tesseract_cmd: Optional path to tesseract binary.

    Returns:
        Extracted and normalized text string (may be empty if no text detected).

    Raises:
        RuntimeError: If Tesseract is not installed on the system.
        ValueError: If the file format is not supported.
        FileNotFoundError: If the image file does not exist.
    """
    path = Path(image_path)

    if not path.exists():
        raise FileNotFoundError(f"Image file not found: {image_path}")

    if path.suffix.lower() not in SUPPORTED_IMAGE_FORMATS:
        raise ValueError(
            f"Unsupported image format '{path.suffix}'. "
            f"Supported formats: {', '.join(SUPPORTED_IMAGE_FORMATS)}"
        )

    if not OCR_AVAILABLE:
        raise RuntimeError(
            "Tesseract OCR is not available. "
            "Install pytesseract and Pillow with: pip install pytesseract Pillow\n"
            "Also ensure Tesseract is installed on your system: "
            "https://github.com/tesseract-ocr/tesseract"
        )

    _configure_tesseract(tesseract_cmd)

    try:
        image = Image.open(image_path)
        # PSM 3: Fully automatic page segmentation — suitable for medical documents
        custom_config = f"--oem 3 --psm 3 -l {language}"
        text = pytesseract.image_to_string(image, config=custom_config)
        return normalize_medical_text(text)
    except pytesseract.TesseractNotFoundError:
        raise RuntimeError(
            "Tesseract executable not found. "
            "Please install Tesseract on your system: "
            "https://github.com/tesseract-ocr/tesseract\n"
            "On Ubuntu/Debian: sudo apt-get install tesseract-ocr\n"
            "On macOS: brew install tesseract\n"
            "On Windows: download installer from https://github.com/UB-Mannheim/tesseract/wiki"
        )


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extract text from a PDF file using pdfplumber.

    Iterates over all pages, extracts text, and joins with newlines.
    Cleans and normalizes the result via normalize_medical_text.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        Extracted and normalized text string (may be empty for image-only PDFs).

    Raises:
        RuntimeError: If pdfplumber is not installed.
        FileNotFoundError: If the PDF file does not exist.
        ValueError: If the file is not a PDF.
    """
    path = Path(pdf_path)

    if not path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    if path.suffix.lower() != ".pdf":
        raise ValueError(
            f"Expected a PDF file, got '{path.suffix}'. "
            "Use extract_text_from_image for image files."
        )

    if not PDF_AVAILABLE:
        raise RuntimeError(
            "pdfplumber is not available. "
            "Install with: pip install pdfplumber"
        )

    try:
        pages_text = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    pages_text.append(text)
        raw = "\n".join(pages_text)
        return normalize_medical_text(raw)
    except Exception as exc:
        logger.error("PDF extraction failed for %s: %s", pdf_path, exc)
        raise


def chunk_text(
    text: str,
    chunk_size: int = 300,
    overlap: int = 50,
    min_chunk_size: int = 200,
) -> list[str]:
    """
    Split text into overlapping chunks based on word count (whitespace tokenization).

    Uses word-based tokenization as an approximation for sentence-transformer
    word-piece tokens. Targets chunk_size words per chunk with overlap words
    of overlap between consecutive chunks.

    Args:
        text: Input text to chunk.
        chunk_size: Target number of words per chunk (default 300, within 200-500 range).
        overlap: Number of words to overlap between consecutive chunks (default 50).
        min_chunk_size: Minimum words required to emit a chunk (default 200).

    Returns:
        List of text chunk strings. Returns empty list for empty/None input.
        Returns a single chunk if text is shorter than min_chunk_size words.
    """
    if not text or not text.strip():
        return []

    words = text.split()

    if not words:
        return []

    # Text shorter than minimum chunk size — return as single chunk
    if len(words) <= min_chunk_size:
        return [" ".join(words)]

    chunks = []
    start = 0
    step = chunk_size - overlap

    while start < len(words):
        end = start + chunk_size
        chunk_words = words[start:end]
        chunks.append(" ".join(chunk_words))
        if end >= len(words):
            break
        start += step

    return chunks


class IngestionAgent:
    """
    Processes uploaded medical documents:
    - Detects file type (PDF, image, DICOM)
    - Extracts text using appropriate tool
    - Generates embeddings
    - Stores in vector database
    """

    def __init__(self, tesseract_cmd: str = "", ocr_language: str = "eng"):
        """
        Initialize ingestion agent with required services.

        Args:
            tesseract_cmd: Optional path to Tesseract binary.
            ocr_language: Language for OCR (default: "eng").
        """
        from app.config import settings as _settings
        self.ocr_language = ocr_language or _settings.OCR_LANGUAGE
        self.tesseract_cmd = tesseract_cmd or _settings.TESSERACT_CMD
        _configure_tesseract(self.tesseract_cmd)

        if OCR_AVAILABLE:
            logger.info("IngestionAgent initialized with Tesseract OCR support.")
        else:
            logger.warning(
                "IngestionAgent initialized WITHOUT Tesseract OCR support. "
                "Image extraction will fail until pytesseract and Pillow are installed."
            )

        self.embedding_model = None
        if SENTENCE_TRANSFORMERS_AVAILABLE:
            try:
                self.embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
                logger.info(
                    "Sentence Transformer model '%s' loaded successfully (dim=384).",
                    EMBEDDING_MODEL_NAME,
                )
            except Exception as exc:
                logger.warning(
                    "Failed to load Sentence Transformer model '%s': %s. "
                    "Embedding generation will be unavailable.",
                    EMBEDDING_MODEL_NAME,
                    exc,
                )
        else:
            logger.warning(
                "Sentence Transformer model not loaded. "
                "Install sentence-transformers with: pip install sentence-transformers"
            )

    def _is_image(self, file_path: str) -> bool:
        """Return True if the file is a supported image format."""
        return Path(file_path).suffix.lower() in SUPPORTED_IMAGE_FORMATS

    def _is_pdf(self, file_path: str) -> bool:
        """Return True if the file is a PDF."""
        return Path(file_path).suffix.lower() == ".pdf"

    def clean_text(self, text: str) -> str:
        """Delegate to module-level clean_text."""
        return clean_text(text)

    def normalize_medical_text(self, text: str) -> str:
        """Delegate to module-level normalize_medical_text."""
        return normalize_medical_text(text)

    def chunk_text(
        self,
        text: str,
        chunk_size: int = 300,
        overlap: int = 50,
        min_chunk_size: int = 200,
    ) -> list[str]:
        """Delegate to module-level chunk_text."""
        return chunk_text(text, chunk_size=chunk_size, overlap=overlap, min_chunk_size=min_chunk_size)

    def extract_text_from_image(self, image_path: str) -> str:
        """
        Extract text from an image using the agent's configured OCR settings.

        Args:
            image_path: Path to the image file.

        Returns:
            Extracted and normalized text string.
        """
        return extract_text_from_image(
            image_path,
            language=self.ocr_language,
            tesseract_cmd=self.tesseract_cmd,
        )

    def extract_text_from_pdf(self, pdf_path: str) -> str:
        """
        Extract text from a PDF using pdfplumber.

        Args:
            pdf_path: Path to the PDF file.

        Returns:
            Extracted and normalized text string.
        """
        return extract_text_from_pdf(pdf_path)

    def get_embedding_model(self) -> Optional["SentenceTransformer"]:
        """
        Return the loaded Sentence Transformer model, or None if unavailable.

        Returns:
            SentenceTransformer instance, or None if the library is not installed
            or the model failed to load.
        """
        return self.embedding_model

    def generate_embeddings(
        self,
        text: str,
        report_id: str,
        user_id: str,
        chunk_size: int = 300,
        overlap: int = 50,
    ) -> list[dict]:
        """
        Split text into chunks and generate embeddings for each chunk.

        Chunks the input text using word-based tokenization (200-500 tokens,
        50-token overlap), then encodes each chunk with the Sentence Transformer
        model (all-MiniLM-L6-v2, dim=384).

        Args:
            text: Extracted text to embed.
            report_id: UUID string of the source report (stored in metadata).
            user_id: UUID string of the owning user (stored in metadata).
            chunk_size: Target words per chunk (default 300, within 200-500 range).
            overlap: Words of overlap between consecutive chunks (default 50).

        Returns:
            List of dicts, one per chunk, with keys:
                - "chunk_index": int — position in the original document
                - "text_chunk": str — the raw chunk text
                - "report_id": str — source report UUID
                - "user_id": str — owning user UUID
                - "embedding": np.ndarray shape (384,) — the embedding vector
            Returns an empty list if text is empty or the model is unavailable.

        Raises:
            RuntimeError: If sentence-transformers is not installed.
        """
        if not text or not text.strip():
            return []

        if self.embedding_model is None:
            raise RuntimeError(
                "Sentence Transformer model is not available. "
                "Install sentence-transformers with: pip install sentence-transformers"
            )

        chunks = self.chunk_text(text, chunk_size=chunk_size, overlap=overlap)
        if not chunks:
            return []

        try:
            import numpy as np
            embeddings = self.embedding_model.encode(chunks, convert_to_numpy=True)
        except Exception as exc:
            logger.error("Embedding generation failed for report %s: %s", report_id, exc)
            raise

        results = []
        for idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            results.append({
                "chunk_index": idx,
                "text_chunk": chunk,
                "report_id": str(report_id),
                "user_id": str(user_id),
                "embedding": embedding,
            })

        logger.info(
            "Generated %d embeddings for report %s (dim=%d)",
            len(results),
            report_id,
            embeddings.shape[1] if len(results) > 0 else 0,
        )
        return results

    async def store_embedding_metadata(
        self,
        embedding_results: list[dict],
        faiss_indices: list[int],
        db: "AsyncSession",
    ) -> list:
        """
        Persist embedding metadata to the PostgreSQL embeddings table.

        Args:
            embedding_results: Output of generate_embeddings() — list of dicts with
                keys: chunk_index, text_chunk, report_id, user_id, embedding.
            faiss_indices: FAISS index integers returned by FAISSVectorStore.add_embeddings(),
                parallel to embedding_results.
            db: Async SQLAlchemy session.

        Returns:
            List of persisted Embedding ORM instances.
        """
        import uuid as _uuid
        from app.models.embedding import Embedding

        if not embedding_results:
            return []

        records = []
        for result, faiss_idx in zip(embedding_results, faiss_indices):
            report_uuid = (
                result["report_id"]
                if isinstance(result["report_id"], _uuid.UUID)
                else _uuid.UUID(str(result["report_id"]))
            )
            record = Embedding(
                report_id=report_uuid,
                text_chunk=result["text_chunk"],
                chunk_index=result["chunk_index"],
                faiss_index=faiss_idx,
            )
            db.add(record)
            records.append(record)

        await db.flush()
        logger.info(
            "Stored %d embedding metadata rows for report %s",
            len(records),
            embedding_results[0]["report_id"] if embedding_results else "unknown",
        )
        return records

    async def _download_from_s3(self, s3_key: str) -> str:
        """
        Download a file from S3 to a local temp file and return the local path.
        The caller is responsible for deleting the temp file after use.
        """
        import tempfile
        import asyncio as _asyncio
        import boto3
        from app.config import settings as _settings

        suffix = Path(s3_key).suffix or ".tmp"
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp.close()

        def _download():
            client = boto3.client(
                "s3",
                aws_access_key_id=_settings.AWS_ACCESS_KEY_ID or None,
                aws_secret_access_key=_settings.AWS_SECRET_ACCESS_KEY or None,
                region_name=_settings.AWS_REGION,
            )
            client.download_file(_settings.S3_BUCKET_NAME, s3_key, tmp.name)

        loop = _asyncio.get_event_loop()
        await loop.run_in_executor(None, _download)
        logger.info("Downloaded S3 key %s to %s", s3_key, tmp.name)
        return tmp.name

    async def process_document(
        self,
        file_path: str,
        report_id: str,
        user_id: str,
        db: Optional["AsyncSession"] = None,
        vector_store=None,
    ) -> Optional[str]:
        """
        Process uploaded document through extraction and embedding pipeline.

        Downloads the file from S3, extracts text, generates embeddings, stores
        them in the FAISS vector store, and persists metadata to PostgreSQL.
        On extraction error, sets status to 'failed'.

        Args:
            file_path: S3 key of uploaded file.
            report_id: UUID of report record.
            user_id: UUID of user who uploaded the file.
            db: Optional async SQLAlchemy session for persisting results.
            vector_store: Optional FAISSVectorStore instance.

        Returns:
            Extracted text, or None if extraction is not yet implemented for this type.
        """
        import uuid as _uuid
        import os as _os

        logger.info(
            "Processing document report_id=%s user_id=%s file_path=%s",
            report_id, user_id, file_path,
        )

        extracted_text: Optional[str] = None
        extraction_error: Optional[Exception] = None
        local_path: Optional[str] = None

        try:
            # Download from S3 to a temp file first
            local_path = await self._download_from_s3(file_path)

            if self._is_image(file_path):
                logger.info("Routing to Tesseract OCR for image: %s", file_path)
                extracted_text = self.extract_text_from_image(local_path)
            elif self._is_pdf(file_path):
                logger.info("Routing to pdfplumber for PDF: %s", file_path)
                extracted_text = self.extract_text_from_pdf(local_path)
            else:
                logger.info("File type not yet handled: %s", file_path)
        except Exception as exc:
            logger.error("Text extraction failed for report %s: %s", report_id, exc)
            extraction_error = exc
        finally:
            # Always clean up the temp file
            if local_path:
                try:
                    _os.unlink(local_path)
                except Exception:
                    pass

        if db is not None:
            try:
                from app.models.report import Report as _Report

                report_uuid = _uuid.UUID(str(report_id)) if not isinstance(report_id, _uuid.UUID) else report_id
                report = await db.get(_Report, report_uuid)

                if report is not None:
                    if extraction_error is None:
                        report.extracted_text = extracted_text
                        report.processing_status = "completed"
                        logger.info(
                            "Stored extracted text for report %s, status=completed", report_id
                        )

                        # Generate embeddings and store metadata when text was extracted
                        if extracted_text and self.embedding_model is not None:
                            try:
                                embedding_results = self.generate_embeddings(
                                    extracted_text, report_id=report_id, user_id=user_id
                                )
                                if embedding_results:
                                    if vector_store is None:
                                        from app.core.vector_store import get_vector_store
                                        vector_store = get_vector_store()
                                    faiss_indices = vector_store.add_embeddings(embedding_results)
                                    await self.store_embedding_metadata(
                                        embedding_results, faiss_indices, db
                                    )
                            except Exception as emb_exc:
                                logger.error(
                                    "Embedding pipeline failed for report %s: %s",
                                    report_id,
                                    emb_exc,
                                )
                                # Non-fatal: text extraction succeeded; log and continue
                    else:
                        report.processing_status = "failed"
                        logger.warning(
                            "Set processing_status=failed for report %s", report_id
                        )
                    await db.commit()
                else:
                    logger.warning("Report %s not found in database; skipping persistence.", report_id)
            except Exception as db_exc:
                logger.error(
                    "Database persistence failed for report %s: %s", report_id, db_exc
                )
                await db.rollback()
                raise

        if extraction_error is not None:
            raise extraction_error

        return extracted_text
