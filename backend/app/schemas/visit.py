from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.payment import CurrencyBalanceResponse

# Permanent teeth (11-18, 21-28, 31-38, 41-48) and deciduous teeth (51-55, 61-65, 71-75, 81-85)
VALID_FDI_TEETH: frozenset[str] = frozenset(
    {
        *(f"{q}{n}" for q in (1, 2, 3, 4) for n in range(1, 9)),
        *(f"{q}{n}" for q in (5, 6, 7, 8) for n in range(1, 6)),
    }
)


def _clean_optional_text(value: str | None, max_len: int, label: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"{label} must be at most {max_len} characters")
    return cleaned


def _validate_tooth_number(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned not in VALID_FDI_TEETH:
        raise ValueError(
            "Invalid FDI tooth number. Allowed: permanent (11-18, 21-28, 31-38, 41-48) "
            "or deciduous (51-55, 61-65, 71-75, 81-85)"
        )
    return cleaned


class VisitServiceCreate(BaseModel):
    service_id: int = Field(..., gt=0)
    quantity: int = Field(default=1, ge=1, le=100)
    tooth_number: str | None = Field(default=None, max_length=10)

    @field_validator("tooth_number")
    @classmethod
    def check_tooth_number(cls, v: str | None) -> str | None:
        return _validate_tooth_number(v)


class VisitServiceVoidRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Void reason cannot be blank")
        if len(cleaned) > 1000:
            raise ValueError("Void reason must be at most 1000 characters")
        return cleaned


class VisitServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    visit_id: int
    clinic_id: int
    specialization_id: int
    service_id: int
    service_name: str
    unit_price: Decimal
    currency: str
    quantity: int
    total_price: Decimal
    tooth_number: str | None = None
    created_at: datetime
    is_voided: bool = False
    voided_at: datetime | None = None
    voided_by_user_id: int | None = None
    voided_by_name: str | None = None
    void_reason: str | None = None


class VisitCreate(BaseModel):
    patient_id: int = Field(..., gt=0)
    doctor_id: int = Field(..., gt=0)
    queue_ticket_id: int | None = Field(default=None, gt=0)
    visit_date: date | None = None
    diagnosis: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    services: list[VisitServiceCreate] = Field(default_factory=list)

    @field_validator("diagnosis")
    @classmethod
    def check_diagnosis(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, 2000, "Diagnosis")

    @field_validator("notes")
    @classmethod
    def check_notes(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, 4000, "Notes")


class VisitUpdate(BaseModel):
    visit_date: date | None = None
    diagnosis: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("diagnosis")
    @classmethod
    def check_diagnosis(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, 2000, "Diagnosis")

    @field_validator("notes")
    @classmethod
    def check_notes(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, 4000, "Notes")


class VisitDetailResponse(BaseModel):
    id: int
    clinic_id: int
    patient_id: int
    patient_name: str
    patient_phone: str | None = None
    doctor_id: int
    doctor_name: str
    specialization_id: int
    specialization_name: str | None = None
    queue_ticket_id: int | None = None
    ticket_number: int | None = None
    visit_date: date
    diagnosis: str | None = None
    notes: str | None = None
    created_by_user_id: int
    created_at: datetime
    updated_at: datetime
    services: list[VisitServiceResponse] = Field(default_factory=list)
    services_count: int = 0
    services_total: Decimal = Decimal("0.00")
    currency: str = "UZS"
    financial_balances: list[CurrencyBalanceResponse] = Field(default_factory=list)


class VisitListResponse(BaseModel):
    items: list[VisitDetailResponse]
    total: int
    limit: int
    offset: int


class ClinicPatientCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    phone: str = Field(..., min_length=5, max_length=30)

    @field_validator("full_name")
    @classmethod
    def check_full_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Full name cannot be blank")
        return cleaned

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 5:
            raise ValueError("Phone number is too short")
        return cleaned


class ClinicPatientSummary(BaseModel):
    id: int
    full_name: str
    phone: str
    created_at: datetime
    visit_count: int = 0
    last_visit_date: date | None = None


class PatientCardResponse(BaseModel):
    patient: ClinicPatientSummary
    total_visits: int
    financial_balances: list[CurrencyBalanceResponse] = Field(default_factory=list)
    visits: list[VisitDetailResponse]


class EligibleQueueTicketResponse(BaseModel):
    ticket_id: int
    ticket_number: int
    status: str
    queue_date: date
    doctor_id: int
    doctor_name: str
    specialization_id: int
    specialization_name: str | None = None
    patient_id: int
    patient_name: str
    patient_phone: str | None = None
