from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles
from app.api.visits import _get_clinic_patient_or_404, _get_staff_clinic_id
from app.models.payment import Payment, PaymentEvent, PaymentEventType
from app.models.user import User, UserRole
from app.models.visit import Visit
from app.schemas.payment import (
    PatientFinancialSummaryResponse,
    PaymentCorrectRequest,
    PaymentCorrectionResponse,
    PaymentCreate,
    PaymentEventResponse,
    PaymentRefundRequest,
    PaymentResponse,
    PaymentVoidRequest,
    VisitFinancialSummaryResponse,
)
from app.services.payment_service import (
    ZERO,
    aggregate_patient_balances,
    compute_currency_balances_for_visits,
    compute_payment_state,
    hydrate_payments,
    lock_clinic_visit_for_update,
)

payments_router = APIRouter(
    tags=["Payments"],
    dependencies=[Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN))],
)


def _get_clinic_payment_or_404(db: Session, clinic_id: int, payment_id: int) -> Payment:
    payment = db.scalar(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.clinic_id == clinic_id,
        )
    )
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found in this clinic",
        )
    return payment


@payments_router.post(
    "/api/visits/{visit_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_visit_payment(
    visit_id: int,
    payload: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> PaymentResponse:
    clinic_id = _get_staff_clinic_id(current_user)

    # Acquire PostgreSQL FOR UPDATE lock on the visit to serialize concurrent payments
    visit = lock_clinic_visit_for_update(db, clinic_id, visit_id)

    # Idempotency check (after lock to avoid concurrent double-insert race)
    if payload.idempotency_key:
        existing = db.scalar(
            select(Payment).where(
                Payment.clinic_id == clinic_id,
                Payment.idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            if (
                existing.visit_id == visit.id
                and Decimal(existing.amount).quantize(Decimal("0.01")) == payload.amount
                and existing.currency == payload.currency
                and existing.payment_method == payload.payment_method.value
            ):
                return hydrate_payments(db, [existing])[0]
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency key already used for a different payment",
            )

    balances = compute_currency_balances_for_visits(db, clinic_id, [visit.id]).get(visit.id, [])
    curr_balance = next((b for b in balances if b.currency == payload.currency), None)
    if curr_balance is None or curr_balance.billed <= ZERO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Visit has no billed charges in {payload.currency}",
        )
    if curr_balance.outstanding_debt <= ZERO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Visit is already fully paid in {payload.currency}",
        )
    if payload.amount > curr_balance.outstanding_debt:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Payment amount ({payload.amount} {payload.currency}) exceeds "
                f"outstanding debt ({curr_balance.outstanding_debt} {payload.currency})"
            ),
        )

    payment = Payment(
        clinic_id=clinic_id,
        visit_id=visit.id,
        amount=payload.amount,
        currency=payload.currency,
        payment_method=payload.payment_method.value,
        reference_number=payload.reference_number,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
        received_by_user_id=current_user.id,
        received_at=datetime.now(timezone.utc),
    )
    db.add(payment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_payments_clinic_idempotency_key" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate payment submission detected",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment constraint violation",
        )

    db.refresh(payment)
    return hydrate_payments(db, [payment])[0]


@payments_router.get(
    "/api/visits/{visit_id}/payments",
    response_model=list[PaymentResponse],
)
def list_visit_payments(
    visit_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> list[PaymentResponse]:
    clinic_id = _get_staff_clinic_id(current_user)
    visit = db.scalar(
        select(Visit).where(Visit.id == visit_id, Visit.clinic_id == clinic_id)
    )
    if not visit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Visit not found in this clinic",
        )
    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.visit_id == visit.id, Payment.clinic_id == clinic_id)
            .order_by(Payment.received_at.desc(), Payment.id.desc())
        ).all()
    )
    return hydrate_payments(db, payments)


