"""
Security utilities for authentication and authorization
"""
import base64
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional
import uuid
import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.core.database import get_db

logger = logging.getLogger(__name__)


def hash_password(password: str) -> str:
    """Hash password using bcrypt before storage (Requirement 1.3)"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password using bcrypt constant-time comparison to prevent timing attacks (Requirement 2.6)"""
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


# Alias for backward compatibility with existing auth endpoint
get_password_hash = hash_password

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT access token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


# Bearer token extractor
_bearer_scheme = HTTPBearer(auto_error=False)

_credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    """
    FastAPI dependency that verifies the JWT Bearer token and returns the current User.

    Raises HTTP 401 for missing, malformed, expired, or invalid tokens.
    Usage: current_user: User = Depends(get_current_user)
    """
    from app.models.user import User  # local import to avoid circular dependency

    if credentials is None:
        raise _credentials_exception

    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id_str: Optional[str] = payload.get("sub")
        if user_id_str is None:
            raise _credentials_exception
    except JWTError:
        raise _credentials_exception

    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError:
        raise _credentials_exception

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise _credentials_exception

    return user


def require_roles(allowed_roles: List[str]) -> Callable:
    """
    FastAPI dependency factory that enforces role-based access control.

    Returns a dependency that verifies the current user's role is in `allowed_roles`.
    Raises HTTP 403 Forbidden if the user's role is not permitted.

    Usage:
        @router.get("/admin-only", dependencies=[Depends(require_roles(["Doctor"]))])
        async def admin_route(): ...

        # Or inject the user object:
        @router.get("/doctor-route")
        async def doctor_route(user = Depends(require_roles(["Doctor"]))):
            return {"user_id": user.id}

    Validates: Requirements 3.5 (Property 9)
    """
    async def _rbac_dependency(
        current_user=Depends(get_current_user),
    ):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource",
            )
        return current_user

    return _rbac_dependency


def verify_resource_ownership(
    resource_user_id: uuid.UUID,
    current_user_id: uuid.UUID,
    resource_type: str = "resource",
) -> None:
    """
    Verify that the current user owns the requested resource.

    Raises HTTP 403 if the resource belongs to a different user.
    This enforces Requirement 17.2 (cross-patient data access prevention).

    Usage:
        verify_resource_ownership(report.user_id, current_user.id, "report")
    """
    if resource_user_id != current_user_id:
        logger.warning(
            "Unauthorized access attempt: user %s tried to access %s owned by %s",
            current_user_id,
            resource_type,
            resource_user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource",
        )


async def log_audit_event(
    db: AsyncSession,
    action: str,
    user_id: Optional[uuid.UUID] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[uuid.UUID] = None,
    status: str = "success",
    request: Optional[Request] = None,
) -> None:
    """
    Write an audit log entry for data access attempts.

    Satisfies Requirements 17.5 (audit all data access) and 17.6 (log unauthorized attempts).
    """
    from app.models.audit_log import AuditLog  # local import to avoid circular dependency

    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    if request is not None:
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")

    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        user_agent=user_agent,
        status=status,
    )
    db.add(entry)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        logger.error("Failed to write audit log for action=%s user_id=%s", action, user_id)


# ---------------------------------------------------------------------------
# Emergency token encryption (Requirement 13 & 14)
# ---------------------------------------------------------------------------

def _get_fernet() -> Fernet:
    """
    Return a Fernet instance for emergency token encryption.

    Uses EMERGENCY_ENCRYPTION_KEY from settings when set; otherwise derives a
    32-byte key from SECRET_KEY via SHA-256 so the system works out-of-the-box
    without extra configuration.
    """
    key = settings.EMERGENCY_ENCRYPTION_KEY.strip()
    if key:
        return Fernet(key.encode())
    # Derive a valid 32-byte Fernet key from SECRET_KEY
    raw = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    fernet_key = base64.urlsafe_b64encode(raw)
    return Fernet(fernet_key)


def generate_emergency_token(user_id: uuid.UUID) -> tuple[str, datetime]:
    """
    Generate a unique encrypted emergency access token for *user_id*.

    The token payload encodes the user_id and expiration timestamp so that
    validation requires no database round-trip.

    Returns:
        (encrypted_token, expires_at) where *encrypted_token* is a URL-safe
        string and *expires_at* is a timezone-aware UTC datetime 1 year from now.

    Validates: Requirements 13.1, 13.6
    """
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.EMERGENCY_TOKEN_EXPIRY_DAYS)
    payload = {
        "user_id": str(user_id),
        "exp": expires_at.isoformat(),
        # Include a random nonce so two tokens for the same user are unique
        "nonce": str(uuid.uuid4()),
    }
    plaintext = json.dumps(payload).encode()
    encrypted = _get_fernet().encrypt(plaintext)
    # Return as a plain string (Fernet output is already URL-safe base64)
    return encrypted.decode(), expires_at


def validate_emergency_token(encrypted_token: str) -> uuid.UUID:
    """
    Validate an emergency access token and return the associated user_id.

    Decrypts the token, checks the embedded expiration timestamp, and returns
    the user_id encoded in the payload.

    Raises:
        HTTPException 401 – if the token is invalid, tampered with, or expired.

    Validates: Requirements 14.1, 14.5
    """
    try:
        plaintext = _get_fernet().decrypt(encrypted_token.encode())
        payload = json.loads(plaintext)
    except (InvalidToken, Exception):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or malformed emergency access token",
        )

    # Check expiration
    try:
        expires_at = datetime.fromisoformat(payload["exp"])
        # Make timezone-aware if naive
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid emergency access token",
        )

    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Emergency access token has expired",
        )

    try:
        return uuid.UUID(payload["user_id"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid emergency access token",
        )
