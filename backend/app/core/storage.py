"""
AWS S3 storage service module.
Provides a singleton boto3 client and an async-compatible S3StorageService
for file upload, signed URL generation, and deletion.

Security:
- Files stored with AES-256 (SSE-S3) encryption at rest (Requirement 16.2)
- Unique, non-enumerable S3 keys using UUID prefix (Requirement 16.3)
- Access only via presigned URLs — direct S3 URLs never exposed (Requirement 16.6)
"""

import uuid
import logging
import asyncio
import time
from functools import lru_cache
from typing import Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class StorageError(Exception):
    """Base exception for S3 storage operations."""


class StorageConnectionError(StorageError):
    """Raised when the S3 client cannot reach the bucket."""


class StorageUploadError(StorageError):
    """Raised when a file upload fails."""


class StorageNotFoundError(StorageError):
    """Raised when a requested S3 object does not exist."""


class StorageURLError(StorageError):
    """Raised when presigned URL generation fails."""


# ---------------------------------------------------------------------------
# Singleton S3 client
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_s3_client():
    """
    Return a cached boto3 S3 client configured from application settings.
    The client is created once and reused across requests.
    """
    try:
        client = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID or None,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY or None,
            region_name=settings.AWS_REGION,
        )
        return client
    except (BotoCoreError, Exception) as exc:
        raise StorageConnectionError(
            f"Failed to initialise S3 client: {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# S3 Storage Service
# ---------------------------------------------------------------------------

class S3StorageService:
    """
    Async-compatible wrapper around the synchronous boto3 S3 client.
    Blocking calls are offloaded to a thread pool via asyncio so they do
    not block the FastAPI event loop.
    """

    def __init__(self) -> None:
        self._bucket = settings.S3_BUCKET_NAME
        self._default_expiry = settings.S3_SIGNED_URL_EXPIRY_SECONDS

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _client(self):
        return get_s3_client()

    async def _run_sync(self, func, *args, **kwargs):
        """Run a synchronous callable in the default thread-pool executor."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: func(*args, **kwargs))

    @staticmethod
    def _build_s3_key(user_id: str, filename: str) -> str:
        """
        Build a unique, non-enumerable S3 key.
        Format: users/{user_id}/{uuid}/{timestamp}_{filename}
        The UUID + timestamp prefix prevents path enumeration (Requirement 16.3).
        """
        safe_filename = filename.replace(" ", "_")
        timestamp = int(time.time())
        return f"users/{user_id}/{uuid.uuid4()}/{timestamp}_{safe_filename}"

    # ------------------------------------------------------------------
    # Public async API
    # ------------------------------------------------------------------

    async def upload_file(
        self,
        file_content: bytes,
        filename: str,
        user_id: str,
        content_type: str,
    ) -> str:
        """
        Upload *file_content* to S3 and return the S3 key.

        - Enforces AES-256 server-side encryption (SSE-S3).
        - Uses a UUID-prefixed key to prevent enumeration.
        """
        s3_key = self._build_s3_key(user_id, filename)

        def _upload():
            self._client().put_object(
                Bucket=self._bucket,
                Key=s3_key,
                Body=file_content,
                ContentType=content_type,
                ServerSideEncryption="AES256",  # Requirement 16.2
                Metadata={"user_id": user_id},
            )

        try:
            await self._run_sync(_upload)
            logger.info("Uploaded file to S3: key=%s user=%s", s3_key, user_id)
            return s3_key
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "Unknown")
            raise StorageUploadError(
                f"S3 upload failed (code={error_code}): {exc}"
            ) from exc
        except (BotoCoreError, Exception) as exc:
            raise StorageUploadError(f"S3 upload failed: {exc}") from exc

    async def generate_signed_url(
        self,
        s3_key: str,
        expiry_seconds: Optional[int] = None,
    ) -> str:
        """
        Generate a presigned GET URL for *s3_key*.
        Direct S3 URLs are never returned (Requirement 16.6).
        """
        expiry = expiry_seconds if expiry_seconds is not None else self._default_expiry

        def _presign():
            return self._client().generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": s3_key},
                ExpiresIn=expiry,
            )

        try:
            url = await self._run_sync(_presign)
            logger.debug("Generated presigned URL for key=%s expiry=%ds", s3_key, expiry)
            return url
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "Unknown")
            raise StorageURLError(
                f"Failed to generate presigned URL (code={error_code}): {exc}"
            ) from exc
        except (BotoCoreError, Exception) as exc:
            raise StorageURLError(f"Failed to generate presigned URL: {exc}") from exc

    async def delete_file(self, s3_key: str) -> bool:
        """
        Delete the object at *s3_key* from S3.
        Returns True on success, raises StorageError on failure.
        """
        def _delete():
            self._client().delete_object(Bucket=self._bucket, Key=s3_key)

        try:
            await self._run_sync(_delete)
            logger.info("Deleted S3 object: key=%s", s3_key)
            return True
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "Unknown")
            raise StorageError(
                f"S3 delete failed (code={error_code}): {exc}"
            ) from exc
        except (BotoCoreError, Exception) as exc:
            raise StorageError(f"S3 delete failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

async def check_s3_connection() -> bool:
    """
    Verify that the configured S3 bucket is accessible.
    Returns True if the bucket can be reached, raises StorageConnectionError otherwise.
    """
    def _head_bucket():
        get_s3_client().head_bucket(Bucket=settings.S3_BUCKET_NAME)

    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _head_bucket)
        logger.info("S3 health check passed: bucket=%s", settings.S3_BUCKET_NAME)
        return True
    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code", "Unknown")
        raise StorageConnectionError(
            f"S3 bucket '{settings.S3_BUCKET_NAME}' not accessible (code={error_code}): {exc}"
        ) from exc
    except (BotoCoreError, Exception) as exc:
        raise StorageConnectionError(
            f"S3 connection check failed: {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

def get_storage_service() -> S3StorageService:
    """
    FastAPI dependency that returns an S3StorageService instance.

    Usage::

        @router.post("/upload")
        async def upload(storage: S3StorageService = Depends(get_storage_service)):
            ...
    """
    return S3StorageService()
