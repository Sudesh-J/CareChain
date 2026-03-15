#!/usr/bin/env python3
"""
Secrets Management Setup Script
Generates secure random secrets and validates environment configuration
"""
import secrets
import os
import sys
from pathlib import Path


def generate_secret_key(length: int = 32) -> str:
    """Generate a secure random secret key"""
    return secrets.token_hex(length)


def check_env_file_exists() -> bool:
    """Check if .env file exists"""
    env_path = Path(__file__).parent / ".env"
    return env_path.exists()


def update_env_file(key: str, value: str):
    """Update or add a key-value pair in .env file"""
    env_path = Path(__file__).parent / ".env"
    
    if not env_path.exists():
        print(f"❌ .env file not found. Please copy .env.example to .env first.")
        sys.exit(1)
    
    # Read existing content
    with open(env_path, 'r') as f:
        lines = f.readlines()
    
    # Update or add the key
    key_found = False
    updated_lines = []
    
    for line in lines:
        if line.strip().startswith(f"{key}="):
            updated_lines.append(f"{key}={value}\n")
            key_found = True
        else:
            updated_lines.append(line)
    
    if not key_found:
        updated_lines.append(f"\n{key}={value}\n")
    
    # Write back
    with open(env_path, 'w') as f:
        f.writelines(updated_lines)


def validate_secrets():
    """Validate that critical secrets are configured"""
    env_path = Path(__file__).parent / ".env"
    
    if not env_path.exists():
        return False, ["❌ .env file not found"]
    
    # Load .env file
    env_vars = {}
    with open(env_path, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                env_vars[key] = value
    
    issues = []
    warnings = []
    
    # Check SECRET_KEY
    secret_key = env_vars.get('SECRET_KEY', '')
    if not secret_key or 'your-secret-key' in secret_key:
        issues.append("❌ SECRET_KEY not configured or using default value")
    
    # Check GEMINI_API_KEY
    gemini_key = env_vars.get('GEMINI_API_KEY', '')
    if not gemini_key or 'your-gemini-api-key' in gemini_key:
        warnings.append("⚠️  GEMINI_API_KEY not configured - AI features will not work")
    
    # Check AWS credentials
    aws_key = env_vars.get('AWS_ACCESS_KEY_ID', '')
    aws_secret = env_vars.get('AWS_SECRET_ACCESS_KEY', '')
    if not aws_key or 'your-aws' in aws_key:
        warnings.append("⚠️  AWS_ACCESS_KEY_ID not configured - file upload will not work")
    if not aws_secret or 'your-aws' in aws_secret:
        warnings.append("⚠️  AWS_SECRET_ACCESS_KEY not configured - file upload will not work")
    
    # Check DATABASE_URL
    db_url = env_vars.get('DATABASE_URL', '')
    if 'localhost' in db_url and env_vars.get('ENVIRONMENT') == 'production':
        warnings.append("⚠️  DATABASE_URL points to localhost in production environment")
    
    return len(issues) == 0, issues + warnings


def main():
    """Main setup function"""
    print("=" * 70)
    print("AI Health Record System - Secrets Management Setup")
    print("=" * 70)
    print()
    
    # Check if .env exists
    if not check_env_file_exists():
        print("❌ .env file not found!")
        print("📝 Please run: cp .env.example .env")
        sys.exit(1)
    
    print("✅ .env file found")
    print()
    
    # Generate SECRET_KEY
    print("🔐 Generating secure SECRET_KEY...")
    secret_key = generate_secret_key(32)
    update_env_file('SECRET_KEY', secret_key)
    print(f"✅ SECRET_KEY generated and saved to .env")
    print()
    
    # Validate configuration
    print("🔍 Validating environment configuration...")
    print()
    
    is_valid, messages = validate_secrets()
    
    for msg in messages:
        print(msg)
    
    print()
    print("=" * 70)
    
    if is_valid:
        print("✅ Configuration validation passed!")
        print()
        print("📋 Next steps:")
        print("   1. Configure GEMINI_API_KEY in .env (get from https://makersuite.google.com/app/apikey)")
        print("   2. Configure AWS credentials in .env")
        print("   3. Update DATABASE_URL if not using local PostgreSQL")
        print("   4. Run: python -m pytest tests/ to verify setup")
    else:
        print("❌ Configuration validation failed!")
        print("   Please fix the issues above before running the application.")
        sys.exit(1)
    
    print("=" * 70)


if __name__ == "__main__":
    main()
