# Secrets Management Setup Guide

## Quick Setup

### Option 1: Automated Setup (Recommended)

```bash
# 1. Copy environment template
cp .env.example .env

# 2. Run setup script (generates SECRET_KEY and validates config)
python setup_secrets.py
```

### Option 2: Manual Setup

```bash
# 1. Copy environment template
cp .env.example .env

# 2. Generate SECRET_KEY
openssl rand -hex 32

# 3. Edit .env and add your secrets
nano .env  # or use your preferred editor
```

## Required Secrets

### 1. SECRET_KEY (Critical)

Used for JWT token signing and encryption.

**Generate**:
```bash
# Using OpenSSL
openssl rand -hex 32

# Using Python
python -c "import secrets; print(secrets.token_hex(32))"
```

**Add to .env**:
```bash
SECRET_KEY=your_generated_64_character_hex_string
```

### 2. GEMINI_API_KEY (Required for AI features)

Google Gemini API key for AI-powered explanations.

**Get API Key**:
1. Visit: https://makersuite.google.com/app/apikey
2. Sign in with Google account
3. Create new API key
4. Copy the key

**Add to .env**:
```bash
GEMINI_API_KEY=AIzaSy...your_actual_key
```

### 3. AWS Credentials (Required for file storage)

AWS credentials for S3 file storage.

**Get Credentials**:
1. Log in to AWS Console
2. Go to IAM → Users → Your User → Security Credentials
3. Create Access Key
4. Download credentials

**Add to .env**:
```bash
AWS_ACCESS_KEY_ID=AKIA...your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_access_key
AWS_REGION=us-east-1
S3_BUCKET_NAME=your-bucket-name
```

**S3 Bucket Setup**:
```bash
# Create bucket
aws s3 mb s3://your-bucket-name --region us-east-1

# Enable encryption
aws s3api put-bucket-encryption \
  --bucket your-bucket-name \
  --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

# Block public access
aws s3api put-public-access-block \
  --bucket your-bucket-name \
  --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
```

### 4. DATABASE_URL (Required for data persistence)

PostgreSQL connection string.

**Local Development**:
```bash
# Install PostgreSQL
# Windows: Download from https://www.postgresql.org/download/windows/
# Mac: brew install postgresql
# Linux: sudo apt-get install postgresql

# Create database
createdb health_records

# Add to .env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/health_records
```

**Production (AWS RDS)**:
```bash
DATABASE_URL=postgresql://username:password@your-rds-endpoint.amazonaws.com:5432/health_records
```

## Validation

### Run Setup Script

```bash
python setup_secrets.py
```

**Expected Output**:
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
======================================================================
```

### Manual Validation

```bash
# Test configuration loading
python -c "from app.config import settings; print('✅ Config loaded')"

# Check specific values (without exposing secrets)
python -c "from app.config import settings; print(f'Environment: {settings.ENVIRONMENT}')"
python -c "from app.config import settings; print(f'Secret key length: {len(settings.SECRET_KEY)}')"
```

## Security Best Practices

### ✅ DO

- ✅ Use `setup_secrets.py` to generate strong random keys
- ✅ Keep `.env` file in `.gitignore` (already configured)
- ✅ Use different secrets for dev/staging/production
- ✅ Rotate secrets regularly (every 90 days recommended)
- ✅ Use AWS Secrets Manager or HashiCorp Vault in production
- ✅ Set minimum SECRET_KEY length to 32 bytes (64 hex chars)
- ✅ Enable audit logging in production
- ✅ Use IAM roles instead of access keys when possible

### ❌ DON'T

- ❌ Never commit `.env` file to git
- ❌ Never share secrets in chat/email/Slack
- ❌ Never use default/example secrets in production
- ❌ Never hardcode secrets in source code
- ❌ Never log secrets (even in debug mode)
- ❌ Never use the same SECRET_KEY across environments
- ❌ Never store secrets in frontend code

## Production Deployment

### AWS Secrets Manager (Recommended)

```bash
# Store secrets in AWS Secrets Manager
aws secretsmanager create-secret \
  --name health-records/prod/secret-key \
  --secret-string "your_generated_secret_key"

aws secretsmanager create-secret \
  --name health-records/prod/gemini-api-key \
  --secret-string "your_gemini_api_key"

aws secretsmanager create-secret \
  --name health-records/prod/database-url \
  --secret-string "postgresql://user:pass@rds-endpoint:5432/db"
```

**Load in application**:
```python
import boto3
import json

def get_secret(secret_name):
    client = boto3.client('secretsmanager', region_name='us-east-1')
    response = client.get_secret_value(SecretId=secret_name)
    return response['SecretString']

# In config.py
if settings.ENVIRONMENT == 'production':
    settings.SECRET_KEY = get_secret('health-records/prod/secret-key')
```

### Environment Variables (Alternative)

Set environment variables in your deployment platform:

**Docker**:
```bash
docker run -e SECRET_KEY="..." -e GEMINI_API_KEY="..." app
```

**Docker Compose**:
```yaml
services:
  backend:
    environment:
      - SECRET_KEY=${SECRET_KEY}
      - GEMINI_API_KEY=${GEMINI_API_KEY}
```

**Kubernetes**:
```yaml
apiVersion: v1
kind: Secret
metadata:
  name: health-records-secrets
type: Opaque
data:
  secret-key: <base64-encoded-value>
  gemini-api-key: <base64-encoded-value>
```

## Troubleshooting

### Issue: "SECRET_KEY must be changed in production"

**Cause**: Using default SECRET_KEY in production environment

**Solution**:
```bash
python setup_secrets.py
# Or manually generate: openssl rand -hex 32
```

### Issue: "GEMINI_API_KEY not configured"

**Cause**: Missing or invalid Gemini API key

**Solution**:
1. Get key from https://makersuite.google.com/app/apikey
2. Add to .env: `GEMINI_API_KEY=your_key`
3. Restart application

### Issue: "AWS credentials not configured"

**Cause**: Missing AWS credentials

**Solution**:
1. Get credentials from AWS IAM
2. Add to .env:
   ```
   AWS_ACCESS_KEY_ID=your_key
   AWS_SECRET_ACCESS_KEY=your_secret
   ```
3. Verify: `aws s3 ls` (should list buckets)

### Issue: "Database connection failed"

**Cause**: Invalid DATABASE_URL or PostgreSQL not running

**Solution**:
```bash
# Check PostgreSQL is running
pg_isready

# Test connection
psql $DATABASE_URL -c "SELECT 1"

# Verify .env has correct DATABASE_URL
cat .env | grep DATABASE_URL
```

## Additional Resources

- [OWASP Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
- [AWS Secrets Manager Best Practices](https://docs.aws.amazon.com/secretsmanager/latest/userguide/best-practices.html)
- [12-Factor App: Config](https://12factor.net/config)
