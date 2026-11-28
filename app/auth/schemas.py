from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.users.models import UserRole


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class CurrentUserResponse(BaseModel):
    id: UUID
    role: UserRole


@dataclass(frozen=True)
class LoginAccount:
    id: UUID
    password_hash: str
    is_active: bool


@dataclass(frozen=True)
class DecodedAccessToken:
    id: UUID


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    role: UserRole
