from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.payment import Payment, PaymentEvent, PaymentEventType
from app.models.user import User
from app.models.visit import Visit, VisitService
from app.schemas.payment import (
    CurrencyBalanceResponse,
    PaymentEventResponse,
    PaymentResponse,
)

ZERO = Decimal("0.00")


def _q2(val: Decimal) -> Decimal:
    return Decimal(val).quantize(Decimal("0.01"))


def lock_clinic_visit_for_update(db: Session, clinic_id: int, visit_id: int) -> Visit:
    """
    Acquires a PostgreSQL row-level FOR UPDATE lock on the visit within `clinic_id`
    to serialize concurrent payments, refunds, voids, corrections, and service voids.
    """
    visit = db.scalar(
        select(Visit)
        .where(Visit.id == visit_id, Visit.clinic_id == clinic_id)
        .with_for_update()
    )
    if not visit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Visit not found in this clinic",
        )
    return visit


def compute_currency_balances_for_visits(
    db: Session,
    clinic_id: int,
    visit_ids: list[int],
) -> dict[int, list[CurrencyBalanceResponse]]:
    """
    Computes authoritative currency-separated financial balances for one or more visits.
    Never combines different currencies. Never counts voided services as billed or
    voided/corrected/refunded amounts as net paid.
    """
    if not visit_ids:
        return {}

    service_rows = list(
        db.scalars(
            select(VisitService).where(
                VisitService.clinic_id == clinic_id,
                VisitService.visit_id.in_(visit_ids),
                VisitService.is_voided == False,  # noqa: E712
            )
        ).all()
    )
    payment_rows = list(
        db.scalars(
            select(Payment).where(
                Payment.clinic_id == clinic_id,
                Payment.visit_id.in_(visit_ids),
            )
        ).all()
    )
    event_rows = list(
        db.scalars(
            select(PaymentEvent).where(
                PaymentEvent.clinic_id == clinic_id,
                PaymentEvent.visit_id.in_(visit_ids),
            )
        ).all()
    )

    per_visit: dict[int, dict[str, dict[str, Decimal]]] = {vid: {} for vid in visit_ids}

    def _bucket(vid: int, curr: str) -> dict[str, Decimal]:
        c = curr.upper()
        buckets = per_visit.setdefault(vid, {})
        if c not in buckets:
            buckets[c] = {
                "billed": ZERO,
                "gross_paid": ZERO,
                "voided": ZERO,
                "refunded": ZERO,
            }
        return buckets[c]

    for svc in service_rows:
        _bucket(svc.visit_id, svc.currency)["billed"] += _q2(svc.total_price)

    for pay in payment_rows:
        _bucket(pay.visit_id, pay.currency)["gross_paid"] += _q2(pay.amount)

    for ev in event_rows:
        b = _bucket(ev.visit_id, ev.currency)
        if ev.event_type in (PaymentEventType.VOID.value, PaymentEventType.CORRECTION.value):
            b["voided"] += _q2(ev.amount)
        elif ev.event_type == PaymentEventType.REFUND.value:
            b["refunded"] += _q2(ev.amount)

    result: dict[int, list[CurrencyBalanceResponse]] = {}
    for vid in visit_ids:
        balances: list[CurrencyBalanceResponse] = []
        for curr in sorted(per_visit.get(vid, {}).keys()):
            b = per_visit[vid][curr]
            billed = _q2(b["billed"])
            gross_paid = _q2(b["gross_paid"])
            voided = _q2(b["voided"])
            refunded = _q2(b["refunded"])
            net_paid = _q2(gross_paid - voided - refunded)
            outstanding = _q2(billed - net_paid)
            if outstanding < ZERO:
                outstanding = ZERO

            if billed == ZERO and net_paid == ZERO:
                p_status = "NO_CHARGES"
            elif outstanding == ZERO:
                p_status = "PAID"
            elif net_paid > ZERO:
                p_status = "PARTIAL"
            else:
                p_status = "UNPAID"

            balances.append(
                CurrencyBalanceResponse(
                    currency=curr,
                    billed=billed,
                    gross_paid=gross_paid,
                    voided_amount=voided,
                    refunded_amount=refunded,
                    net_paid=net_paid,
                    outstanding_debt=outstanding,
                    payment_status=p_status,
                )
            )
        result[vid] = balances
    return result


def aggregate_patient_balances(
    db: Session,
    clinic_id: int,
    visit_ids: list[int],
) -> list[CurrencyBalanceResponse]:
    """
    Aggregates currency-separated balances across all visits of a patient within `clinic_id`.
    Never mixes different currencies.
    """
    if not visit_ids:
        return []

    per_visit = compute_currency_balances_for_visits(db, clinic_id, visit_ids)
    totals: dict[str, dict[str, Decimal]] = {}
    for balances in per_visit.values():
        for b in balances:
            if b.currency not in totals:
                totals[b.currency] = {
                    "billed": ZERO,
                    "gross_paid": ZERO,
                    "voided": ZERO,
                    "refunded": ZERO,
                    "net_paid": ZERO,
                    "outstanding": ZERO,
                }
            t = totals[b.currency]
            t["billed"] += b.billed
            t["gross_paid"] += b.gross_paid
            t["voided"] += b.voided_amount
            t["refunded"] += b.refunded_amount
            t["net_paid"] += b.net_paid
            t["outstanding"] += b.outstanding_debt

    output: list[CurrencyBalanceResponse] = []
    for curr in sorted(totals.keys()):
        t = totals[curr]
        billed = _q2(t["billed"])
        net_paid = _q2(t["net_paid"])
        outstanding = _q2(t["outstanding"])
        if billed == ZERO and net_paid == ZERO:
            p_status = "NO_CHARGES"
        elif outstanding == ZERO:
            p_status = "PAID"
        elif net_paid > ZERO:
            p_status = "PARTIAL"
        else:
            p_status = "UNPAID"
        output.append(
            CurrencyBalanceResponse(
                currency=curr,
                billed=billed,
                gross_paid=_q2(t["gross_paid"]),
                voided_amount=_q2(t["voided"]),
                refunded_amount=_q2(t["refunded"]),
                net_paid=net_paid,
                outstanding_debt=outstanding,
                payment_status=p_status,
            )
        )
    return output


