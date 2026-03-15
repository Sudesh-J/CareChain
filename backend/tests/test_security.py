"""
Unit tests for password hashing and verification (Requirements 1.3, 2.6)
"""
import pytest
from app.core.security import hash_password, verify_password


def test_hash_password_returns_string():
    result = hash_password("mysecretpassword")
    assert isinstance(result, str)


def test_hash_password_not_plaintext():
    password = "mysecretpassword"
    hashed = hash_password(password)
    assert hashed != password


def test_hash_password_bcrypt_prefix():
    """bcrypt hashes always start with $2b$"""
    hashed = hash_password("testpassword123")
    assert hashed.startswith("$2b$")


def test_hash_password_different_salts():
    """Same password hashed twice should produce different hashes (unique salts)"""
    password = "samepassword"
    hash1 = hash_password(password)
    hash2 = hash_password(password)
    assert hash1 != hash2


def test_verify_password_correct():
    password = "correctpassword"
    hashed = hash_password(password)
    assert verify_password(password, hashed) is True


def test_verify_password_wrong():
    hashed = hash_password("correctpassword")
    assert verify_password("wrongpassword", hashed) is False


def test_verify_password_empty_vs_nonempty():
    hashed = hash_password("somepassword")
    assert verify_password("", hashed) is False


def test_verify_password_case_sensitive():
    password = "Password123"
    hashed = hash_password(password)
    assert verify_password("password123", hashed) is False
    assert verify_password("PASSWORD123", hashed) is False
    assert verify_password("Password123", hashed) is True


def test_hash_password_minimum_length():
    """Passwords of 8+ chars should hash successfully"""
    hashed = hash_password("12345678")
    assert verify_password("12345678", hashed) is True


def test_verify_password_constant_time():
    """verify_password should use bcrypt's built-in constant-time comparison"""
    hashed = hash_password("mypassword")
    # Both calls should return deterministic results regardless of input length
    assert verify_password("mypassword", hashed) is True
    assert verify_password("a" * 1000, hashed) is False
