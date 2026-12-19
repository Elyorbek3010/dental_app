from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_language, require_roles
from app.models.clinic import Clinic
from app.models.user import User, UserRole
from app.schemas.reports import (
    ClinicFinancialSummaryResponse,
    DebtorsReportResponse,
    DepartmentFinancialsReportResponse,
    PaymentMethodsReportResponse,
    TopServicesReportResponse,
    TopServicesSortBy,
)
from app.services.reporting_service import (
    build_clinic_financial_summary,
    build_debtors_report,
    build_department_financials_report,
    build_payment_methods_report,
    build_top_services_report,
    render_csv_rows,
)

reports_router = APIRouter(
    prefix="/api/reports",
    tags=["Reports"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


def _get_admin_clinic_or_404(db: Session, admin: User) -> Clinic:
    if not admin.clinic_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin user is not assigned to any clinic",
        )
    clinic = db.scalar(select(Clinic).where(Clinic.id == admin.clinic_id))
    if not clinic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clinic not found",
        )
    return clinic


@reports_router.get("/financial-summary", response_model=ClinicFinancialSummaryResponse)
def get_financial_summary(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> ClinicFinancialSummaryResponse:
    clinic = _get_admin_clinic_or_404(db, admin)
    return build_clinic_financial_summary(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
    )


@reports_router.get("/payment-methods", response_model=PaymentMethodsReportResponse)
def get_payment_methods_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    payment_method: str | None = Query(default=None, max_length=16),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> PaymentMethodsReportResponse:
    clinic = _get_admin_clinic_or_404(db, admin)
    return build_payment_methods_report(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
        payment_method=payment_method,
    )


@reports_router.get("/department-financials", response_model=DepartmentFinancialsReportResponse)
def get_department_financials(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> DepartmentFinancialsReportResponse:
    clinic = _get_admin_clinic_or_404(db, admin)
    return build_department_financials_report(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
        lang=lang,
    )


@reports_router.get("/top-services", response_model=TopServicesReportResponse)
def get_top_services(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    sort_by: TopServicesSortBy = Query(default="billed"),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> TopServicesReportResponse:
    clinic = _get_admin_clinic_or_404(db, admin)
    return build_top_services_report(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
        sort_by=sort_by,
        limit=limit,
        lang=lang,
    )


@reports_router.get("/debtors", response_model=DebtorsReportResponse)
def get_debtors_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> DebtorsReportResponse:
    clinic = _get_admin_clinic_or_404(db, admin)
    return build_debtors_report(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
        q=q,
        limit=limit,
        offset=offset,
        lang=lang,
    )


# =========================================================================
# CSV Exports (UTF-8 with BOM + Formula Injection Protection)
# =========================================================================


def _csv_response(csv_text: str, filename: str) -> Response:
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@reports_router.get("/export/financial-summary")
def export_financial_summary_csv(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> Response:
    clinic = _get_admin_clinic_or_404(db, admin)
    report = build_clinic_financial_summary(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
    )
    period_label = f"{date_from or 'ALL'}..{date_to or 'ALL'}"
    rows = [
        [
            period_label,
            report.meta.clinic_timezone,
            k.currency,
            str(k.period_billed),
            str(k.period_gross_collected),
            str(k.period_voided_amount),
            str(k.period_refunded_amount),
            str(k.period_net_collected),
            str(k.current_outstanding_debt),
            k.visits_with_activity,
            k.fully_paid_visits,
            k.partially_paid_visits,
            k.unpaid_visits,
            k.payment_count,
            str(k.average_payment),
        ]
        for k in report.currencies
    ]
    csv_text = render_csv_rows(
        [
            "Period",
            "Timezone",
            "Currency",
            "Period Billed",
            "Period Gross Collected",
            "Period Voided",
            "Period Refunded",
            "Period Net Collected",
            "Current Outstanding Debt",
            "Visits With Activity",
            "Fully Paid Visits",
            "Partially Paid Visits",
            "Unpaid Visits",
            "Payment Count",
            "Average Payment",
        ],
        rows,
    )
    return _csv_response(csv_text, "clinic-financial-summary.csv")


@reports_router.get("/export/department-financials")
def export_department_financials_csv(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> Response:
    clinic = _get_admin_clinic_or_404(db, admin)
    report = build_department_financials_report(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
        lang=lang,
    )
    period_label = f"{date_from or 'ALL'}..{date_to or 'ALL'}"
    rows: list[list[object]] = []
    for dept in report.departments:
        for c in dept.currencies:
            rows.append(
                [
                    period_label,
                    dept.department_name,
                    c.currency,
                    str(c.period_billed),
                    str(c.period_net_collected),
                    str(c.current_outstanding_debt),
                    dept.visit_count,
                    dept.patient_count,
                    dept.active_service_count,
                ]
            )
    csv_text = render_csv_rows(
        [
            "Period",
            "Department",
            "Currency",
            "Period Billed",
            "Period Net Collected",
            "Current Outstanding Debt",
            "Visits",
            "Patients",
            "Active Performed Services",
        ],
        rows,
    )
    return _csv_response(csv_text, "department-financials.csv")


@reports_router.get("/export/top-services")
def export_top_services_csv(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    sort_by: TopServicesSortBy = Query(default="billed"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> Response:
    clinic = _get_admin_clinic_or_404(db, admin)
    report = build_top_services_report(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
        sort_by=sort_by,
        limit=limit,
        lang=lang,
    )
    period_label = f"{date_from or 'ALL'}..{date_to or 'ALL'}"
    rows = [
        [
            period_label,
            item.department_name,
            item.service_name,
            item.currency,
            item.total_quantity,
            str(item.total_billed),
            item.visit_count,
        ]
        for item in report.items
    ]
    csv_text = render_csv_rows(
        [
            "Period",
            "Department",
            "Service Name (Snapshot)",
            "Currency",
            "Total Quantity",
            "Total Billed",
            "Visit Count",
        ],
        rows,
    )
    return _csv_response(csv_text, "top-services.csv")


@reports_router.get("/export/debtors")
def export_debtors_csv(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    specialization_id: int | None = Query(default=None, gt=0),
    currency: str | None = Query(default=None, max_length=10),
    q: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> Response:
    clinic = _get_admin_clinic_or_404(db, admin)
    report = build_debtors_report(
        db,
        clinic,
        date_from=date_from,
        date_to=date_to,
        specialization_id=specialization_id,
        currency=currency,
        q=q,
        limit=500,
        offset=0,
        lang=lang,
    )
    rows = [
        [
            item.patient_id,
            item.patient_name,
            item.patient_phone or "",
            ", ".join(item.departments),
            item.currency,
            str(item.billed),
            str(item.net_paid),
            str(item.outstanding_debt),
            item.unpaid_visit_count,
            str(item.last_visit_date or ""),
            item.last_payment_at.isoformat() if item.last_payment_at else "",
        ]
        for item in report.items
    ]
    csv_text = render_csv_rows(
        [
            "Patient ID",
            "Patient Name",
            "Phone",
            "Departments",
            "Currency",
            "Billed",
            "Net Paid",
            "Current Outstanding Debt",
            "Unpaid Visits",
            "Last Visit Date",
            "Last Payment At",
        ],
        rows,
    )
    return _csv_response(csv_text, "outstanding-debtors.csv")
