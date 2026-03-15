#!/usr/bin/env python3
"""
Environment setup helper script
Generates secure SECRET_KEY and validates configuration
"""
import secrets
import os
from pathlib import Path

def generate_secret_key():
    """Generate a secure random secret key"""
    return secrets.token_hex(32)

def setup_env_file():
    """Create .env file from .env.example if it doesn't exist"""
    env_example = Path(".env.example")
    env_file = Path(".env")
    
    if env_file.exists():
        print("✓ .env file already exists")
        return
    
    if not env_example.exists():
        print("✗ .env.example not found")
        return
    
    # Read example file
    with open(env_example, 'r') as f:
        content = f.read()
    
    # Generate and replace SECRET_KEY
    secret_key = generate_secret_key()
    content = content.replace(
        'your-secret-key-change-in-production-use-openssl-rand-hex-32',
        secret_key
    )
    
    # Write to .env
    with open(env_file, 'w') as f:
        f.write(content)
    
    print("✓ Created .env file with generated SECRET_KEY")
    print(f"  SECRET_KEY: {secret_key[:16]}...")
    print("\n⚠ Remember to configure:")
    print("  - GEMINI_API_KEY")
    print("  - AWS_ACCESS_KEY_ID")
    print("  - AWS_SECRET_ACCESS_KEY")
    print("  - DATABASE_URL (if not using default)")

if __name__ == "__main__":
    print("AI Health Record System - Environment Setup\n")
    setup_env_file()
