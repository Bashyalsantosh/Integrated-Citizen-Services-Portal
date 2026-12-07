import re
import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.config import settings
from app.modules.auth.identifiers import normalize_email, normalize_phone


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name_ne: str = Field(min_length=2, max_length=200)
    full_name_en: str = Field(min_length=2, max_length=200)
    date_of_birth: date
    gender: Literal["MALE", "FEMALE", "OTHER"]
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=20)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("full_name_ne", "full_name_en", mode="before")
    @classmethod
    def strip_names(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", "phone", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = normalize_email(value)
        if normalized is None:
            raise ValueError("अमान्य email ठेगाना")
        return normalized

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = normalize_phone(value)
        if normalized is None:
            raise ValueError("अमान्य मोबाइल नम्बर (97/98 बाट सुरु हुने १० अङ्क)")
        return normalized

    @field_validator("date_of_birth")
    @classmethod
    def check_dob(cls, value: date) -> date:
        today = date.today()
        if value > today:
            raise ValueError("जन्म मिति भविष्यको हुन सक्दैन")
        age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
        if age < settings.min_registration_age_years:
            raise ValueError(f"दर्ता गर्न कम्तीमा {settings.min_registration_age_years} वर्ष पुगेको हुनुपर्छ")
        if age > 120:
            raise ValueError("जन्म मिति अमान्य छ")
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        if not re.search(r"[a-z]", value):
            raise ValueError("पासवर्डमा कम्तीमा एक सानो अक्षर चाहिन्छ")
        if not re.search(r"[A-Z]", value):
            raise ValueError("पासवर्डमा कम्तीमा एक ठूलो अक्षर चाहिन्छ")
        if not re.search(r"\d", value):
            raise ValueError("पासवर्डमा कम्तीमा एक अङ्क चाहिन्छ")
        if not re.search(r"[^A-Za-z0-9]", value):
            raise ValueError("पासवर्डमा कम्तीमा एक चिन्ह चाहिन्छ")
        return value

    @model_validator(mode="after")
    def require_contact(self) -> "RegisterRequest":
        if self.email is None and self.phone is None:
            raise ValueError("email वा मोबाइल नम्बर मध्ये कम्तीमा एक अनिवार्य छ")
        return self


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RegisterResponse(BaseModel):
    id: uuid.UUID
    citizen_id: uuid.UUID | None
    role: str
    email: str | None
    phone: str | None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class MeResponse(BaseModel):
    id: uuid.UUID
    role: str
    citizen_id: uuid.UUID | None
    email: str | None
    phone: str | None
    is_email_verified: bool
    is_phone_verified: bool
    is_mfa_enabled: bool
    permissions: list[str]


class MessageResponse(BaseModel):
    message: str
