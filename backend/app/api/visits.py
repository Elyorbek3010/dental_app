from datetime import date, datetime, timezone
from decimal import Decimal
import secrets
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_language, require_roles
from app.core.security import get_password_hash
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.queue import Queue
from app.models.queue_ticket import QueueTicket
from app.models.service import Service
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from app.models.visit import Visit, VisitService
from app.services.payment_service import (
    aggregate_patient_balances,
    compute_currency_balances_for_visits,
    ensure_visit_service_void_allowed,
    lock_clinic_visit_for_update,
)
from app.schemas.visit import (
    ClinicPatientCreate,
    ClinicPatientSummary,
    EligibleQueueTicketResponse,
    PatientCardResponse,
    VisitCreate,
    VisitDetailResponse,
    VisitListResponse,
    VisitServiceCreate,
    VisitServiceResponse,
    VisitServiceVoidRequest,
    VisitUpdate,
)

visits_router = APIRouter(
    prefix="/api/visits",
    tags=["Visits"],
    dependencies=[Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN))],
)

patients_router = APIRouter(
    prefix="/api/patients",
    tags=["Patients"],
    dependencies=[Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN))],
)


def _get_staff_clinic_id(user: User) -> int:
    if not user.clinic_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff user is not assigned to any clinic",
        )
    return user.clinic_id


def _clinic_today(db: Session, clinic_id: int) -> date:
    clinic = db.scalar(select(Clinic).where(Clinic.id == clinic_id))
    tz_name = (clinic.timezone if clinic and clinic.timezone else "Asia/Tashkent")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Tashkent")
    return datetime.now(timezone.utc).astimezone(tz).date()


def _has_clinic_patient_association(db: Session, clinic_id: int, patient_id: int) -> bool:
    """
    Returns True if the patient has at least one Visit or QueueTicket
    belonging to `clinic_id`.
    """
    has_visit = db.scalar(
        select(Visit.id).where(
            Visit.clinic_id == clinic_id,
            Visit.patient_id == patient_id,
        ).limit(1)
    )
    if has_visit is not None:
        return True

    has_ticket = db.scalar(
        select(QueueTicket.id)
        .join(Queue, QueueTicket.queue_id == Queue.id)
        .join(Doctor, Queue.doctor_id == Doctor.id)
        .where(
            Doctor.clinic_id == clinic_id,
            QueueTicket.patient_id == patient_id,
        )
        .limit(1)
    )
    return has_ticket is not None


def _get_clinic_patient_or_404(
    db: Session,
    clinic_id: int,
    patient_id: int,
    *,
    require_clinic_association: bool = False,
) -> User:
    """
    Resolves a PATIENT user accessible to `clinic_id`.
    - Rejects non-patient users (404).
    - Rejects any patient assigned to a different clinic (`patient.clinic_id != clinic_id`) (404).
    - For mobile self-registered patients (`patient.clinic_id IS NULL`):
      when `require_clinic_association=True` (e.g. Patient Card), requires at least one
      Visit or QueueTicket in `clinic_id`, preventing sequential ID enumeration across clinics.
    """
    patient = db.scalar(
        select(User).where(
            User.id == patient_id,
            User.role == UserRole.PATIENT,
        )
    )
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )
    if patient.clinic_id is not None and patient.clinic_id != clinic_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found in this clinic",
        )
    if (
        patient.clinic_id is None
        and require_clinic_association
        and not _has_clinic_patient_association(db, clinic_id, patient.id)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found in this clinic",
        )
    return patient


def _get_clinic_doctor_or_404(db: Session, clinic_id: int, doctor_id: int) -> Doctor:
    doctor = db.scalar(
        select(Doctor).where(
            Doctor.id == doctor_id,
            Doctor.clinic_id == clinic_id,
        )
    )
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found in this clinic",
        )
    return doctor


def _get_clinic_visit_or_404(db: Session, clinic_id: int, visit_id: int) -> Visit:
    visit = db.scalar(
        select(Visit).where(
            Visit.id == visit_id,
            Visit.clinic_id == clinic_id,
        )
    )
    if not visit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Visit not found in this clinic",
        )
    return visit


