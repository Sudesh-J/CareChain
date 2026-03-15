"""
Configuration management using Pydantic Settings
Loads and validates environment variables with type checking and defaults
"""
from typing import List
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator
import os

class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Application Configuration
    APP_NAME: str = Field(
        default="AI Health Record Management System",
        description="Application name"
    )
    DEBUG: bool = Field(default=False, description="Debug mode")
    ENVIRONMENT: str = Field(default="development", description="Environment (development/staging/production)")
    API_HOST: str = Field(default="0.0.0.0", description="API host")
    API_PORT: int = Field(default=8000, description="API port")
    
    # Database Configuration
    DATABASE_URL: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/health_records",
        description="PostgreSQL connection string"
    )
    DB_POOL_SIZE: int = Field(default=10, description="Database connection pool size")
    DB_MAX_OVERFLOW: int = Field(default=20, description="Max overflow connections")
    DB_POOL_TIMEOUT: int = Field(default=30, description="Pool timeout in seconds")
    DB_POOL_RECYCLE: int = Field(default=1800, description="Recycle connections after N seconds")
    DB_ECHO: bool = Field(default=False, description="Echo SQL queries")
    
    # JWT Authentication & Security
    SECRET_KEY: str = Field(
        default="your-secret-key-change-in-production",
        description="Secret key for JWT token generation (use openssl rand -hex 32)"
    )
    ALGORITHM: str = Field(default="HS256", description="JWT algorithm")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=1440, description="Access token expiry (24 hours)")
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, description="Refresh token expiry in days")
    BCRYPT_ROUNDS: int = Field(default=12, description="Bcrypt hashing rounds")
    
    # AWS S3 Configuration
    AWS_ACCESS_KEY_ID: str = Field(default="", description="AWS access key")
    AWS_SECRET_ACCESS_KEY: str = Field(default="", description="AWS secret key")
    AWS_REGION: str = Field(default="us-east-1", description="AWS region")
    S3_BUCKET_NAME: str = Field(default="health-records-bucket", description="S3 bucket for file storage")
    S3_SIGNED_URL_EXPIRY_SECONDS: int = Field(default=3600, description="S3 signed URL expiry")
    
    # File Upload Configuration
    MAX_FILE_SIZE_MB: int = Field(default=50, description="Maximum file size in MB")
    ALLOWED_FILE_TYPES: str = Field(
        default="application/pdf,image/jpeg,image/png,application/dicom",
        description="Comma-separated allowed MIME types"
    )
    
    @field_validator("ALLOWED_FILE_TYPES")
    @classmethod
    def parse_allowed_file_types(cls, v):
        """Convert comma-separated string to list"""
        if isinstance(v, str):
            return [t.strip() for t in v.split(",")]
        return v
    
    # AI Models Configuration
    GEMINI_API_KEY: str = Field(default="", description="Google Gemini API key")
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash", description="Gemini model name")
    LLM_TEMPERATURE: float = Field(default=0.3, description="LLM temperature for generation")
    LLM_MAX_TOKENS: int = Field(default=500, description="Max tokens in LLM response")
    LLM_TIMEOUT_SECONDS: int = Field(default=30, description="LLM API timeout")
    RAG_RESPONSE_TIMEOUT_SECONDS: int = Field(default=5, description="Max seconds for RAG response generation")
    
    # Embedding Model Configuration
    EMBEDDING_MODEL: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="Sentence transformer model for embeddings"
    )
    EMBEDDING_DIMENSION: int = Field(default=384, description="Embedding vector dimension")
    
    # Vector Database (FAISS) Configuration
    FAISS_INDEX_PATH: str = Field(default="./data/faiss_index", description="Path to FAISS index storage")
    FAISS_INDEX_TYPE: str = Field(default="IndexFlatL2", description="FAISS index type")
    CHUNK_SIZE: int = Field(default=400, description="Text chunk size in tokens")
    CHUNK_OVERLAP: int = Field(default=50, description="Chunk overlap in tokens")
    SIMILARITY_THRESHOLD: float = Field(default=0.7, description="Minimum similarity score for retrieval")
    TOP_K_RETRIEVAL: int = Field(default=5, description="Number of top chunks to retrieve")
    
    # OCR Configuration
    TESSERACT_CMD: str = Field(default="", description="Path to Tesseract executable (empty for system default)")
    OCR_LANGUAGE: str = Field(default="eng", description="OCR language")
    OCR_MIN_CONFIDENCE: int = Field(default=60, description="Minimum OCR confidence score")
    
    # Timeline Agent Configuration
    TIMELINE_DATE_FORMATS: str = Field(
        default="ISO8601,US,European",
        description="Supported date formats for timeline extraction"
    )
    TIMELINE_EXTRACTION_ACCURACY_THRESHOLD: float = Field(
        default=0.9,
        description="Minimum accuracy threshold for timeline extraction"
    )
    
    # Critic Agent Configuration
    GROUNDING_SCORE_THRESHOLD: float = Field(
        default=0.8,
        description="Minimum grounding score for AI responses"
    )
    SAFETY_CHECK_ENABLED: bool = Field(default=True, description="Enable AI safety validation")
    
    # Emergency QR Configuration
    EMERGENCY_TOKEN_EXPIRY_DAYS: int = Field(default=365, description="Emergency token expiry in days")
    QR_CODE_SIZE: int = Field(default=300, description="QR code image size in pixels")
    QR_CODE_ERROR_CORRECTION: str = Field(default="H", description="QR code error correction level")
    # Fernet key for emergency token encryption (base64url-encoded 32-byte key).
    # Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Falls back to deriving a key from SECRET_KEY when not set.
    EMERGENCY_ENCRYPTION_KEY: str = Field(default="", description="Fernet key for emergency token encryption")
    
    # Orchestrator Configuration
    MAX_RETRIES: int = Field(default=3, description="Maximum retry attempts for agent operations")
    RETRY_DELAY_SECONDS: int = Field(default=1, description="Initial retry delay in seconds")
    EXPONENTIAL_BACKOFF: bool = Field(default=True, description="Use exponential backoff for retries")
    
    # Monitoring & Logging
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")
    LOG_FORMAT: str = Field(default="json", description="Log format (json/text)")
    ENABLE_AUDIT_LOGS: bool = Field(default=True, description="Enable audit logging")
    ENABLE_PERFORMANCE_METRICS: bool = Field(default=True, description="Enable performance metrics")
    
    # CORS Configuration
    CORS_ORIGINS: str = Field(
        default="http://localhost:3000,http://localhost:3001",
        description="Comma-separated allowed CORS origins"
    )
    CORS_ALLOW_CREDENTIALS: bool = Field(default=True, description="Allow credentials in CORS")
    
    @field_validator("CORS_ORIGINS")
    @classmethod
    def parse_cors_origins(cls, v):
        """Convert comma-separated string to list"""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v
    
    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = Field(default=True, description="Enable rate limiting")
    RATE_LIMIT_PER_MINUTE: int = Field(default=60, description="Max requests per minute per user")
    
    # Health Check
    HEALTH_CHECK_ENABLED: bool = Field(default=True, description="Enable health check endpoint")
    
    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v, info):
        """Warn if using default secret key in production"""
        environment = info.data.get("ENVIRONMENT", "development")
        if environment == "production" and v == "your-secret-key-change-in-production":
            raise ValueError("SECRET_KEY must be changed in production environment")
        return v
    
    @field_validator("GEMINI_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
    @classmethod
    def validate_required_secrets(cls, v, info):
        """Validate that required secrets are set in production"""
        if not v or v.startswith("your-"):
            import warnings
            field_name = info.field_name
            warnings.warn(f"{field_name} is not configured. Some features may not work.")
        return v
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        
    def get_max_file_size_bytes(self) -> int:
        """Convert MAX_FILE_SIZE_MB to bytes"""
        return self.MAX_FILE_SIZE_MB * 1024 * 1024
    
    def is_production(self) -> bool:
        """Check if running in production environment"""
        return self.ENVIRONMENT.lower() == "production"
    
    def is_development(self) -> bool:
        """Check if running in development environment"""
        return self.ENVIRONMENT.lower() == "development"

# Global settings instance
settings = Settings()

# Validate critical configuration on startup
def validate_configuration():
    """Validate critical configuration settings"""
    errors = []
    
    # Check database URL
    if not settings.DATABASE_URL or "localhost" in settings.DATABASE_URL:
        if settings.is_production():
            errors.append("DATABASE_URL must be configured for production")
    
    # Check AWS credentials
    if not settings.AWS_ACCESS_KEY_ID or not settings.AWS_SECRET_ACCESS_KEY:
        errors.append("AWS credentials not configured - file upload will not work")
    
    # Check Gemini API key
    if not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY.startswith("your-"):
        errors.append("GEMINI_API_KEY not configured - AI features will not work")
    
    # Check FAISS index path exists
    if not os.path.exists(os.path.dirname(settings.FAISS_INDEX_PATH) or "."):
        os.makedirs(os.path.dirname(settings.FAISS_INDEX_PATH), exist_ok=True)
    
    if errors and settings.is_production():
        raise ValueError(f"Configuration errors: {'; '.join(errors)}")
    elif errors:
        import warnings
        for error in errors:
            warnings.warn(error)

# Run validation on import
validate_configuration()
