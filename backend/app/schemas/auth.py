"""
Pydantic schemas for authentication endpoints
"""
import uuid
from typing import Literal
from pydantic import BaseModel, EmailStr, field_validator


class UserRegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: Literal["Patient", "Doctor"]

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class UserRegisterResponse(BaseModel):
    message: str
    user_id: uuid.UUID


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    role: Literal["Patient", "Doctor"]