def _create_visit_service_snapshot(
    db: Session,
    *,
    visit: Visit,
    item: VisitServiceCreate,
) -> VisitService:
    """
    Validates that the catalog service belongs to the visit's clinic and department,
    is currently active, and copies an immutable snapshot of its name, unit_price,
    currency, and Decimal total_price.
    """
    service = db.scalar(
        select(Service).where(
            Service.id == item.service_id,
            Service.clinic_id == visit.clinic_id,
        )
    )
    if not service:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found in this clinic",
        )
    if service.specialization_id != visit.specialization_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Service does not belong to the visit doctor's department",
        )
    if not service.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive services cannot be added to a visit",
        )

    unit_price = Decimal(service.price).quantize(Decimal("0.01"))
    total_price = (unit_price * Decimal(item.quantity)).quantize(Decimal("0.01"))

    return VisitService(
        visit_id=visit.id,
        clinic_id=visit.clinic_id,
        specialization_id=visit.specialization_id,
        service_id=service.id,
        service_name=service.name,
        unit_price=unit_price,
        currency=service.currency,
        quantity=item.quantity,
        total_price=total_price,
        tooth_number=item.tooth_number,
    )


def _hydrate_visits(
    db: Session,
    visits: list[Visit],
    lang: str,
) -> list[VisitDetailResponse]:
    if not visits:
        return []

    visit_ids = [v.id for v in visits]
    patient_ids = {v.patient_id for v in visits}
    doctor_ids = {v.doctor_id for v in visits}
    spec_ids = {v.specialization_id for v in visits}
    ticket_ids = {v.queue_ticket_id for v in visits if v.queue_ticket_id is not None}

    patients_map = {
        u.id: u
        for u in db.scalars(select(User).where(User.id.in_(patient_ids))).all()
    }
    doctors_map = {
        d.id: d
        for d in db.scalars(select(Doctor).where(Doctor.id.in_(doctor_ids))).all()
    }
    specs_map = {
        s.id: s
        for s in db.scalars(
            select(Specialization).where(Specialization.id.in_(spec_ids))
        ).all()
    }
    tickets_map: dict[int, QueueTicket] = {}
    if ticket_ids:
        tickets_map = {
            t.id: t
            for t in db.scalars(
                select(QueueTicket).where(QueueTicket.id.in_(ticket_ids))
            ).all()
        }

    lines_by_visit: dict[int, list[VisitService]] = {vid: [] for vid in visit_ids}
    all_lines = db.scalars(
        select(VisitService)
        .where(VisitService.visit_id.in_(visit_ids))
        .order_by(VisitService.created_at.asc(), VisitService.id.asc())
    ).all()
    voided_by_ids = {line.voided_by_user_id for line in all_lines if line.voided_by_user_id is not None}
    voiders_map: dict[int, User] = {}
    if voided_by_ids:
        voiders_map = {
            u.id: u
            for u in db.scalars(select(User).where(User.id.in_(voided_by_ids))).all()
        }
    for line in all_lines:
        lines_by_visit.setdefault(line.visit_id, []).append(line)

    clinic_id_for_balances = visits[0].clinic_id
    balances_by_visit = compute_currency_balances_for_visits(
        db, clinic_id_for_balances, visit_ids
    )

    result: list[VisitDetailResponse] = []
    for v in visits:
        patient = patients_map.get(v.patient_id)
        doctor = doctors_map.get(v.doctor_id)
        spec = specs_map.get(v.specialization_id)
        ticket = tickets_map.get(v.queue_ticket_id) if v.queue_ticket_id else None
        lines = lines_by_visit.get(v.id, [])
        active_lines = [line for line in lines if not line.is_voided]

        services_total = sum(
            (Decimal(line.total_price) for line in active_lines),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))
        currency = active_lines[0].currency if active_lines else (lines[0].currency if lines else "UZS")

        serialized_lines = [
            _build_visit_service_response(
                line,
                voiders_map.get(line.voided_by_user_id).full_name
                if line.voided_by_user_id and line.voided_by_user_id in voiders_map
                else None,
            )
            for line in lines
        ]

        result.append(
            VisitDetailResponse(
                id=v.id,
                clinic_id=v.clinic_id,
                patient_id=v.patient_id,
                patient_name=patient.full_name if patient else f"Patient #{v.patient_id}",
                patient_phone=patient.phone if patient else None,
                doctor_id=v.doctor_id,
                doctor_name=doctor.full_name if doctor else f"Doctor #{v.doctor_id}",
                specialization_id=v.specialization_id,
                specialization_name=spec.get_localized_name(lang) if spec else None,
                queue_ticket_id=v.queue_ticket_id,
                ticket_number=ticket.ticket_number if ticket else None,
                visit_date=v.visit_date,
                diagnosis=v.diagnosis,
                notes=v.notes,
                created_by_user_id=v.created_by_user_id,
                created_at=v.created_at,
                updated_at=v.updated_at,
                services=serialized_lines,
                services_count=len(active_lines),
                services_total=services_total,
                currency=currency,
                financial_balances=balances_by_visit.get(v.id, []),
            )
        )
    return result


