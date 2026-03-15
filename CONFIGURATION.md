# Configuration Guide

## Quick Start

### Automated Setup (Recommended)

1. **Backend Setup**:
```bash
cd backend
cp .env.example .env
python setup_secrets.py
```

The setup script will:
- Generate a secure SECRET_KEY automatically
- Validate your configuration
- Provide guidance on remaining setup steps

2. **Frontend Setup**:
```bash
cd frontend
cp .env.example .env.local
```

### Manual Setup

#### Backend Configuration

1. Copy the example environment file:
```bash
cd backend
cp .env.example .env
```

2. Edit `.env` and configure the following required variables:

##### Critical Settings (Must Configure)

**SECRET_KEY** (Required for JWT authentication)
```bash
# Generate with OpenSSL:
openssl rand -hex 32

# Or use Python:
python -c "import secrets; print(secrets.token_hex(32))"
```

**GEMINI_API_KEY** (Required for AI features)
- Get your API key from: https://makersuite.google.com/app/apikey
- Add to .env: `GEMINI_API_KEY=your_actual_api_key_here`

**AWS Credentials** (Required for file storage)
- `AWS_ACCESS_KEY_ID`: Your AWS access key
- `AWS_SECRET_ACCESS_KEY`: Your AWS secret key
- `AWS_REGION`: AWS region (default: us-east-1)
- `S3_BUCKET_NAME`: Your S3 bucket name

**DATABASE_URL** (Required for data persistence)
```bash
# Local PostgreSQL (development):
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/health_records

# AWS RDS (production):
DATABASE_URL=postgresql://username:password@your-rds-endpoint:5432/health_records
```

##### Optional Settings
- `DEBUG`: Set to `True` for development (default: False)
- `ENVIRONMENT`: `development`, `staging`, or `production`
- `MAX_FILE_SIZE_MB`: Maximum upload size (default: 50)
- `LOG_LEVEL`: Logging verbosity (default: INFO)
- `CORS_ORIGINS`: Comma-separated allowed origins

#### Frontend Configuration

1. Copy the example environment file:
```bash
cd frontend
cp .env.example .env.local
```

2. Edit `.env.local`:

**NEXT_PUBLIC_API_URL** (Required)
- Development: `http://localhost:8000`
- Production: `https://your-api-domain.com`

**Optional Settings**
- `NEXT_PUBLIC_MAX_FILE_SIZE_MB`: Must match backend setting
- `NEXT_PUBLIC_DEBUG`: Enable debug mode in development

## Security Best Practices

### Secret Management

1. **Never commit `.env` files** - They are gitignored by default
2. **Rotate secrets regularly** - Especially in production environments
3. **Use strong SECRET_KEY** - Minimum 32 bytes of random data (64 hex characters)
4. **Restrict CORS origins** - Only allow trusted domains in production
5. **Enable rate limiting** - Prevent abuse and brute force attacks
6. **Use environment-specific secrets** - Different keys for dev/staging/production

### Production Security Checklist

- [ ] SECRET_KEY is randomly generated (not default value)
- [ ] DEBUG is set to False
- [ ] ENVIRONMENT is set to "production"
- [ ] DATABASE_URL points to production database (not localhost)
- [ ] AWS credentials are from IAM role with minimal permissions
- [ ] CORS_ORIGINS only includes production domains
- [ ] HTTPS is enforced for all endpoints
- [ ] Rate limiting is enabled
- [ ] Audit logs are enabled
- [ ] All API keys are stored in secure secret manager (AWS Secrets Manager, HashiCorp Vault)

### Secret Storage Options

**Development**: `.env` file (gitignored)

**Production Options**:
1. **AWS Secrets Manager** (Recommended for AWS deployments)
2. **HashiCorp Vault** (Enterprise secret management)
3. **Environment variables** (Set in container/server configuration)
4. **Docker secrets** (For Docker Swarm deployments)
5. **Kubernetes secrets** (For K8s deployments)

## Configuration Validation

### Automated Validation

The backend automatically validates configuration on startup and will:
- ✅ Warn about missing optional settings
- ❌ Fail in production if critical settings are missing or using defaults
- 📁 Create required directories (e.g., FAISS index path)
- 🔍 Check database connectivity
- 🔐 Validate SECRET_KEY strength

### Manual Validation

Run the setup script to validate your configuration:
```bash
cd backend
python setup_secrets.py
```

