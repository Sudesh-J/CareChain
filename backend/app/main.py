"""
AI-Powered Universal Health Record Management System - Backend
FastAPI application entry point
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings, validate_configuration
from app.core.database import check_database_connection, get_pool_status
from app.api.ai import router as ai_router
from app.api.auth import router as auth_router
from app.api.emergency import router as emergency_router
from app.api.reports import router as reports_router
from app.api.timeline import router as timeline_router

logger = logging.getLogger(__name__)

# Validate configuration on startup
validate_configuration()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan events."""
    db_reachable = await check_database_connection()
    if db_reachable:
        logger.info("Database connection established successfully")
    else:
        logger.warning("Database is not reachable at startup - continuing without DB")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="Production-grade AI healthcare platform for medical record management",
    version="1.0.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# CORS configuration loaded from environment variables
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth_router)
app.include_router(emergency_router)
app.include_router(reports_router)
app.include_router(timeline_router)
app.include_router(ai_router)

# Frontend-compatible route aliases
# Frontend calls POST /upload-report (backend is at /reports/upload-report)
# Frontend calls POST /ask-ai (backend is at /ai/ask)
from app.api.reports import upload_report
from app.api.ai import ask_question, AskQuestionResponse

app.add_api_route("/upload-report", upload_report, methods=["POST"], status_code=202, tags=["reports"])
app.add_api_route("/ask-ai", ask_question, methods=["POST"], response_model=AskQuestionResponse, tags=["ai"])


@app.get("/")
async def root():
    """Root endpoint"""
    return {"status": "healthy", "service": settings.APP_NAME}


@app.get("/health")
async def health_check():
    """Detailed health check for monitoring"""
    db_connected = await check_database_connection()
    pool = get_pool_status()
    return {
        "status": "healthy" if db_connected else "degraded",
        "environment": settings.ENVIRONMENT,
        "database": {"connected": db_connected, "pool": pool},
        "vector_db": "not_initialized",
        "storage": "not_initialized",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.API_HOST, port=settings.API_PORT)