def _build_visit_service_response(
    line: VisitService,
    voided_by_name: str | None = None,
) -> VisitServiceResponse:
    return VisitServiceResponse(
        id=line.id,
        visit_id=line.visit_id,
        clinic_id=line.clinic_id,
        specialization_id=line.specialization_id,
        service_id=line.service_id,
        service_name=line.service_name,
        unit_price=line.unit_price,
        currency=line.currency,
        quantity=line.quantity,
        total_price=line.total_price,
        tooth_number=line.tooth_number,
        created_at=line.created_at,
        is_voided=line.is_voided,
        voided_at=line.voided_at,
        voided_by_user_id=line.voided_by_user_id,
        voided_by_name=voided_by_name,
        void_reason=line.void_reason,
    )


def _ensure_void_allowed_for_visit(
    db: Session,
    visit: Visit,
    line: VisitService,
) -> None:
    """
    Phase 2 <-> Phase 3 financial integrity guard:
    Ensures voiding `line` does not reduce `visit`'s active billed total
    below net collected payments for `line.currency`.
    """
    ensure_visit_service_void_allowed(db, visit, line)


# =========================================================================
# Visits Endpoints (/api/visits)
# =========================================================================


@visits_router.get("/eligible-tickets", response_model=list[EligibleQueueTicketResponse])
def list_eligible_queue_tickets(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> list[EligibleQueueTicketResponse]:
    """
    Lists recent clinic queue tickets that have a linked patient account and do not
    yet have a Visit attached, for quick queue-linked visit creation.
    """
    clinic_id = _get_staff_clinic_id(current_user)

    visit_exists = exists().where(Visit.queue_ticket_id == QueueTicket.id)
    rows = db.execute(
        select(QueueTicket, Queue, Doctor, Specialization, User)
        .join(Queue, QueueTicket.queue_id == Queue.id)
        .join(Doctor, Queue.doctor_id == Doctor.id)
        .join(Specialization, Doctor.specialization_id == Specialization.id)
        .join(User, QueueTicket.patient_id == User.id)
        .where(
            Doctor.clinic_id == clinic_id,
            Specialization.clinic_id == clinic_id,
            QueueTicket.patient_id.is_not(None),
            ~visit_exists,
        )
        .order_by(QueueTicket.created_at.desc(), QueueTicket.id.desc())
        .limit(limit)
    ).all()

    return [
        EligibleQueueTicketResponse(
            ticket_id=ticket.id,
            ticket_number=ticket.ticket_number,
            status=ticket.status.value,
            queue_date=queue.queue_date,
            doctor_id=doctor.id,
            doctor_name=doctor.full_name,
            specialization_id=spec.id,
            specialization_name=spec.get_localized_name(lang),
            patient_id=patient.id,
            patient_name=patient.full_name,
            patient_phone=patient.phone,
        )
        for ticket, queue, doctor, spec, patient in rows
    ]


@visits_router.post(
    "",
    response_model=VisitDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_visit(
    payload: VisitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> VisitDetailResponse:
    clinic_id = _get_staff_clinic_id(current_user)
    patient = _get_clinic_patient_or_404(db, clinic_id, payload.patient_id)
    doctor = _get_clinic_doctor_or_404(db, clinic_id, payload.doctor_id)

    if payload.queue_ticket_id is not None:
        ticket_row = db.execute(
            select(QueueTicket, Queue, Doctor)
            .join(Queue, QueueTicket.queue_id == Queue.id)
            .join(Doctor, Queue.doctor_id == Doctor.id)
            .where(
                QueueTicket.id == payload.queue_ticket_id,
                Doctor.clinic_id == clinic_id,
            )
        ).first()
        if not ticket_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Queue ticket not found in this clinic",
            )
        ticket, queue, _ticket_doctor = ticket_row
        if ticket.patient_id is None or ticket.patient_id != patient.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Queue ticket does not belong to the selected patient",
            )
        if queue.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Queue ticket does not belong to the selected doctor",
            )
        existing_visit = db.scalar(
            select(Visit.id).where(Visit.queue_ticket_id == ticket.id)
        )
        if existing_visit is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A visit already exists for this queue ticket",
            )

    visit_date = payload.visit_date or _clinic_today(db, clinic_id)
    visit = Visit(
        clinic_id=clinic_id,
        patient_id=patient.id,
        doctor_id=doctor.id,
        specialization_id=doctor.specialization_id,
        queue_ticket_id=payload.queue_ticket_id,
        visit_date=visit_date,
        diagnosis=payload.diagnosis,
        notes=payload.notes,
        created_by_user_id=current_user.id,
    )
    db.add(visit)

    try:
        db.flush()
        for item in payload.services:
            line = _create_visit_service_snapshot(db, visit=visit, item=item)
            db.add(line)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_visits_queue_ticket_id" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A visit already exists for this queue ticket",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid visit relationship or constraint violation",
        )

    db.refresh(visit)
    return _hydrate_visits(db, [visit], lang)[0]


