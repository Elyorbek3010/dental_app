import csv
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import io
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.clinic import Clinic
from app.models.payment import Payment, PaymentEvent, PaymentEventType
from app.models.specialization import Specialization
from app.models.user import User
from app.models.visit import Visit, VisitService
from app.schemas.reports import (
    ClinicFinancialSummaryResponse,
    DebtorItem,
    DebtorsReportResponse,
    DepartmentCurrencyMetrics,
    DepartmentFinancialItem,
    DepartmentFinancialsReportResponse,
    FinancialCurrencyKPI,
    PaymentMethodBreakdownItem,
    PaymentMethodsReportResponse,
    ReportPeriodMeta,
    TopServiceItem,
    TopServicesReportResponse,
    TopServicesSortBy,
)
from app.services.payment_service import ZERO, compute_currency_balances_for_visits

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _q2(val: Decimal | int | float | None) -> Decimal:
    if val is None:
        return ZERO
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _resolve_clinic_tz(clinic: Clinic) -> tuple[str, ZoneInfo]:
    tz_name = clinic.timezone or "Asia/Tashkent"
    try:
        return tz_name, ZoneInfo(tz_name)
    except Exception:
        return "Asia/Tashkent", ZoneInfo("Asia/Tashkent")


def _resolve_utc_bounds(
    clinic: Clinic,
    date_from: date | None,
    date_to: date | None,
) -> tuple[str, datetime | None, datetime | None]:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from must be less than or equal to date_to",
        )
    tz_name, tz = _resolve_clinic_tz(clinic)
    start_utc = (
        datetime.combine(date_from, time.min, tzinfo=tz).astimezone(timezone.utc)
        if date_from is not None
        else None
    )
    end_utc = (
        datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz).astimezone(
            timezone.utc
        )
        if date_to is not None
        else None
    )
    return tz_name, start_utc, end_utc


