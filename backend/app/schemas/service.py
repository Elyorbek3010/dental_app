from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_CURRENCIES = {"UZS", "USD", "EUR"}


def _validate_service_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Service name cannot be blank")
    if len(cleaned) > 200:
        raise ValueError("Service name must be at most 200 characters")
    return cleaned


def _validate_description(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 1000:
        raise ValueError("Description must be at most 1000 characters")
    return cleaned


def _validate_price(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("Price must be a finite decimal number")
    if value < Decimal("0"):
        raise ValueError("Price must be greater than or equal to 0")
    quantized = value.quantize(Decimal("0.01"))
    if quantized != value and value.as_tuple().exponent < -2:
        raise ValueError("Price can have at most 2 decimal places")
    return quantized


def _validate_currency(value: str) -> str:
    cleaned = value.strip().upper()
    if cleaned not in ALLOWED_CURRENCIES:
        raise ValueError(f"Unsupported currency '{value}'. Allowed: {', '.join(sorted(ALLOWED_CURRENCIES))}")
    return cleaned


class ServiceCreate(BaseModel):
    specialization_id: int = Field(..., gt=0)
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal = Field(..., ge=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str = Field(default="UZS", min_length=3, max_length=10)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        return _validate_service_name(v)

    @field_validator("description")
    @classmethod
    def check_description(cls, v: str | None) -> str | None:
        return _validate_description(v)

    @field_validator("price")
    @classmethod
    def check_price(cls, v: Decimal) -> Decimal:
        return _validate_price(v)

    @field_validator("currency")
    @classmethod
    def check_currency(cls, v: str) -> str:
        return _validate_currency(v)


class ServiceUpdate(BaseModel):
    specialization_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal | None = Field(default=None, ge=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=10)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_service_name(v)

    @field_validator("description")
    @classmethod
    def check_description(cls, v: str | None) -> str | None:
        return _validate_description(v)

    @field_validator("price")
    @classmethod
    def check_price(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return None
        return _validate_price(v)

    @field_validator("currency")
    @classmethod
    def check_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_currency(v)


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    clinic_id: int
    specialization_id: int
    name: str
    description: str | None = None
    price: Decimal
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    specialization_name: str | None = None
    specialization_name_uz: str | None = None
    specialization_name_ru: str | None = None
    specialization_name_en: str | None = None
