"""
Medical reports API endpoints
"""
import uuid
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.core.file_validation import validate_file_size, validate_file_type
from app.core.security import get_current_user, verify_resource_ownership, log_audit_event
from app.core.storage import S3StorageService, StorageUploadError, StorageURLError, get_storage_service
from app.models.report import Report
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/upload-report", status_code=status.HTTP_202_ACCEPTED)
async def upload_report(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Medical report file (PDF, JPG, PNG, DICOM)"),
    report_type: Optional[str] = Form(None, description="Optional report type label"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: S3StorageService = Depends(get_storage_service),
    request: Request = None,
):
    """
    Upload a medical report file.

    Accepts PDF, JPG, PNG, and DICOM formats up to MAX_FILE_SIZE_MB.
    Stores the file in S3 and creates a database record linked to the
    authenticated user. Returns 202 Accepted and triggers async processing.

    Requirement 4: Medical Report Upload
    """
    # --- Read file content first (needed for magic-byte validation) ---
    content_type = (file.content_type or "").lower()
    filename = file.filename or ""
    max_bytes = settings.get_max_file_size_bytes()
    file_content = await file.read()

    # --- File type validation: MIME type, extension, and magic bytes (AC 4.1, AC 4.6) ---
    file_validation = validate_file_type(
        file_content=file_content,
        filename=filename,
        content_type=content_type,
    )
    if not file_validation.valid:
        await log_audit_event(
            db,
            action="upload_report_rejected_format",
            user_id=current_user.id,
            resource_type="report",
            status="denied",
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=file_validation.error,
        )

    # --- Enforce size limit (AC 4.2, AC 4.7) ---
    size_validation = validate_file_size(file_content, max_bytes)
    if not size_validation.valid:
        await log_audit_event(
            db,
            action="upload_report_rejected_size",
            user_id=current_user.id,
            resource_type="report",
            status="denied",
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=size_validation.error,
        )

    # --- Upload to S3 (task 4.5 will harden the path strategy) ---
    try:
        s3_key = await storage.upload_file(
            file_content=file_content,
            filename=filename,
            user_id=str(current_user.id),
            content_type=content_type or "application/octet-stream",
        )
    except StorageUploadError as exc:
        logger.error("S3 upload failed for user=%s: %s", current_user.id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to store the uploaded file. Please try again.",
        ) from exc

    # --- Create database record ---
    report = Report(
        user_id=current_user.id,
        file_path=s3_key,
        report_type=report_type,
        processing_status="processing",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    # --- Audit log ---
    await log_audit_event(
        db,
        action="upload_report",
        user_id=current_user.id,
        resource_type="report",
        resource_id=report.id,
        status="success",
        request=request,
    )

    logger.info(
        "Report uploaded: report_id=%s user_id=%s s3_key=%s",
        report.id,
        current_user.id,
        s3_key,
    )

    # Trigger async document processing (Ingestion → Timeline) via Orchestrator
    from app.agents.orchestrator import Orchestrator
    from app.core.database import AsyncSessionLocal

    async def _process_document(report_id: str, user_id: str) -> None:
        try:
            orchestrator = Orchestrator()
            async with AsyncSessionLocal() as bg_db:
                await orchestrator.process_document(report_id, user_id, db=bg_db)
        except Exception as exc:
            logger.error("Background processing failed for report %s: %s", report_id, exc)

    background_tasks.add_task(_process_document, str(report.id), str(current_user.id))

    return {
        "report_id": str(report.id),
        "status": "processing",
        "message": "Report uploaded successfully",
    }


@router.get("/")
async def get_reports(
    limit: int = 20,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: S3StorageService = Depends(get_storage_service),
    request: Request = None,
):
    """Get user's medical reports - enforces user_id filtering (Requirement 17.1)"""
    # Always filter by the authenticated user's ID - prevents cross-patient access
    query = (
        select(Report)
        .where(Report.user_id == current_user.id)
        .order_by(Report.upload_date.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(query)
    reports = result.scalars().all()

    count_query = select(func.count()).select_from(Report).where(Report.user_id == current_user.id)
    count_result = await db.execute(count_query)
    total = count_result.scalar_one()

    await log_audit_event(
        db,
        action="list_reports",
        user_id=current_user.id,
        resource_type="report",
        status="success",
        request=request,
    )

    report_list = []
    for r in reports:
        file_url = None
        try:
            file_url = await storage.generate_signed_url(r.file_path)
        except StorageURLError:
            logger.warning("Failed to generate signed URL for report_id=%s", r.id)
        report_list.append({
            "report_id": str(r.id),
            "upload_date": r.upload_date.isoformat() if r.upload_date else None,
            "report_type": r.report_type,
            "summary": r.summary,
            "processing_status": r.processing_status,
            "file_url": file_url,
        })

    return {
        "reports": report_list,
        "total": total,
    }


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: S3StorageService = Depends(get_storage_service),
    request: Request = None,
):
    """Delete a report and its S3 file - verifies ownership first"""
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalar_one_or_none()

    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    if report.user_id != current_user.id:
        await log_audit_event(
            db, action="unauthorized_report_delete",
            user_id=current_user.id, resource_type="report",
            resource_id=report_id, status="denied", request=request,
        )
        verify_resource_ownership(report.user_id, current_user.id, "report")

    # Delete from S3 (best-effort — don't fail if S3 delete fails)
    try:
        await storage.delete_file(report.file_path)
    except Exception as exc:
        logger.warning("S3 delete failed for report %s: %s", report_id, exc)

    await db.delete(report)
    await db.commit()

    await log_audit_event(
        db, action="delete_report",
        user_id=current_user.id, resource_type="report",
        resource_id=report_id, status="success", request=request,
    )



async def get_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: S3StorageService = Depends(get_storage_service),
    request: Request = None,
):
    """Get a specific report - verifies ownership before returning (Requirement 17.2)"""
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalar_one_or_none()

    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    # Ownership check - deny access and log if report belongs to another user
    if report.user_id != current_user.id:
        await log_audit_event(
            db,
            action="unauthorized_report_access",
            user_id=current_user.id,
            resource_type="report",
            resource_id=report_id,
            status="denied",
            request=request,
        )
        verify_resource_ownership(report.user_id, current_user.id, "report")

    await log_audit_event(
        db,
        action="get_report",
        user_id=current_user.id,
        resource_type="report",
        resource_id=report_id,
        status="success",
        request=request,
    )

    # Generate signed URL for secure file access (Requirement 16.5, 16.6)
    file_url = None
    try:
        file_url = await storage.generate_signed_url(report.file_path)
    except StorageURLError:
        logger.warning("Failed to generate signed URL for report_id=%s", report_id)

    return {
        "report_id": str(report.id),
        "upload_date": report.upload_date.isoformat() if report.upload_date else None,
        "report_type": report.report_type,
        "summary": report.summary,
        "processing_status": report.processing_status,
        "extracted_text": report.extracted_text,
        "file_url": file_url,
    }