def _validate_department_in_clinic(
    db: Session,
    clinic_id: int,
    specialization_id: int | None,
) -> None:
    if specialization_id is None:
        return
    exists = db.scalar(
        select(Specialization.id).where(
            Specialization.id == specialization_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Department not found in this clinic",
        )


def _normalize_currency_filter(currency: str | None) -> str | None:
    if currency is None or not currency.strip():
        return None
    cleaned = currency.strip().upper()
    if cleaned not in ("UZS", "USD", "EUR"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported currency '{currency}'. Allowed: UZS, USD, EUR",
        )
    return cleaned


def _normalize_method_filter(payment_method: str | None) -> str | None:
    if payment_method is None or not payment_method.strip():
        return None
    cleaned = payment_method.strip().upper()
    if cleaned not in ("CASH", "CARD", "TRANSFER"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported payment method '{payment_method}'. Allowed: CASH, CARD, TRANSFER",
        )
    return cleaned


def _get_spec_map(db: Session, clinic_id: int, lang: str) -> dict[int, str]:
    specs = list(
        db.scalars(
            select(Specialization).where(Specialization.clinic_id == clinic_id)
        ).all()
    )
    return {s.id: s.get_localized_name(lang) for s in specs}


def _compute_payment_methods_rows(
    db: Session,
    clinic_id: int,
    *,
    start_utc: datetime | None,
    end_utc: datetime | None,
    specialization_id: int | None = None,
    currency: str | None = None,
    payment_method: str | None = None,
) -> list[PaymentMethodBreakdownItem]:
    """
    SQL-aggregated payment method breakdown without joining visit_services,
    preventing any join multiplication. Applies Phase 3 ledger semantics.
    """
    pay_stmt = select(
        Payment.currency,
        Payment.payment_method,
        func.coalesce(func.sum(Payment.amount), 0).label("gross_paid"),
        func.count(Payment.id).label("pay_count"),
    ).where(Payment.clinic_id == clinic_id)

    if specialization_id is not None:
        pay_stmt = pay_stmt.join(Visit, Payment.visit_id == Visit.id).where(
            Visit.clinic_id == clinic_id,
            Visit.specialization_id == specialization_id,
        )
    if start_utc is not None:
        pay_stmt = pay_stmt.where(Payment.received_at >= start_utc)
    if end_utc is not None:
        pay_stmt = pay_stmt.where(Payment.received_at < end_utc)
    if currency is not None:
        pay_stmt = pay_stmt.where(Payment.currency == currency)
    if payment_method is not None:
        pay_stmt = pay_stmt.where(Payment.payment_method == payment_method)

    pay_rows = db.execute(
        pay_stmt.group_by(Payment.currency, Payment.payment_method)
    ).all()

    ev_stmt = (
        select(
            Payment.currency,
            Payment.payment_method,
            PaymentEvent.event_type,
            func.coalesce(func.sum(PaymentEvent.amount), 0).label("ev_amount"),
            func.count(PaymentEvent.id).label("ev_count"),
        )
        .join(Payment, PaymentEvent.payment_id == Payment.id)
        .where(
            PaymentEvent.clinic_id == clinic_id,
            Payment.clinic_id == clinic_id,
        )
    )
    if specialization_id is not None:
        ev_stmt = ev_stmt.join(Visit, Payment.visit_id == Visit.id).where(
            Visit.clinic_id == clinic_id,
            Visit.specialization_id == specialization_id,
        )
    if start_utc is not None:
        ev_stmt = ev_stmt.where(PaymentEvent.created_at >= start_utc)
    if end_utc is not None:
        ev_stmt = ev_stmt.where(PaymentEvent.created_at < end_utc)
    if currency is not None:
        ev_stmt = ev_stmt.where(Payment.currency == currency)
    if payment_method is not None:
        ev_stmt = ev_stmt.where(Payment.payment_method == payment_method)

    ev_rows = db.execute(
        ev_stmt.group_by(Payment.currency, Payment.payment_method, PaymentEvent.event_type)
    ).all()

    buckets: dict[tuple[str, str], dict] = {}

    def _get(c: str, m: str) -> dict:
        key = (c, m)
        if key not in buckets:
            buckets[key] = {
                "gross": ZERO,
                "voided": ZERO,
                "refunded": ZERO,
                "pay_count": 0,
                "refund_count": 0,
                "void_count": 0,
                "correction_count": 0,
            }
        return buckets[key]

    for row in pay_rows:
        b = _get(row.currency, row.payment_method)
        b["gross"] = _q2(row.gross_paid)
        b["pay_count"] = int(row.pay_count or 0)

    for row in ev_rows:
        b = _get(row.currency, row.payment_method)
        amt = _q2(row.ev_amount)
        cnt = int(row.ev_count or 0)
        if row.event_type == PaymentEventType.VOID.value:
            b["voided"] += amt
            b["void_count"] += cnt
        elif row.event_type == PaymentEventType.CORRECTION.value:
            b["voided"] += amt
            b["correction_count"] += cnt
        elif row.event_type == PaymentEventType.REFUND.value:
            b["refunded"] += amt
            b["refund_count"] += cnt

    items: list[PaymentMethodBreakdownItem] = []
    for (curr, method) in sorted(buckets.keys()):
        b = buckets[(curr, method)]
        gross = _q2(b["gross"])
        voided = _q2(b["voided"])
        refunded = _q2(b["refunded"])
        net = _q2(gross - voided - refunded)
        pay_count = b["pay_count"]
        avg = _q2(gross / Decimal(pay_count)) if pay_count > 0 else ZERO
        items.append(
            PaymentMethodBreakdownItem(
                currency=curr,
                payment_method=method,
                gross_collected=gross,
                voided_amount=voided,
                refunded_amount=refunded,
                net_collected=net,
                payment_count=pay_count,
                average_payment=avg,
                refund_count=b["refund_count"],
                void_count=b["void_count"],
                correction_count=b["correction_count"],
            )
        )
    return items


def build_clinic_financial_summary(
    db: Session,
    clinic: Clinic,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    specialization_id: int | None = None,
    currency: str | None = None,
) -> ClinicFinancialSummaryResponse:
    _validate_department_in_clinic(db, clinic.id, specialization_id)
    curr_filter = _normalize_currency_filter(currency)
    tz_name, start_utc, end_utc = _resolve_utc_bounds(clinic, date_from, date_to)

    # 1. Period billed from active visit_services.created_at
    billed_stmt = select(
        VisitService.currency,
        func.coalesce(func.sum(VisitService.total_price), 0).label("billed"),
    ).where(
        VisitService.clinic_id == clinic.id,
        VisitService.is_voided == False,  # noqa: E712
    )
    if specialization_id is not None:
        billed_stmt = billed_stmt.where(VisitService.specialization_id == specialization_id)
    if curr_filter is not None:
        billed_stmt = billed_stmt.where(VisitService.currency == curr_filter)
    if start_utc is not None:
        billed_stmt = billed_stmt.where(VisitService.created_at >= start_utc)
    if end_utc is not None:
        billed_stmt = billed_stmt.where(VisitService.created_at < end_utc)

    period_billed_map = {
        row.currency: _q2(row.billed)
        for row in db.execute(billed_stmt.group_by(VisitService.currency)).all()
    }

    # 2. Period collections & adjustments via payment_methods aggregator (no double-counting)
    pm_items = _compute_payment_methods_rows(
        db,
        clinic.id,
        start_utc=start_utc,
        end_utc=end_utc,
        specialization_id=specialization_id,
        currency=curr_filter,
    )
    period_pay_map: dict[str, dict] = {}
    for pm in pm_items:
        agg = period_pay_map.setdefault(
            pm.currency,
            {
                "gross": ZERO,
                "voided": ZERO,
                "refunded": ZERO,
                "net": ZERO,
                "pay_count": 0,
                "refund_count": 0,
                "void_count": 0,
                "correction_count": 0,
            },
        )
        agg["gross"] += pm.gross_collected
        agg["voided"] += pm.voided_amount
        agg["refunded"] += pm.refunded_amount
        agg["net"] += pm.net_collected
        agg["pay_count"] += pm.payment_count
        agg["refund_count"] += pm.refund_count
        agg["void_count"] += pm.void_count
        agg["correction_count"] += pm.correction_count

    # 3. Current live outstanding debt & visit payment status counts via canonical Phase 3 engine
    visit_stmt = select(Visit.id).where(Visit.clinic_id == clinic.id)
    if specialization_id is not None:
        visit_stmt = visit_stmt.where(Visit.specialization_id == specialization_id)
    all_visit_ids = list(db.scalars(visit_stmt).all())
    canonical_balances = compute_currency_balances_for_visits(db, clinic.id, all_visit_ids)

    debt_map: dict[str, Decimal] = {}
    visit_status_counts: dict[str, dict[str, int]] = {}
    for balances in canonical_balances.values():
        for b in balances:
            if curr_filter is not None and b.currency != curr_filter:
                continue
            debt_map[b.currency] = _q2(debt_map.get(b.currency, ZERO) + b.outstanding_debt)
            vc = visit_status_counts.setdefault(
                b.currency,
                {"activity": 0, "paid": 0, "partial": 0, "unpaid": 0},
            )
            if b.billed > ZERO or b.net_paid > ZERO:
                vc["activity"] += 1
            if b.payment_status == "PAID":
                vc["paid"] += 1
            elif b.payment_status == "PARTIAL":
                vc["partial"] += 1
            elif b.payment_status == "UNPAID":
                vc["unpaid"] += 1

    all_currencies = sorted(
        set(period_billed_map.keys()) | set(period_pay_map.keys()) | set(debt_map.keys())
    )
    kpis: list[FinancialCurrencyKPI] = []
    for curr in all_currencies:
        p = period_pay_map.get(curr, {})
        gross = _q2(p.get("gross", ZERO))
        pay_count = int(p.get("pay_count", 0))
        avg = _q2(gross / Decimal(pay_count)) if pay_count > 0 else ZERO
        vc = visit_status_counts.get(curr, {})
        kpis.append(
            FinancialCurrencyKPI(
                currency=curr,
                period_billed=period_billed_map.get(curr, ZERO),
                period_gross_collected=gross,
                period_voided_amount=_q2(p.get("voided", ZERO)),
                period_refunded_amount=_q2(p.get("refunded", ZERO)),
                period_net_collected=_q2(p.get("net", ZERO)),
                current_outstanding_debt=debt_map.get(curr, ZERO),
                visits_with_activity=vc.get("activity", 0),
                fully_paid_visits=vc.get("paid", 0),
                partially_paid_visits=vc.get("partial", 0),
                unpaid_visits=vc.get("unpaid", 0),
                payment_count=pay_count,
                average_payment=avg,
                refund_count=int(p.get("refund_count", 0)),
                void_count=int(p.get("void_count", 0)),
                correction_count=int(p.get("correction_count", 0)),
            )
        )

    return ClinicFinancialSummaryResponse(
        meta=ReportPeriodMeta(
            clinic_id=clinic.id,
            clinic_timezone=tz_name,
            date_from=date_from,
            date_to=date_to,
        ),
        currencies=kpis,
    )


def build_payment_methods_report(
    db: Session,
    clinic: Clinic,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    specialization_id: int | None = None,
    currency: str | None = None,
    payment_method: str | None = None,
) -> PaymentMethodsReportResponse:
    _validate_department_in_clinic(db, clinic.id, specialization_id)
    curr_filter = _normalize_currency_filter(currency)
    method_filter = _normalize_method_filter(payment_method)
    tz_name, start_utc, end_utc = _resolve_utc_bounds(clinic, date_from, date_to)

    items = _compute_payment_methods_rows(
        db,
        clinic.id,
        start_utc=start_utc,
        end_utc=end_utc,
        specialization_id=specialization_id,
        currency=curr_filter,
        payment_method=method_filter,
    )
    return PaymentMethodsReportResponse(
        meta=ReportPeriodMeta(
            clinic_id=clinic.id,
            clinic_timezone=tz_name,
            date_from=date_from,
            date_to=date_to,
        ),
        items=items,
    )


def build_department_financials_report(
    db: Session,
    clinic: Clinic,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    specialization_id: int | None = None,
    currency: str | None = None,
    lang: str = "uz",
) -> DepartmentFinancialsReportResponse:
    _validate_department_in_clinic(db, clinic.id, specialization_id)
    curr_filter = _normalize_currency_filter(currency)
    tz_name, start_utc, end_utc = _resolve_utc_bounds(clinic, date_from, date_to)
    spec_map = _get_spec_map(db, clinic.id, lang)

    target_spec_ids = (
        [specialization_id]
        if specialization_id is not None
        else sorted(spec_map.keys())
    )

    # Pre-aggregate visits & distinct patients per department
    visit_stats_stmt = select(
        Visit.specialization_id,
        func.count(Visit.id).label("visit_count"),
        func.count(func.distinct(Visit.patient_id)).label("patient_count"),
    ).where(Visit.clinic_id == clinic.id)
    if specialization_id is not None:
        visit_stats_stmt = visit_stats_stmt.where(Visit.specialization_id == specialization_id)
    if date_from is not None:
        visit_stats_stmt = visit_stats_stmt.where(Visit.visit_date >= date_from)
    if date_to is not None:
        visit_stats_stmt = visit_stats_stmt.where(Visit.visit_date <= date_to)
    visit_stats_map = {
        row.specialization_id: (int(row.visit_count or 0), int(row.patient_count or 0))
        for row in db.execute(visit_stats_stmt.group_by(Visit.specialization_id)).all()
    }

    # Pre-aggregate active performed service lines & period billed per (department, currency)
    svc_stmt = select(
        VisitService.specialization_id,
        VisitService.currency,
        func.coalesce(func.sum(VisitService.total_price), 0).label("billed"),
        func.coalesce(func.sum(VisitService.quantity), 0).label("svc_count"),
    ).where(
        VisitService.clinic_id == clinic.id,
        VisitService.is_voided == False,  # noqa: E712
    )
    if specialization_id is not None:
        svc_stmt = svc_stmt.where(VisitService.specialization_id == specialization_id)
    if curr_filter is not None:
        svc_stmt = svc_stmt.where(VisitService.currency == curr_filter)
    if start_utc is not None:
        svc_stmt = svc_stmt.where(VisitService.created_at >= start_utc)
    if end_utc is not None:
        svc_stmt = svc_stmt.where(VisitService.created_at < end_utc)

    dept_billed: dict[int, dict[str, Decimal]] = {}
    dept_svc_counts: dict[int, int] = {}
    for row in db.execute(
        svc_stmt.group_by(VisitService.specialization_id, VisitService.currency)
    ).all():
        dept_billed.setdefault(row.specialization_id, {})[row.currency] = _q2(row.billed)
        dept_svc_counts[row.specialization_id] = dept_svc_counts.get(
            row.specialization_id, 0
        ) + int(row.svc_count or 0)

    # Current live outstanding debt per department via canonical Phase 3 engine
    all_visits_rows = db.execute(
        select(Visit.id, Visit.specialization_id).where(
            Visit.clinic_id == clinic.id,
            *(
                [Visit.specialization_id == specialization_id]
                if specialization_id is not None
                else []
            ),
        )
    ).all()
    visit_to_spec = {row.id: row.specialization_id for row in all_visits_rows}
    canonical_balances = compute_currency_balances_for_visits(
        db, clinic.id, list(visit_to_spec.keys())
    )
    dept_debt: dict[int, dict[str, Decimal]] = {}
    for vid, balances in canonical_balances.items():
        sid = visit_to_spec[vid]
        for b in balances:
            if curr_filter is not None and b.currency != curr_filter:
                continue
            cur_map = dept_debt.setdefault(sid, {})
            cur_map[b.currency] = _q2(cur_map.get(b.currency, ZERO) + b.outstanding_debt)

    departments_out: list[DepartmentFinancialItem] = []
    for sid in target_spec_ids:
        pm_items = _compute_payment_methods_rows(
            db,
            clinic.id,
            start_utc=start_utc,
            end_utc=end_utc,
            specialization_id=sid,
            currency=curr_filter,
        )
        pm_by_curr: dict[str, list[PaymentMethodBreakdownItem]] = {}
        for pm in pm_items:
            pm_by_curr.setdefault(pm.currency, []).append(pm)

        currs = sorted(
            set(dept_billed.get(sid, {}).keys())
            | set(pm_by_curr.keys())
            | set(dept_debt.get(sid, {}).keys())
        )
        curr_metrics: list[DepartmentCurrencyMetrics] = []
        for curr in currs:
            pms = pm_by_curr.get(curr, [])
            gross = _q2(sum((p.gross_collected for p in pms), ZERO))
            voided = _q2(sum((p.voided_amount for p in pms), ZERO))
            refunded = _q2(sum((p.refunded_amount for p in pms), ZERO))
            net = _q2(sum((p.net_collected for p in pms), ZERO))
            curr_metrics.append(
                DepartmentCurrencyMetrics(
                    currency=curr,
                    period_billed=dept_billed.get(sid, {}).get(curr, ZERO),
                    period_gross_collected=gross,
                    period_voided_amount=voided,
                    period_refunded_amount=refunded,
                    period_net_collected=net,
                    current_outstanding_debt=dept_debt.get(sid, {}).get(curr, ZERO),
                    payment_methods=pms,
                )
            )

        v_cnt, p_cnt = visit_stats_map.get(sid, (0, 0))
        departments_out.append(
            DepartmentFinancialItem(
                specialization_id=sid,
                department_name=spec_map.get(sid, f"Department #{sid}"),
                visit_count=v_cnt,
                patient_count=p_cnt,
                active_service_count=dept_svc_counts.get(sid, 0),
                currencies=curr_metrics,
            )
        )

    return DepartmentFinancialsReportResponse(
        meta=ReportPeriodMeta(
            clinic_id=clinic.id,
            clinic_timezone=tz_name,
            date_from=date_from,
            date_to=date_to,
        ),
        departments=departments_out,
    )


def build_top_services_report(
    db: Session,
    clinic: Clinic,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    specialization_id: int | None = None,
    currency: str | None = None,
    sort_by: TopServicesSortBy = "billed",
    limit: int = 20,
    lang: str = "uz",
) -> TopServicesReportResponse:
    """
    Ranks top services using historical `visit_services.service_name` and `total_price`
    snapshots, excluding voided lines and counting DISTINCT visits.
    """
    _validate_department_in_clinic(db, clinic.id, specialization_id)
    curr_filter = _normalize_currency_filter(currency)
    tz_name, start_utc, end_utc = _resolve_utc_bounds(clinic, date_from, date_to)
    spec_map = _get_spec_map(db, clinic.id, lang)

    qty_col = func.coalesce(func.sum(VisitService.quantity), 0).label("total_quantity")
    billed_col = func.coalesce(func.sum(VisitService.total_price), 0).label("total_billed")
    visits_col = func.count(func.distinct(VisitService.visit_id)).label("visit_count")

    stmt = select(
        VisitService.specialization_id,
        VisitService.service_name,
        VisitService.currency,
        qty_col,
        billed_col,
        visits_col,
    ).where(
        VisitService.clinic_id == clinic.id,
        VisitService.is_voided == False,  # noqa: E712
    )
    if specialization_id is not None:
        stmt = stmt.where(VisitService.specialization_id == specialization_id)
    if curr_filter is not None:
        stmt = stmt.where(VisitService.currency == curr_filter)
    if start_utc is not None:
        stmt = stmt.where(VisitService.created_at >= start_utc)
    if end_utc is not None:
        stmt = stmt.where(VisitService.created_at < end_utc)

    stmt = stmt.group_by(
        VisitService.specialization_id,
        VisitService.service_name,
        VisitService.currency,
    )
    if sort_by == "quantity":
        stmt = stmt.order_by(qty_col.desc(), billed_col.desc(), VisitService.service_name.asc())
    elif sort_by == "visits":
        stmt = stmt.order_by(visits_col.desc(), billed_col.desc(), VisitService.service_name.asc())
    else:
        stmt = stmt.order_by(billed_col.desc(), qty_col.desc(), VisitService.service_name.asc())

    rows = db.execute(stmt.limit(limit)).all()
    items = [
        TopServiceItem(
            specialization_id=row.specialization_id,
            department_name=spec_map.get(
                row.specialization_id, f"Department #{row.specialization_id}"
            ),
            service_name=row.service_name,
            currency=row.currency,
            total_quantity=int(row.total_quantity or 0),
            total_billed=_q2(row.total_billed),
            visit_count=int(row.visit_count or 0),
        )
        for row in rows
    ]
    return TopServicesReportResponse(
        meta=ReportPeriodMeta(
            clinic_id=clinic.id,
            clinic_timezone=tz_name,
            date_from=date_from,
            date_to=date_to,
        ),
        sort_by=sort_by,
        items=items,
    )


def build_debtors_report(
    db: Session,
    clinic: Clinic,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    specialization_id: int | None = None,
    currency: str | None = None,
    q: str | None = None,
    limit: int = 25,
    offset: int = 0,
    lang: str = "uz",
) -> DebtorsReportResponse:
    """
    Returns patients with current positive outstanding debt in `clinic.id`, separated
    by currency, reusing canonical Phase 3 visit balance calculations.
    `date_from`/`date_to` filter visits by `Visit.visit_date`.
    """
    _validate_department_in_clinic(db, clinic.id, specialization_id)
    curr_filter = _normalize_currency_filter(currency)
    tz_name, _, _ = _resolve_utc_bounds(clinic, date_from, date_to)
    spec_map = _get_spec_map(db, clinic.id, lang)

    visit_stmt = select(Visit).where(Visit.clinic_id == clinic.id)
    if specialization_id is not None:
        visit_stmt = visit_stmt.where(Visit.specialization_id == specialization_id)
    if date_from is not None:
        visit_stmt = visit_stmt.where(Visit.visit_date >= date_from)
    if date_to is not None:
        visit_stmt = visit_stmt.where(Visit.visit_date <= date_to)

    visits = list(db.scalars(visit_stmt).all())
    if not visits:
        return DebtorsReportResponse(
            meta=ReportPeriodMeta(
                clinic_id=clinic.id,
                clinic_timezone=tz_name,
                date_from=date_from,
                date_to=date_to,
                debt_basis="Current outstanding debt on matching clinic visits (filtered by Visit.visit_date when dates provided)",
            ),
            items=[],
            total=0,
            limit=limit,
            offset=offset,
        )

    visit_ids = [v.id for v in visits]
    balances_by_visit = compute_currency_balances_for_visits(db, clinic.id, visit_ids)

    # Last payment timestamp per (patient_id, currency) in this clinic
    last_pay_rows = db.execute(
        select(
            Visit.patient_id,
            Payment.currency,
            func.max(Payment.received_at).label("last_payment_at"),
        )
        .join(Visit, Payment.visit_id == Visit.id)
        .where(
            Payment.clinic_id == clinic.id,
            Visit.clinic_id == clinic.id,
            Visit.id.in_(visit_ids),
        )
        .group_by(Visit.patient_id, Payment.currency)
    ).all()
    last_pay_map = {
        (row.patient_id, row.currency): row.last_payment_at for row in last_pay_rows
    }

    # Aggregate per (patient_id, currency)
    agg: dict[tuple[int, str], dict] = {}
    for v in visits:
        for b in balances_by_visit.get(v.id, []):
            if curr_filter is not None and b.currency != curr_filter:
                continue
            if b.outstanding_debt <= ZERO:
                continue
            key = (v.patient_id, b.currency)
            entry = agg.setdefault(
                key,
                {
                    "billed": ZERO,
                    "net_paid": ZERO,
                    "outstanding": ZERO,
                    "unpaid_visit_count": 0,
                    "departments": set(),
                    "last_visit_date": None,
                },
            )
            entry["billed"] += b.billed
            entry["net_paid"] += b.net_paid
            entry["outstanding"] += b.outstanding_debt
            entry["unpaid_visit_count"] += 1
            entry["departments"].add(
                spec_map.get(v.specialization_id, f"Department #{v.specialization_id}")
            )
            if entry["last_visit_date"] is None or v.visit_date > entry["last_visit_date"]:
                entry["last_visit_date"] = v.visit_date

    if not agg:
        return DebtorsReportResponse(
            meta=ReportPeriodMeta(
                clinic_id=clinic.id,
                clinic_timezone=tz_name,
                date_from=date_from,
                date_to=date_to,
                debt_basis="Current outstanding debt on matching clinic visits (filtered by Visit.visit_date when dates provided)",
            ),
            items=[],
            total=0,
            limit=limit,
            offset=offset,
        )

    debtor_patient_ids = {pid for pid, _ in agg.keys()}
    patients_map = {
        u.id: u
        for u in db.scalars(select(User).where(User.id.in_(debtor_patient_ids))).all()
    }

    search_term = q.strip().lower() if q and q.strip() else None
    all_items: list[DebtorItem] = []
    for (pid, curr), entry in agg.items():
        patient = patients_map.get(pid)
        if not patient:
            continue
        # Preserve Patient Card clinic privacy
        if patient.clinic_id is not None and patient.clinic_id != clinic.id:
            continue
        if search_term:
            name_match = search_term in patient.full_name.lower()
            phone_match = search_term in (patient.phone or "").lower()
            id_match = search_term == str(patient.id)
            if not (name_match or phone_match or id_match):
                continue

        all_items.append(
            DebtorItem(
                patient_id=patient.id,
                patient_name=patient.full_name,
                patient_phone=patient.phone,
                currency=curr,
                billed=_q2(entry["billed"]),
                net_paid=_q2(entry["net_paid"]),
                outstanding_debt=_q2(entry["outstanding"]),
                unpaid_visit_count=entry["unpaid_visit_count"],
                departments=sorted(entry["departments"]),
                last_visit_date=entry["last_visit_date"],
                last_payment_at=last_pay_map.get((pid, curr)),
            )
        )

    all_items.sort(
        key=lambda item: (item.currency, -item.outstanding_debt, item.patient_name.lower())
    )
    total = len(all_items)
    paged = all_items[offset : offset + limit]

    return DebtorsReportResponse(
        meta=ReportPeriodMeta(
            clinic_id=clinic.id,
            clinic_timezone=tz_name,
            date_from=date_from,
            date_to=date_to,
            debt_basis="Current outstanding debt on matching clinic visits (filtered by Visit.visit_date when dates provided)",
        ),
        items=paged,
        total=total,
        limit=limit,
        offset=offset,
    )


def _sanitize_csv_cell(value: object) -> str:
    """Neutralizes spreadsheet formula injection on untrusted text values."""
    text_val = "" if value is None else str(value)
    if text_val and text_val[0] in FORMULA_PREFIXES:
        return f"'{text_val}"
    return text_val


def render_csv_rows(headers: list[str], rows: list[list[object]]) -> str:
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Uzbek/Russian/English Excel compatibility
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue()
