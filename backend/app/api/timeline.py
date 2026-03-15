"""
Timeline API endpoints
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, log_audit_event
from app.models.timeline_event import TimelineEvent
from app.models.user import User

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("/")
async def get_timeline(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    event_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    """Get user's health timeline - enforces user_id filtering (Requirement 17.1)"""
    # Always filter by the authenticated user's ID
    query = (
        select(TimelineEvent)
        .where(TimelineEvent.user_id == current_user.id)
        .order_by(TimelineEvent.event_date.asc())
    )

    if start_date is not None:
        query = query.where(TimelineEvent.event_date >= start_date)
    if end_date is not None:
        query = query.where(TimelineEvent.event_date <= end_date)
    if event_type is not None:
        query = query.where(TimelineEvent.event_type == event_type)

    result = await db.execute(query)
    events = result.scalars().all()

    await log_audit_event(
        db,
        action="list_timeline_events",
        user_id=current_user.id,
        resource_type="timeline_event",
        status="success",
        request=request,
    )

    return {
        "user_id": str(current_user.id),
        "events": [
            {
                "event_id": str(e.id),
                "event_date": e.event_date.isoformat(),
                "event_type": e.event_type,
                "description": e.description,
                "report_id": str(e.report_id) if e.report_id else None,
            }
            for e in events
        ],
    }