@payments_router.get(
    "/api/visits/{visit_id}/financial-summary",
    response_model=VisitFinancialSummaryResponse,
)
def get_visit_financial_summary(
    visit_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> VisitFinancialSummaryResponse:
    clinic_id = _get_staff_clinic_id(current_user)
    visit = db.scalar(
        select(Visit).where(Visit.id == visit_id, Visit.clinic_id == clinic_id)
    )
    if not visit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Visit not found in this clinic",
        )
    balances = compute_currency_balances_for_visits(db, clinic_id, [visit.id]).get(visit.id, [])
    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.visit_id == visit.id, Payment.clinic_id == clinic_id)
            .order_by(Payment.received_at.desc(), Payment.id.desc())
        ).all()
    )
    return VisitFinancialSummaryResponse(
        visit_id=visit.id,
        clinic_id=clinic_id,
        balances=balances,
        payments=hydrate_payments(db, payments),
    )


@payments_router.get(
    "/api/patients/{patient_id}/financial-summary",
    response_model=PatientFinancialSummaryResponse,
)
def get_patient_financial_summary(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> PatientFinancialSummaryResponse:
    clinic_id = _get_staff_clinic_id(current_user)
    patient = _get_clinic_patient_or_404(
        db, clinic_id, patient_id, require_clinic_association=True
    )
    visit_ids = list(
        db.scalars(
            select(Visit.id).where(
                Visit.clinic_id == clinic_id,
                Visit.patient_id == patient.id,
            )
        ).all()
    )
    return PatientFinancialSummaryResponse(
        patient_id=patient.id,
        clinic_id=clinic_id,
        balances=aggregate_patient_balances(db, clinic_id, visit_ids),
    )


@payments_router.get(
    "/api/payments/{payment_id}",
    response_model=PaymentResponse,
)
def get_payment_detail(
    payment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> PaymentResponse:
    clinic_id = _get_staff_clinic_id(current_user)
    payment = _get_clinic_payment_or_404(db, clinic_id, payment_id)
    return hydrate_payments(db, [payment])[0]


@payments_router.get(
    "/api/payments/{payment_id}/events",
    response_model=list[PaymentEventResponse],
)
def list_payment_events(
    payment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> list[PaymentEventResponse]:
    clinic_id = _get_staff_clinic_id(current_user)
    payment = _get_clinic_payment_or_404(db, clinic_id, payment_id)
    return hydrate_payments(db, [payment])[0].events


@payments_router.post(
    "/api/payments/{payment_id}/void",
    response_model=PaymentResponse,
)
def void_payment(
    payment_id: int,
    payload: PaymentVoidRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> PaymentResponse:
    clinic_id = _get_staff_clinic_id(admin)
    payment = _get_clinic_payment_or_404(db, clinic_id, payment_id)
    lock_clinic_visit_for_update(db, clinic_id, payment.visit_id)

    events = list(
        db.scalars(
            select(PaymentEvent).where(PaymentEvent.payment_id == payment.id)
        ).all()
    )
    p_status, refunded_amt, _, _ = compute_payment_state(payment, events)
    if p_status in ("VOIDED", "CORRECTED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Payment is already {p_status.lower()}",
        )
    if refunded_amt > ZERO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot void a payment that already has refunds recorded",
        )

    ev = PaymentEvent(
        clinic_id=clinic_id,
        visit_id=payment.visit_id,
        payment_id=payment.id,
        event_type=PaymentEventType.VOID.value,
        amount=payment.amount,
        currency=payment.currency,
        reason=payload.reason,
        acted_by_user_id=admin.id,
        replacement_payment_id=None,
    )
    db.add(ev)
    db.commit()
    return hydrate_payments(db, [payment])[0]


@payments_router.post(
    "/api/payments/{payment_id}/refund",
    response_model=PaymentResponse,
)
def refund_payment(
    payment_id: int,
    payload: PaymentRefundRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> PaymentResponse:
    clinic_id = _get_staff_clinic_id(admin)
    payment = _get_clinic_payment_or_404(db, clinic_id, payment_id)
    lock_clinic_visit_for_update(db, clinic_id, payment.visit_id)

    events = list(
        db.scalars(
            select(PaymentEvent).where(PaymentEvent.payment_id == payment.id)
        ).all()
    )
    p_status, _, _, refundable_amt = compute_payment_state(payment, events)
    if p_status in ("VOIDED", "CORRECTED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot refund a payment that is {p_status.lower()}",
        )
    if refundable_amt <= ZERO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Payment has already been fully refunded",
        )
    if payload.amount > refundable_amt:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Refund amount ({payload.amount} {payment.currency}) exceeds "
                f"remaining refundable balance ({refundable_amt} {payment.currency})"
            ),
        )

    ev = PaymentEvent(
        clinic_id=clinic_id,
        visit_id=payment.visit_id,
        payment_id=payment.id,
        event_type=PaymentEventType.REFUND.value,
        amount=payload.amount,
        currency=payment.currency,
        reason=payload.reason,
        acted_by_user_id=admin.id,
        replacement_payment_id=None,
    )
    db.add(ev)
    db.commit()
    return hydrate_payments(db, [payment])[0]


@payments_router.post(
    "/api/payments/{payment_id}/correct",
    response_model=PaymentCorrectionResponse,
)
def correct_payment(
    payment_id: int,
    payload: PaymentCorrectRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> PaymentCorrectionResponse:
    clinic_id = _get_staff_clinic_id(admin)
    original = _get_clinic_payment_or_404(db, clinic_id, payment_id)
    visit = lock_clinic_visit_for_update(db, clinic_id, original.visit_id)

    events = list(
        db.scalars(
            select(PaymentEvent).where(PaymentEvent.payment_id == original.id)
        ).all()
    )
    p_status, refunded_amt, _, _ = compute_payment_state(original, events)
    if p_status in ("VOIDED", "CORRECTED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Payment is already {p_status.lower()}",
        )
    if refunded_amt > ZERO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot correct a payment that already has refunds recorded",
        )

    target_currency = payload.currency or original.currency
    balances = compute_currency_balances_for_visits(db, clinic_id, [visit.id]).get(visit.id, [])
    target_balance = next((b for b in balances if b.currency == target_currency), None)
    if target_balance is None or target_balance.billed <= ZERO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Visit has no billed charges in {target_currency}",
        )

    # Available balance after reversing the original payment
    available = target_balance.outstanding_debt
    if target_currency == original.currency:
        available = (available + Decimal(original.amount)).quantize(Decimal("0.01"))

    if payload.amount > available:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Corrected amount ({payload.amount} {target_currency}) exceeds "
                f"available balance ({available} {target_currency})"
            ),
        )

    replacement = Payment(
        clinic_id=clinic_id,
        visit_id=visit.id,
        amount=payload.amount,
        currency=target_currency,
        payment_method=payload.payment_method.value,
        reference_number=(
            payload.reference_number
            if payload.reference_number is not None
            else original.reference_number
        ),
        notes=payload.notes if payload.notes is not None else original.notes,
        idempotency_key=None,
        received_by_user_id=admin.id,
        received_at=datetime.now(timezone.utc),
    )
    db.add(replacement)
    db.flush()

    ev = PaymentEvent(
        clinic_id=clinic_id,
        visit_id=visit.id,
        payment_id=original.id,
        event_type=PaymentEventType.CORRECTION.value,
        amount=original.amount,
        currency=original.currency,
        reason=payload.reason,
        acted_by_user_id=admin.id,
        replacement_payment_id=replacement.id,
    )
    db.add(ev)
    db.commit()
    db.refresh(replacement)
    db.refresh(ev)

    hydrated = hydrate_payments(db, [original, replacement])
    orig_resp, repl_resp = hydrated[0], hydrated[1]
    ev_resp = next(e for e in orig_resp.events if e.id == ev.id)
    return PaymentCorrectionResponse(
        original_payment=orig_resp,
        replacement_payment=repl_resp,
        event=ev_resp,
    )
