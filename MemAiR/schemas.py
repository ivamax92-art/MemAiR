"""Pydantic-схемы входных и выходных данных (по документу проектирования)."""
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from models import LAYER_TYPES

PASSWORD_MIN = 6
PASSWORD_MAX = 64


def _strip(v):
    return v.strip() if isinstance(v, str) else v


class _In(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------------------------------- users


class RegisterIn(_In):
    email: EmailStr = Field(max_length=64)
    display_name: str = Field(min_length=1, max_length=20)
    password1: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)
    password2: str

    @field_validator("email")
    @classmethod
    def _lower(cls, v):
        return v.lower()

    @model_validator(mode="after")
    def validate_passwords(self):
        if self.password1 != self.password2:
            raise ValueError("Пароли не совпадают")
        return self


class LoginIn(_In):
    email: EmailStr
    password: str = Field(max_length=PASSWORD_MAX)

    @field_validator("email")
    @classmethod
    def _lower(cls, v):
        return v.lower()


class ChangePasswordIn(_In):
    old_password: str
    new_password1: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)
    new_password2: str

    @model_validator(mode="after")
    def validate_passwords(self):
        if self.new_password1 != self.new_password2:
            raise ValueError("Пароли не совпадают")
        return self


class UserUpdateIn(_In):
    display_name: str | None = Field(default=None, min_length=1, max_length=20)
    avatar_path: str | None = Field(default=None, max_length=255)


class PasswordResetRequestIn(_In):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _lower(cls, v):
        return v.lower()


class PasswordResetConfirmIn(_In):
    token: str
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)


class UserOut(_Out):
    id: uuid.UUID
    email: str
    display_name: str
    avatar_path: str | None
    role: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ----------------------------------------------------------------------------- content


class TemplateTextAreaIn(_In):
    x: float = 0
    y: float = 0
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    font: str | None = Field(default=None, max_length=64)
    font_size: int | None = Field(default=None, gt=0)
    color: str | None = Field(default=None, max_length=16)
    z_index: int = 0


class TemplateTextAreaOut(_Out):
    id: uuid.UUID
    x: float
    y: float
    width: float
    height: float
    font: str | None
    font_size: int | None
    color: str | None
    z_index: int


class TemplateIn(_In):
    name: str = Field(min_length=1, max_length=50)
    image_path: str = Field(min_length=1, max_length=255)
    text_areas: list[TemplateTextAreaIn] = []


class TemplateOut(_Out):
    id: uuid.UUID
    owner_id: uuid.UUID | None
    name: str
    image_path: str
    popularity: int
    text_areas: list[TemplateTextAreaOut]


class MemeIn(_In):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    template_id: uuid.UUID | None = None
    prompt: str | None = None
    canvas_width: int | None = Field(default=None, gt=0)
    canvas_height: int | None = Field(default=None, gt=0)
    image_path: str | None = Field(default=None, max_length=255)


class MemeUpdateIn(_In):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    image_path: str | None = Field(default=None, max_length=255)
    user_satisfaction: int | None = Field(default=None, ge=0, le=100)
    canvas_width: int | None = Field(default=None, gt=0)
    canvas_height: int | None = Field(default=None, gt=0)
    # Автор сам переключает только черновик <-> сохранён; публикация/модерация — другие модули
    status: Literal["draft", "saved"] | None = None


class MemeOut(_Out):
    id: uuid.UUID
    author_id: uuid.UUID
    template_id: uuid.UUID | None
    title: str | None
    description: str | None
    prompt: str | None
    status: str
    image_path: str | None
    canvas_width: int | None
    canvas_height: int | None
    ai_score: int | None
    user_satisfaction: int | None
    regen_count: int
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None


class LayerIn(_In):
    name: str | None = Field(default=None, max_length=64)
    layer_type: Literal[LAYER_TYPES]  # type: ignore[valid-type]
    z_index: int
    content: dict[str, Any]
    opacity: float = Field(default=1.0, ge=0, le=1)
    visible: bool = True


class LayerOut(_Out):
    id: uuid.UUID
    meme_id: uuid.UUID
    name: str | None
    layer_type: str
    z_index: int
    content: dict[str, Any]
    opacity: float
    visible: bool


class VoteIn(_In):
    value: Literal[-1, 1]


class FileOut(BaseModel):
    path: str
    url: str
