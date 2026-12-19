from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.payment import PaymentMethod
from app.schemas.service import ALLOWED_CURRENCIES


def _validate_positive_amount(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("Amount must be a finite decimal number")
    if value <= Decimal("0"):
        raise ValueError("Amount must be greater than 0")
    quantized = value.quantize(Decimal("0.01"))
    if quantized != value and value.as_tuple().exponent < -2:
        raise ValueError("Amount can have at most 2 decimal places")
    return quantized


def _validate_currency(value: str) -> str:
    cleaned = value.strip().upper()
    if cleaned not in ALLOWED_CURRENCIES:
        raise ValueError(
            f"Unsupported currency '{value}'. Allowed: {', '.join(sorted(ALLOWED_CURRENCIES))}"
        )
    return cleaned


def _validate_reason(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Reason cannot be blank")
    if len(cleaned) > 1000:
        raise ValueError("Reason must be at most 1000 characters")
    return cleaned


def _clean_optional_str(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Value must be at most {max_len} characters")
    return cleaned


class PaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str = Field(default="UZS", min_length=3, max_length=10)
    payment_method: PaymentMethod
    reference_number: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=128)

    @field_validator("amount")
    @classmethod
    def check_amount(cls, v: Decimal) -> Decimal:
        return _validate_positive_amount(v)

    @field_validator("currency")
    @classmethod
    def check_currency(cls, v: str) -> str:
        return _validate_currency(v)

    @field_validator("reference_number")
    @classmethod
    def check_reference_number(cls, v: str | None) -> str | None:
        return _clean_optional_str(v, 100)

    @field_validator("notes")
    @classmethod
    def check_notes(cls, v: str | None) -> str | None:
        return _clean_optional_str(v, 1000)

    @field_validator("idempotency_key")
    @classmethod
    def check_idempotency_key(cls, v: str | None) -> str | None:
        return _clean_optional_str(v, 128)


class PaymentVoidRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: str) -> str:
        return _validate_reason(v)


class PaymentRefundRequest(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"), max_digits=12, decimal_places=2)
    reason: str = Field(..., min_length=1, max_length=1000)

    @field_validator("amount")
    @classmethod
    def check_amount(cls, v: Decimal) -> Decimal:
        return _validate_positive_amount(v)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: str) -> str:
        return _validate_reason(v)


class PaymentCorrectRequest(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"), max_digits=12, decimal_places=2)
    payment_method: PaymentMethod
    currency: str | None = Field(default=None, min_length=3, max_length=10)
    reference_number: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)
    reason: str = Field(..., min_length=1, max_length=1000)

    @field_validator("amount")
    @classmethod
    def check_amount(cls, v: Decimal) -> Decimal:
        return _validate_positive_amount(v)

    @field_validator("currency")
    @classmethod
    def check_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_currency(v)

    @field_validator("reference_number")
    @classmethod
    def check_reference_number(cls, v: str | None) -> str | None:
        return _clean_optional_str(v, 100)

    @field_validator("notes")
    @classmethod
    def check_notes(cls, v: str | None) -> str | None:
        return _clean_optional_str(v, 1000)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: str) -> str:
        return _validate_reason(v)


class PaymentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    clinic_id: int
    visit_id: int
    payment_id: int
    event_type: str
    amount: Decimal
    currency: str
    reason: str
    acted_by_user_id: int
    acted_by_name: str | None = None
    replacement_payment_id: int | None = None
    created_at: datetime


class PaymentResponse(BaseModel):
    id: int
    clinic_id: int
    visit_id: int
    amount: Decimal
    currency: str
    payment_method: str
    reference_number: str | None = None
    notes: str | None = None
    received_by_user_id: int
    received_by_name: str | None = None
    received_at: datetime
    created_at: datetime
    status: str  # ACTIVE, PARTIALLY_REFUNDED, REFUNDED, VOIDED, CORRECTED
    refunded_amount: Decimal = Decimal("0.00")
    net_amount: Decimal = Decimal("0.00")
    refundable_amount: Decimal = Decimal("0.00")
    events: list[PaymentEventResponse] = Field(default_factory=list)


class CurrencyBalanceResponse(BaseModel):
    currency: str
    billed: Decimal = Decimal("0.00")
    gross_paid: Decimal = Decimal("0.00")
    voided_amount: Decimal = Decimal("0.00")
    refunded_amount: Decimal = Decimal("0.00")
    net_paid: Decimal = Decimal("0.00")
    outstanding_debt: Decimal = Decimal("0.00")
    payment_status: str  # NO_CHARGES, UNPAID, PARTIAL, PAID


class VisitFinancialSummaryResponse(BaseModel):
    visit_id: int
    clinic_id: int
    balances: list[CurrencyBalanceResponse]
    payments: list[PaymentResponse]


class PatientFinancialSummaryResponse(BaseModel):
    patient_id: int
    clinic_id: int
    balances: list[CurrencyBalanceResponse]


class PaymentCorrectionResponse(BaseModel):
    original_payment: PaymentResponse
    replacement_payment: PaymentResponse
    event: PaymentEventResponse