@visits_router.get("", response_model=VisitListResponse)
def list_visits(
    patient_id: int | None = Query(default=None, gt=0),
    doctor_id: int | None = Query(default=None, gt=0),
    specialization_id: int | None = Query(default=None, gt=0),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> VisitListResponse:
    clinic_id = _get_staff_clinic_id(current_user)

    base_stmt = select(Visit).where(Visit.clinic_id == clinic_id)
    if patient_id is not None:
        base_stmt = base_stmt.where(Visit.patient_id == patient_id)
    if doctor_id is not None:
        base_stmt = base_stmt.where(Visit.doctor_id == doctor_id)
    if specialization_id is not None:
        base_stmt = base_stmt.where(Visit.specialization_id == specialization_id)
    if date_from is not None:
        base_stmt = base_stmt.where(Visit.visit_date >= date_from)
    if date_to is not None:
        base_stmt = base_stmt.where(Visit.visit_date <= date_to)
    if q and q.strip():
        term = f"%{q.strip()}%"
        base_stmt = base_stmt.join(User, Visit.patient_id == User.id).where(
            or_(
                User.full_name.ilike(term),
                User.phone.ilike(term),
                Visit.diagnosis.ilike(term),
            )
        )

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    visits = list(
        db.scalars(
            base_stmt.order_by(Visit.visit_date.desc(), Visit.created_at.desc(), Visit.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )

    return VisitListResponse(
        items=_hydrate_visits(db, visits, lang),
        total=total,
        limit=limit,
        offset=offset,
    )


@visits_router.get("/{visit_id}", response_model=VisitDetailResponse)
def get_visit_detail(
    visit_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> VisitDetailResponse:
    clinic_id = _get_staff_clinic_id(current_user)
    visit = _get_clinic_visit_or_404(db, clinic_id, visit_id)
    return _hydrate_visits(db, [visit], lang)[0]


@visits_router.patch("/{visit_id}", response_model=VisitDetailResponse)
def update_visit(
    visit_id: int,
    payload: VisitUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> VisitDetailResponse:
    clinic_id = _get_staff_clinic_id(current_user)
    visit = _get_clinic_visit_or_404(db, clinic_id, visit_id)

    if payload.visit_date is not None:
        visit.visit_date = payload.visit_date
    if "diagnosis" in payload.model_fields_set:
        visit.diagnosis = payload.diagnosis
    if "notes" in payload.model_fields_set:
        visit.notes = payload.notes

    db.commit()
    db.refresh(visit)
    return _hydrate_visits(db, [visit], lang)[0]


@visits_router.get("/{visit_id}/services", response_model=list[VisitServiceResponse])
def list_visit_services(
    visit_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> list[VisitServiceResponse]:
    clinic_id = _get_staff_clinic_id(current_user)
    visit = _get_clinic_visit_or_404(db, clinic_id, visit_id)
    lines = list(
        db.scalars(
            select(VisitService)
            .where(
                VisitService.visit_id == visit.id,
                VisitService.clinic_id == clinic_id,
            )
            .order_by(VisitService.created_at.asc(), VisitService.id.asc())
        ).all()
    )
    voided_by_ids = {line.voided_by_user_id for line in lines if line.voided_by_user_id is not None}
    voiders_map: dict[int, User] = {}
    if voided_by_ids:
        voiders_map = {
            u.id: u
            for u in db.scalars(select(User).where(User.id.in_(voided_by_ids))).all()
        }
    return [
        _build_visit_service_response(
            line,
            voiders_map[line.voided_by_user_id].full_name
            if line.voided_by_user_id and line.voided_by_user_id in voiders_map
            else None,
        )
        for line in lines
    ]


@visits_router.post(
    "/{visit_id}/services",
    response_model=VisitServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_visit_service(
    visit_id: int,
    payload: VisitServiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> VisitServiceResponse:
    clinic_id = _get_staff_clinic_id(current_user)
    visit = _get_clinic_visit_or_404(db, clinic_id, visit_id)
    line = _create_visit_service_snapshot(db, visit=visit, item=payload)
    db.add(line)
    db.commit()
    db.refresh(line)
    return _build_visit_service_response(line)


@visits_router.patch(
    "/{visit_id}/services/{line_id}/void",
    response_model=VisitServiceResponse,
)
def void_visit_service(
    visit_id: int,
    line_id: int,
    payload: VisitServiceVoidRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> VisitServiceResponse:
    """
    Audited soft-void of a performed service line.
    Never physically deletes the record and never alters its historical snapshot
    (service_name, unit_price, currency, quantity, total_price).
    """
    clinic_id = _get_staff_clinic_id(current_user)
    visit = lock_clinic_visit_for_update(db, clinic_id, visit_id)
    line = db.scalar(
        select(VisitService).where(
            VisitService.id == line_id,
            VisitService.visit_id == visit.id,
            VisitService.clinic_id == clinic_id,
        )
    )
    if not line:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Performed service line not found",
        )
    if line.is_voided:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Performed service line is already voided",
        )

    _ensure_void_allowed_for_visit(db, visit, line)

    line.is_voided = True
    line.voided_at = datetime.now(timezone.utc)
    line.voided_by_user_id = current_user.id
    line.void_reason = payload.reason

    db.commit()
    db.refresh(line)
    return _build_visit_service_response(line, voided_by_name=current_user.full_name)


# =========================================================================
# Patients & Patient Card Endpoints (/api/patients)
# =========================================================================


@patients_router.get("", response_model=list[ClinicPatientSummary])
def list_clinic_patients(
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> list[ClinicPatientSummary]:
    """
    Lists patients belonging to the staff member's clinic, or mobile self-registered
    patients (`clinic_id IS NULL`) who have a queue ticket or visit in this clinic.
    Never exposes patients belonging to another clinic.
    """
    clinic_id = _get_staff_clinic_id(current_user)

    has_clinic_visit = exists().where(
        Visit.patient_id == User.id,
        Visit.clinic_id == clinic_id,
    )
    has_clinic_ticket = exists().where(
        QueueTicket.patient_id == User.id,
        QueueTicket.queue_id == Queue.id,
        Queue.doctor_id == Doctor.id,
        Doctor.clinic_id == clinic_id,
    )

    stmt = select(User).where(
        User.role == UserRole.PATIENT,
        or_(
            User.clinic_id == clinic_id,
            (User.clinic_id.is_(None) & (has_clinic_visit | has_clinic_ticket)),
        ),
    )

    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(term), User.phone.ilike(term)))

    patients = list(
        db.scalars(
            stmt.order_by(func.lower(User.full_name).asc(), User.id.asc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    if not patients:
        return []

    patient_ids = [p.id for p in patients]
    stats_rows = db.execute(
        select(
            Visit.patient_id,
            func.count(Visit.id).label("visit_count"),
            func.max(Visit.visit_date).label("last_visit_date"),
        )
        .where(
            Visit.clinic_id == clinic_id,
            Visit.patient_id.in_(patient_ids),
        )
        .group_by(Visit.patient_id)
    ).all()
    stats_map = {row.patient_id: (row.visit_count, row.last_visit_date) for row in stats_rows}

    return [
        ClinicPatientSummary(
            id=p.id,
            full_name=p.full_name,
            phone=p.phone,
            created_at=p.created_at,
            visit_count=stats_map.get(p.id, (0, None))[0],
            last_visit_date=stats_map.get(p.id, (0, None))[1],
        )
        for p in patients
    ]


@patients_router.post(
    "",
    response_model=ClinicPatientSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_clinic_patient(
    payload: ClinicPatientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
) -> ClinicPatientSummary:
    """Creates a clinic-scoped patient record for direct visits without requiring mobile registration."""
    clinic_id = _get_staff_clinic_id(current_user)
    existing = db.scalar(select(User).where(User.phone == payload.phone))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number already registered",
        )

    patient = User(
        clinic_id=clinic_id,
        full_name=payload.full_name,
        phone=payload.phone,
        hashed_password=get_password_hash(secrets.token_urlsafe(24)),
        role=UserRole.PATIENT,
        is_active=True,
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)

    return ClinicPatientSummary(
        id=patient.id,
        full_name=patient.full_name,
        phone=patient.phone,
        created_at=patient.created_at,
        visit_count=0,
        last_visit_date=None,
    )


@patients_router.get("/{patient_id}/card", response_model=PatientCardResponse)
def get_patient_card(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> PatientCardResponse:
    """
    Returns the clinic-isolated Patient Card and chronological visit history
    (newest first) with historical performed service snapshots.
    """
    clinic_id = _get_staff_clinic_id(current_user)
    patient = _get_clinic_patient_or_404(
        db,
        clinic_id,
        patient_id,
        require_clinic_association=True,
    )

    visits = list(
        db.scalars(
            select(Visit)
            .where(
                Visit.clinic_id == clinic_id,
                Visit.patient_id == patient.id,
            )
            .order_by(Visit.visit_date.desc(), Visit.created_at.desc(), Visit.id.desc())
        ).all()
    )
    hydrated = _hydrate_visits(db, visits, lang)
    last_visit_date = visits[0].visit_date if visits else None

    return PatientCardResponse(
        patient=ClinicPatientSummary(
            id=patient.id,
            full_name=patient.full_name,
            phone=patient.phone,
            created_at=patient.created_at,
            visit_count=len(hydrated),
            last_visit_date=last_visit_date,
        ),
        total_visits=len(hydrated),
        financial_balances=aggregate_patient_balances(
            db, clinic_id, [v.id for v in visits]
        ),
        visits=hydrated,
    )


def ensure_visit_for_completed_ticket(
    db: Session,
    *,
    queue: Queue,
    doctor: Doctor,
    ticket: QueueTicket,
    actor_user_id: int,
) -> Visit | None:
    """
    Idempotently ensures a V2 Visit exists for a completed queue ticket.
    - Safely skips walk-in tickets where `ticket.patient_id is None`.
    - Reuses an existing Visit if one is already linked to `ticket.id`.
    - Validates clinic/patient/doctor consistency using existing multi-clinic rules.
    - Creates the Visit with zero performed services and zero payments.
    Runs inside the caller's transaction so ticket completion and Visit creation
    commit or roll back atomically.
    """
    if ticket.patient_id is None:
        return None

    if doctor.clinic_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor is not assigned to a clinic",
        )

    patient = _get_clinic_patient_or_404(db, doctor.clinic_id, ticket.patient_id)

    existing_visit = db.scalar(
        select(Visit).where(Visit.queue_ticket_id == ticket.id)
    )
    if existing_visit is not None:
        if (
            existing_visit.clinic_id != doctor.clinic_id
            or existing_visit.patient_id != patient.id
            or existing_visit.doctor_id != doctor.id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Existing visit for this queue ticket does not match ticket clinic/patient/doctor",
            )
        return existing_visit

    visit_date = _clinic_today(db, doctor.clinic_id)
    visit = Visit(
        clinic_id=doctor.clinic_id,
        patient_id=patient.id,
        doctor_id=doctor.id,
        specialization_id=doctor.specialization_id,
        queue_ticket_id=ticket.id,
        visit_date=visit_date,
        diagnosis=None,
        notes=None,
        created_by_user_id=actor_user_id,
    )
    db.add(visit)
    db.flush()
    return visit
