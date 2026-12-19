from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class ReportPeriodMeta(BaseModel):
    clinic_id: int
    clinic_timezone: str
    date_from: date | None = None
    date_to: date | None = None
    billing_basis: str = "visit_services.created_at (clinic local dates converted to UTC)"
    collection_basis: str = "payments.received_at & payment_events.created_at (clinic local dates converted to UTC)"
    debt_basis: str = "Current live outstanding balance snapshot (all non-voided services minus net collected payments)"


class FinancialCurrencyKPI(BaseModel):
    currency: str
    period_billed: Decimal = Decimal("0.00")
    period_gross_collected: Decimal = Decimal("0.00")
    period_voided_amount: Decimal = Decimal("0.00")
    period_refunded_amount: Decimal = Decimal("0.00")
    period_net_collected: Decimal = Decimal("0.00")
    current_outstanding_debt: Decimal = Decimal("0.00")
    visits_with_activity: int = 0
    fully_paid_visits: int = 0
    partially_paid_visits: int = 0
    unpaid_visits: int = 0
    payment_count: int = 0
    average_payment: Decimal = Decimal("0.00")
    refund_count: int = 0
    void_count: int = 0
    correction_count: int = 0


class ClinicFinancialSummaryResponse(BaseModel):
    meta: ReportPeriodMeta
    currencies: list[FinancialCurrencyKPI] = Field(default_factory=list)


class PaymentMethodBreakdownItem(BaseModel):
    currency: str
    payment_method: str
    gross_collected: Decimal = Decimal("0.00")
    voided_amount: Decimal = Decimal("0.00")
    refunded_amount: Decimal = Decimal("0.00")
    net_collected: Decimal = Decimal("0.00")
    payment_count: int = 0
    average_payment: Decimal = Decimal("0.00")
    refund_count: int = 0
    void_count: int = 0
    correction_count: int = 0


class PaymentMethodsReportResponse(BaseModel):
    meta: ReportPeriodMeta
    items: list[PaymentMethodBreakdownItem] = Field(default_factory=list)


class DepartmentCurrencyMetrics(BaseModel):
    currency: str
    period_billed: Decimal = Decimal("0.00")
    period_gross_collected: Decimal = Decimal("0.00")
    period_voided_amount: Decimal = Decimal("0.00")
    period_refunded_amount: Decimal = Decimal("0.00")
    period_net_collected: Decimal = Decimal("0.00")
    current_outstanding_debt: Decimal = Decimal("0.00")
    payment_methods: list[PaymentMethodBreakdownItem] = Field(default_factory=list)


class DepartmentFinancialItem(BaseModel):
    specialization_id: int
    department_name: str
    visit_count: int = 0
    patient_count: int = 0
    active_service_count: int = 0
    currencies: list[DepartmentCurrencyMetrics] = Field(default_factory=list)


class DepartmentFinancialsReportResponse(BaseModel):
    meta: ReportPeriodMeta
    departments: list[DepartmentFinancialItem] = Field(default_factory=list)


TopServicesSortBy = Literal["billed", "quantity", "visits"]


class TopServiceItem(BaseModel):
    specialization_id: int
    department_name: str
    service_name: str
    currency: str
    total_quantity: int
    total_billed: Decimal
    visit_count: int


class TopServicesReportResponse(BaseModel):
    meta: ReportPeriodMeta
    sort_by: TopServicesSortBy
    items: list[TopServiceItem] = Field(default_factory=list)


class DebtorItem(BaseModel):
    patient_id: int
    patient_name: str
    patient_phone: str | None = None
    currency: str
    billed: Decimal
    net_paid: Decimal
    outstanding_debt: Decimal
    unpaid_visit_count: int
    departments: list[str] = Field(default_factory=list)
    last_visit_date: date | None = None
    last_payment_at: datetime | None = None


class DebtorsReportResponse(BaseModel):
    meta: ReportPeriodMeta
    items: list[DebtorItem] = Field(default_factory=list)
    total: int = 0
    limit: int = 25
    offset: int = 0
