"""
AI question answering API endpoints
"""
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, verify_resource_ownership, log_audit_event
from app.models.report import Report
from app.models.user import User

router = APIRouter(prefix="/ai", tags=["ai"])


class AskQuestionRequest(BaseModel):
    question: str
    report_ids: Optional[List[uuid.UUID]] = None


class SourceCitation(BaseModel):
    report_id: str
    report_date: Optional[str] = None
    relevance_score: float


class AskQuestionResponse(BaseModel):
    answer: str
    sources: List[SourceCitation]
    grounding_score: float


@router.post("/ask", response_model=AskQuestionResponse)
async def ask_question(
    body: AskQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    """Ask AI a question about medical records - enforces user_id filtering (Requirement 17.1, 17.2)"""
    if not body.question or not body.question.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question must not be empty",
        )

    # If specific report_ids are provided, verify each belongs to the current user
    if body.report_ids:
        for report_id in body.report_ids:
            result = await db.execute(select(Report).where(Report.id == report_id))
            report = result.scalar_one_or_none()

            if report is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Report {report_id} not found",
                )

            # Ownership check - deny and log unauthorized access attempts
            if report.user_id != current_user.id:
                await log_audit_event(
                    db,
                    action="unauthorized_report_access_via_ai",
                    user_id=current_user.id,
                    resource_type="report",
                    resource_id=report_id,
                    status="denied",
                    request=request,
                )
                verify_resource_ownership(report.user_id, current_user.id, "report")

    await log_audit_event(
        db,
        action="ask_ai_question",
        user_id=current_user.id,
        resource_type="ai_query",
        status="success",
        request=request,
    )

    try:
        from app.agents.rag_agent import RAGAgent
        agent = RAGAgent()
        result = await agent.answer_question(body.question, str(current_user.id))
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI model unavailable: {exc}",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred while processing your question: {exc}",
        )

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No relevant documents found for your question",
        )

    sources = [
        SourceCitation(
            report_id=s["report_id"],
            report_date=None,
            relevance_score=s["relevance_score"],
        )
        for s in result["sources"]
    ]

    return AskQuestionResponse(
        answer=result["answer"],
        sources=sources,
        grounding_score=result["grounding_score"],
    )
