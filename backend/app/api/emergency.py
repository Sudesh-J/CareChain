"""
Emergency QR code API endpoints
"""
import base64
import io
from datetime import datetime, timezone
from typing import List, Optional

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.core.security import generate_emergency_token, get_current_user, log_audit_event, validate_emergency_token
from app.models.audit_log import AuditLog
from app.models.emergency_profile import EmergencyProfile
from app.models.emergency_token import EmergencyToken
from app.models.user import User

router = APIRouter(prefix="/emergency", tags=["emergency"])


class EmergencyContactSchema(BaseModel):
    name: str
    phone: str
    relationship: str


class EmergencyProfileUpdate(BaseModel):
    blood_group: Optional[str] = None
    allergies: Optional[List[str]] = None
    current_medications: Optional[List[str]] = None
    emergency_contacts: Optional[List[EmergencyContactSchema]] = None


@router.get("/my-profile")
async def get_my_emergency_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the authenticated user's own emergency profile."""
    result = await db.execute(
        select(EmergencyProfile).where(EmergencyProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        return {
            "blood_group": None,
            "allergies": [],
            "current_medications": [],
            "emergency_contacts": [],
        }
    return {
        "blood_group": profile.blood_group,
        "allergies": profile.allergies or [],
        "current_medications": profile.current_medications or [],
        "emergency_contacts": profile.emergency_contacts or [],
    }


@router.put("/profile")
async def save_emergency_profile(
    data: EmergencyProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create or update the authenticated user's emergency profile."""
    result = await db.execute(
        select(EmergencyProfile).where(EmergencyProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()

    contacts_list = (
        [c.model_dump() for c in data.emergency_contacts]
        if data.emergency_contacts is not None
        else None
    )

    if profile is None:
        profile = EmergencyProfile(
            user_id=current_user.id,
            blood_group=data.blood_group,
            allergies=data.allergies,
            current_medications=data.current_medications,
            emergency_contacts=contacts_list,
        )
        db.add(profile)
    else:
        if data.blood_group is not None:
            profile.blood_group = data.blood_group
        if data.allergies is not None:
            profile.allergies = data.allergies
        if data.current_medications is not None:
            profile.current_medications = data.current_medications
        if contacts_list is not None:
            profile.emergency_contacts = contacts_list

    await db.commit()
    await db.refresh(profile)
    return {"message": "Emergency profile saved successfully"}


@router.post("/generate-qr")
async def generate_emergency_qr(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    """
    Generate emergency QR code - requires authentication (Requirement 13).

    Generates a unique encrypted access token (1-year expiry), stores it in the
    database, creates a QR code image encoding the access URL, and returns the
    QR code as a base64 data URI together with the token and expiration timestamp.
    """
    # 1. Generate encrypted token + expiry (Requirements 13.1, 13.6)
    encrypted_token, expires_at = generate_emergency_token(current_user.id)

    # 2. Persist token in emergency_tokens table
    # Strip timezone info — DB column is TIMESTAMP WITHOUT TIME ZONE
    expires_at_naive = expires_at.replace(tzinfo=None)
    token_record = EmergencyToken(
        user_id=current_user.id,
        encrypted_token=encrypted_token,
        expires_at=expires_at_naive,
    )
    db.add(token_record)
    await db.commit()
    await db.refresh(token_record)

    # 3. Build the URL that the QR code will encode (Requirement 13.2)
    base_url = str(request.base_url).rstrip("/") if request else "http://localhost:8000"
    qr_url = f"{base_url}/emergency/profile?token={encrypted_token}"

    # 4. Generate QR code image (Requirement 13.3)
    error_correction_map = {
        "L": qrcode.constants.ERROR_CORRECT_L,
        "M": qrcode.constants.ERROR_CORRECT_M,
        "Q": qrcode.constants.ERROR_CORRECT_Q,
        "H": qrcode.constants.ERROR_CORRECT_H,
    }
    error_correction = error_correction_map.get(
        settings.QR_CODE_ERROR_CORRECTION.upper(), qrcode.constants.ERROR_CORRECT_H
    )

    qr = qrcode.QRCode(
        version=None,
        error_correction=error_correction,
        box_size=10,
        border=4,
    )
    qr.add_data(qr_url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    qr_base64 = base64.b64encode(buffer.read()).decode("utf-8")
    qr_code_url = f"data:image/png;base64,{qr_base64}"

    # 5. Audit log
    await log_audit_event(
        db,
        action="generate_emergency_qr",
        user_id=current_user.id,
        resource_type="emergency_token",
        resource_id=token_record.id,
        status="success",
        request=request,
    )

    return {
        "qr_code_url": qr_code_url,
        "access_token": encrypted_token,
        "expires_at": expires_at.isoformat(),
    }


@router.get("/profile")
async def get_emergency_profile(
    token: str,
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    """
    Get emergency profile via encrypted token (no auth required - Requirement 14.3).

    Validates the token, fetches the emergency profile, logs the access event,
    and returns blood_group, allergies, current_medications, and emergency_contacts.
    Returns 401 for invalid or expired tokens (Requirement 14.5).
    Logs all access attempts with timestamp (Requirement 14.4).
    Does not expose full medical history (Requirement 14.6).
    """
    # 1. Cryptographically validate the token (checks signature + embedded expiry)
    try:
        user_id = validate_emergency_token(token)
    except HTTPException:
        # Log failed access attempt before re-raising
        await log_audit_event(
            db,
            action="emergency_profile_access",
            user_id=None,
            resource_type="emergency_profile",
            status="failure",
            request=request,
        )
        raise

    # 2. Verify the token exists in the DB and has not expired there either
    result = await db.execute(
        select(EmergencyToken).where(EmergencyToken.encrypted_token == token)
    )
    token_record = result.scalar_one_or_none()

    if token_record is None:
        await log_audit_event(
            db,
            action="emergency_profile_access",
            user_id=None,
            resource_type="emergency_profile",
            status="failure",
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired emergency access token",
        )

    # Check DB-level expiry (timezone-aware comparison)
    expires_at = token_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires_at:
        await log_audit_event(
            db,
            action="emergency_profile_access",
            user_id=user_id,
            resource_type="emergency_profile",
            status="failure",
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Emergency access token has expired",
        )

    # 3. Fetch the emergency profile for this user
    profile_result = await db.execute(
        select(EmergencyProfile).where(EmergencyProfile.user_id == user_id)
    )
    profile = profile_result.scalar_one_or_none()

    # 4. Log successful access with timestamp (Requirement 14.4)
    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=user_id,
        resource_type="emergency_profile",
        resource_id=profile.id if profile else None,
        status="success",
        request=request,
    )

    # 5. Return only the allowed fields — no full medical history (Requirement 14.6)
    if profile is None:
        return {
            "blood_group": None,
            "allergies": [],
            "current_medications": [],
            "emergency_contacts": [],
        }

    return {
        "blood_group": profile.blood_group,
        "allergies": profile.allergies or [],
        "current_medications": profile.current_medications or [],
        "emergency_contacts": profile.emergency_contacts or [],
    }


@router.get("/access-logs")
async def get_emergency_access_logs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = 20,
):
    """
    Return the most recent emergency profile access events for the authenticated user.

    Queries audit_logs for action='emergency_profile_access' entries belonging to
    the current user, ordered newest-first. Satisfies Requirement 14.4.
    """
    result = await db.execute(
        select(AuditLog)
        .where(
            AuditLog.user_id == current_user.id,
            AuditLog.action == "emergency_profile_access",
        )
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    logs = result.scalars().all()
    return [
        {
            "id": str(log.id),
            "timestamp": log.created_at.isoformat(),
            "status": log.status,
            "ip_address": log.ip_address,
            "user_agent": log.user_agent,
        }
        for log in logs
    ]