def compute_payment_state(
    payment: Payment,
    events: list[PaymentEvent],
) -> tuple[str, Decimal, Decimal, Decimal]:
    """
    Returns (status, refunded_amount, net_amount, refundable_amount) for a payment
    from its append-only audit events.
    """
    has_void = any(e.event_type == PaymentEventType.VOID.value for e in events)
    has_correction = any(e.event_type == PaymentEventType.CORRECTION.value for e in events)
    refunded = _q2(
        sum(
            (_q2(e.amount) for e in events if e.event_type == PaymentEventType.REFUND.value),
            ZERO,
        )
    )
    orig = _q2(payment.amount)

    if has_void:
        return "VOIDED", refunded, ZERO, ZERO
    if has_correction:
        return "CORRECTED", refunded, ZERO, ZERO

    net = _q2(orig - refunded)
    if net < ZERO:
        net = ZERO
    if refunded == ZERO:
        return "ACTIVE", ZERO, orig, orig
    if net == ZERO:
        return "REFUNDED", refunded, ZERO, ZERO
    return "PARTIALLY_REFUNDED", refunded, net, net


def hydrate_payments(
    db: Session,
    payments: list[Payment],
) -> list[PaymentResponse]:
    if not payments:
        return []

    payment_ids = [p.id for p in payments]
    events = list(
        db.scalars(
            select(PaymentEvent)
            .where(PaymentEvent.payment_id.in_(payment_ids))
            .order_by(PaymentEvent.created_at.asc(), PaymentEvent.id.asc())
        ).all()
    )

    user_ids = {p.received_by_user_id for p in payments} | {e.acted_by_user_id for e in events}
    users_map = {
        u.id: u.full_name
        for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()
    }

    events_by_payment: dict[int, list[PaymentEvent]] = {pid: [] for pid in payment_ids}
    for ev in events:
        events_by_payment.setdefault(ev.payment_id, []).append(ev)

    responses: list[PaymentResponse] = []
    for p in payments:
        p_events = events_by_payment.get(p.id, [])
        p_status, refunded_amt, net_amt, refundable_amt = compute_payment_state(p, p_events)
        responses.append(
            PaymentResponse(
                id=p.id,
                clinic_id=p.clinic_id,
                visit_id=p.visit_id,
                amount=_q2(p.amount),
                currency=p.currency,
                payment_method=p.payment_method,
                reference_number=p.reference_number,
                notes=p.notes,
                received_by_user_id=p.received_by_user_id,
                received_by_name=users_map.get(p.received_by_user_id),
                received_at=p.received_at,
                created_at=p.created_at,
                status=p_status,
                refunded_amount=refunded_amt,
                net_amount=net_amt,
                refundable_amount=refundable_amt,
                events=[
                    PaymentEventResponse(
                        id=ev.id,
                        clinic_id=ev.clinic_id,
                        visit_id=ev.visit_id,
                        payment_id=ev.payment_id,
                        event_type=ev.event_type,
                        amount=_q2(ev.amount),
                        currency=ev.currency,
                        reason=ev.reason,
                        acted_by_user_id=ev.acted_by_user_id,
                        acted_by_name=users_map.get(ev.acted_by_user_id),
                        replacement_payment_id=ev.replacement_payment_id,
                        created_at=ev.created_at,
                    )
                    for ev in p_events
                ],
            )
        )
    return responses


def ensure_visit_service_void_allowed(
    db: Session,
    visit: Visit,
    line: VisitService,
) -> None:
    """
    Phase 2 <-> Phase 3 financial integrity guard.
    Assumes caller holds FOR UPDATE lock on `visit`.
    Rejects voiding a performed service line if the resulting active billed total
    for `line.currency` would fall below net collected payments for that currency.
    """
    balances = compute_currency_balances_for_visits(db, visit.clinic_id, [visit.id]).get(
        visit.id, []
    )
    balance_for_curr = next((b for b in balances if b.currency == line.currency.upper()), None)
    if not balance_for_curr:
        return

    remaining_billed = _q2(balance_for_curr.billed - _q2(line.total_price))
    if remaining_billed < balance_for_curr.net_paid:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot void service: remaining billed amount ({remaining_billed} {line.currency}) "
                f"would be less than net collected payments ({balance_for_curr.net_paid} {line.currency}). "
                "Please record a refund or payment correction first."
            ),
        )
