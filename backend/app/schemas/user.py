"""Pydantic request/response schemas for authentication and users."""

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        value = value.strip()
        if not USERNAME_PATTERN.match(value):
            raise ValueError("Username may only contain letters, numbers and underscores.")
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not any(char.isalpha() for char in value):
            raise ValueError("Password must contain at least one letter.")
        if not any(char.isdigit() for char in value):
            raise ValueError("Password must contain at least one number.")
        return value


class UserLogin(BaseModel):
    """`identifier` accepts either a username or an email address."""

    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False


class UserRead(BaseModel):
    # `populate_by_name` lets the schema be built either from a User row
    # (via `display_username`) or from a plain dict keyed by `username`.
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    username: str = Field(validation_alias="display_username")
    email: EmailStr
    is_active: bool
    is_staff: bool = False
    created_at: datetime
    last_login_at: datetime | None


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: UserRead


class AvailabilityResponse(BaseModel):
    field: str
    value: str
    available: bool