Expected output:
```
======================================================================
AI Health Record System - Secrets Management Setup
======================================================================

✅ .env file found

🔐 Generating secure SECRET_KEY...
✅ SECRET_KEY generated and saved to .env

🔍 Validating environment configuration...

✅ SECRET_KEY configured
⚠️  GEMINI_API_KEY not configured - AI features will not work
⚠️  AWS credentials not configured - file upload will not work

======================================================================
✅ Configuration validation passed!

📋 Next steps:
   1. Configure GEMINI_API_KEY in .env
   2. Configure AWS credentials in .env
   3. Update DATABASE_URL if not using local PostgreSQL
   4. Run: python -m pytest tests/ to verify setup
======================================================================
```

### Testing Configuration

Test that your configuration is working:

```bash
# Backend
cd backend
python -c "from app.config import settings; print('✅ Configuration loaded successfully')"

# Check specific settings
python -c "from app.config import settings; print(f'Environment: {settings.ENVIRONMENT}')"
python -c "from app.config import settings; print(f'Database: {settings.DATABASE_URL}')"
```

## Environment-Specific Configuration

### Development
```bash
# Backend .env
DEBUG=True
ENVIRONMENT=development
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/health_records
CORS_ORIGINS=http://localhost:3000,http://localhost:3001
LOG_LEVEL=DEBUG

# Frontend .env.local
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_DEBUG=true
```

### Staging
```bash
# Backend .env
DEBUG=False
ENVIRONMENT=staging
DATABASE_URL=postgresql://user:pass@staging-db.example.com:5432/health_records
CORS_ORIGINS=https://staging.example.com
LOG_LEVEL=INFO
ENABLE_AUDIT_LOGS=True

# Frontend .env.local
NEXT_PUBLIC_API_URL=https://api-staging.example.com
NEXT_PUBLIC_DEBUG=false
```

### Production
```bash
# Backend .env (or use AWS Secrets Manager)
DEBUG=False
ENVIRONMENT=production
DATABASE_URL=postgresql://user:pass@prod-rds.amazonaws.com:5432/health_records
CORS_ORIGINS=https://app.example.com
LOG_LEVEL=WARNING
ENABLE_AUDIT_LOGS=True
ENABLE_PERFORMANCE_METRICS=True
RATE_LIMIT_ENABLED=True

# Frontend .env.local
NEXT_PUBLIC_API_URL=https://api.example.com
NEXT_PUBLIC_DEBUG=false
```

## Troubleshooting

### Common Issues

**Issue**: `SECRET_KEY must be changed in production environment`
- **Solution**: Run `python setup_secrets.py` or manually generate a key with `openssl rand -hex 32`

**Issue**: `GEMINI_API_KEY not configured - AI features will not work`
- **Solution**: Get API key from https://makersuite.google.com/app/apikey and add to .env

**Issue**: `AWS credentials not configured - file upload will not work`
- **Solution**: Add AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY to .env

**Issue**: `Database connection failed`
- **Solution**: Verify DATABASE_URL is correct and PostgreSQL is running
- Check: `psql $DATABASE_URL -c "SELECT 1"`

**Issue**: `CORS error in frontend`
- **Solution**: Add frontend URL to CORS_ORIGINS in backend .env
- Example: `CORS_ORIGINS=http://localhost:3000,https://app.example.com`

**Issue**: `Module 'pydantic_settings' not found`
- **Solution**: Install dependencies: `pip install -r requirements.txt`

### Verification Commands

```bash
# Check if .env files exist
ls -la backend/.env frontend/.env.local

# Validate backend configuration
cd backend
python -c "from app.config import settings, validate_configuration; validate_configuration(); print('✅ Valid')"

# Test database connection
python -c "from app.core.database import engine; engine.connect(); print('✅ Database connected')"

# Check environment variables are loaded
python -c "from app.config import settings; print(f'App: {settings.APP_NAME}'); print(f'Env: {settings.ENVIRONMENT}')"
```

## Additional Resources

- [Pydantic Settings Documentation](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
- [FastAPI Configuration](https://fastapi.tiangolo.com/advanced/settings/)
- [Next.js Environment Variables](https://nextjs.org/docs/basic-features/environment-variables)
- [AWS Secrets Manager](https://aws.amazon.com/secrets-manager/)
- [12-Factor App Config](https://12factor.net/config)
