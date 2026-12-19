from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_language, require_roles
from app.api.services import build_service_response
from app.core.security import get_password_hash
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.queue import Queue
from app.models.queue_ticket import QueueTicket, TicketStatus
from app.models.service import Service
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from app.schemas.service import ServiceCreate, ServiceResponse, ServiceUpdate
from app.schemas.admin import (
    AdminAnalyticsOverview,
    AdminClinicResponse,
    AdminClinicUpdate,
    AdminDoctorCreate,
    AdminDoctorPerformanceResponse,
    AdminDoctorResponse,
    AdminDoctorUpdate,
    AdminReceptionistCreate,
    AdminReceptionistResponse,
    AdminReceptionistUpdate,
    AdminSpecializationCreate,
    AdminSpecializationResponse,
    AdminSpecializationUpdate,
    DoctorQueueSummary,
)
from app.services.shift_reporting import (
    ReportingPeriod,
    compute_doctor_performance_and_history,
    render_performance_csv,
)
from app.services.shift_service import ACTIVE_SHIFT_STATUSES, validate_timezone_name

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


def _get_admin_clinic_id(admin: User) -> int:
    if not admin.clinic_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin is not assigned to any clinic",
        )
    return admin.clinic_id


# =========================================================================
# Clinic Information
# =========================================================================

@router.get("/clinic", response_model=AdminClinicResponse)
def get_clinic_info(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> Clinic:
    clinic_id = _get_admin_clinic_id(admin)
    clinic = db.scalar(select(Clinic).where(Clinic.id == clinic_id))
    if not clinic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clinic not found",
        )
    return clinic


@router.patch("/clinic", response_model=AdminClinicResponse)
def update_clinic_info(
    payload: AdminClinicUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> Clinic:
    clinic_id = _get_admin_clinic_id(admin)
    clinic = db.scalar(select(Clinic).where(Clinic.id == clinic_id))
    if not clinic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clinic not found",
        )

    if payload.name is not None:
        stripped_name = payload.name.strip()
        if not stripped_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Clinic name cannot be blank",
            )
        clinic.name = stripped_name

    if payload.smart_call_timeout_seconds is not None:
        clinic.smart_call_timeout_seconds = payload.smart_call_timeout_seconds

    if payload.timezone is not None:
        try:
            clinic.timezone = validate_timezone_name(payload.timezone)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            )

    db.commit()
    db.refresh(clinic)
    return clinic


# =========================================================================
# Specializations Management
# =========================================================================

@router.get("/specializations", response_model=list[AdminSpecializationResponse])
def list_specializations(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[Specialization]:
    clinic_id = _get_admin_clinic_id(admin)
    specs = db.scalars(
        select(Specialization)
        .where(Specialization.clinic_id == clinic_id)
        .order_by(Specialization.name_uz.asc())
    ).all()
    return list(specs)


@router.post("/specializations", response_model=AdminSpecializationResponse, status_code=status.HTTP_201_CREATED)
def create_specialization(
    payload: AdminSpecializationCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> Specialization:
    clinic_id = _get_admin_clinic_id(admin)
    name_uz = payload.name_uz.strip()
    if not name_uz:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="name_uz cannot be empty",
        )

    spec = Specialization(
        clinic_id=clinic_id,
        name_uz=name_uz,
        name_ru=payload.name_ru.strip() if payload.name_ru else None,
        name_en=payload.name_en.strip() if payload.name_en else None,
        is_active=True,
    )
    db.add(spec)
    db.commit()
    db.refresh(spec)
    return spec


@router.patch("/specializations/{specialization_id}", response_model=AdminSpecializationResponse)
def update_specialization(
    specialization_id: int,
    payload: AdminSpecializationUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> Specialization:
    clinic_id = _get_admin_clinic_id(admin)
    spec = db.scalar(
        select(Specialization).where(
            Specialization.id == specialization_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialization not found",
        )

    if payload.name_uz is not None:
        trimmed = payload.name_uz.strip()
        if not trimmed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="name_uz cannot be empty",
            )
        spec.name_uz = trimmed

    if payload.name_ru is not None:
        spec.name_ru = payload.name_ru.strip() if payload.name_ru.strip() else None

    if payload.name_en is not None:
        spec.name_en = payload.name_en.strip() if payload.name_en.strip() else None

    if payload.is_active is not None:
        spec.is_active = payload.is_active

    db.commit()
    db.refresh(spec)
    return spec


# =========================================================================
# Doctors Management
# =========================================================================

@router.get("/doctors", response_model=list[AdminDoctorResponse])
def list_doctors(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[AdminDoctorResponse]:
    clinic_id = _get_admin_clinic_id(admin)
    results = db.execute(
        select(Doctor, Specialization)
        .outerjoin(Specialization, Doctor.specialization_id == Specialization.id)
        .where(Doctor.clinic_id == clinic_id)
        .order_by(Doctor.full_name.asc())
    ).all()

    doctor_list: list[AdminDoctorResponse] = []
    for doc, spec in results:
        doctor_list.append(
            AdminDoctorResponse(
                id=doc.id,
                clinic_id=doc.clinic_id,
                specialization_id=doc.specialization_id,
                full_name=doc.full_name,
                room_number=doc.room_number,
                is_active=doc.is_active,
                specialization_name_uz=spec.name_uz if spec else None,
                specialization_name_ru=spec.name_ru if spec else None,
                specialization_name_en=spec.name_en if spec else None,
            )
        )
    return doctor_list


@router.post("/doctors", response_model=AdminDoctorResponse, status_code=status.HTTP_201_CREATED)
def create_doctor(
    payload: AdminDoctorCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> AdminDoctorResponse:
    clinic_id = _get_admin_clinic_id(admin)
    spec = db.scalar(
        select(Specialization).where(
            Specialization.id == payload.specialization_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Specialization not found in this clinic",
        )

    full_name = payload.full_name.strip()
    if not full_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="full_name cannot be empty",
        )

    doctor = Doctor(
        clinic_id=clinic_id,
        specialization_id=payload.specialization_id,
        full_name=full_name,
        room_number=payload.room_number.strip() if payload.room_number else None,
        is_active=payload.is_active,
    )
    db.add(doctor)
    db.commit()
    db.refresh(doctor)

    return AdminDoctorResponse(
        id=doctor.id,
        clinic_id=doctor.clinic_id,
        specialization_id=doctor.specialization_id,
        full_name=doctor.full_name,
        room_number=doctor.room_number,
        is_active=doctor.is_active,
        specialization_name_uz=spec.name_uz,
        specialization_name_ru=spec.name_ru,
        specialization_name_en=spec.name_en,
    )


@router.patch("/doctors/{doctor_id}", response_model=AdminDoctorResponse)
def update_doctor(
    doctor_id: int,
    payload: AdminDoctorUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> AdminDoctorResponse:
    clinic_id = _get_admin_clinic_id(admin)
    doctor = db.scalar(
        select(Doctor).where(
            Doctor.id == doctor_id,
            Doctor.clinic_id == clinic_id,
        )
    )
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found",
        )

    if payload.specialization_id is not None:
        spec = db.scalar(
            select(Specialization).where(
                Specialization.id == payload.specialization_id,
                Specialization.clinic_id == clinic_id,
            )
        )
        if not spec:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specialization not found in this clinic",
            )
        doctor.specialization_id = payload.specialization_id

    if payload.full_name is not None:
        trimmed = payload.full_name.strip()
        if not trimmed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="full_name cannot be empty",
            )
        doctor.full_name = trimmed

    if payload.room_number is not None:
        doctor.room_number = payload.room_number.strip() if payload.room_number.strip() else None

    if payload.is_active is not None:
        doctor.is_active = payload.is_active

    db.commit()
    db.refresh(doctor)

    spec = db.scalar(select(Specialization).where(Specialization.id == doctor.specialization_id))

    return AdminDoctorResponse(
        id=doctor.id,
        clinic_id=doctor.clinic_id,
        specialization_id=doctor.specialization_id,
        full_name=doctor.full_name,
        room_number=doctor.room_number,
        is_active=doctor.is_active,
        specialization_name_uz=spec.name_uz if spec else None,
        specialization_name_ru=spec.name_ru if spec else None,
        specialization_name_en=spec.name_en if spec else None,
    )


# =========================================================================
# Receptionists Management
# =========================================================================

@router.get("/receptionists", response_model=list[AdminReceptionistResponse])
def list_receptionists(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[User]:
    clinic_id = _get_admin_clinic_id(admin)
    users = db.scalars(
        select(User)
        .where(
            User.clinic_id == clinic_id,
            User.role == UserRole.RECEPTIONIST,
        )
        .order_by(User.full_name.asc())
    ).all()
    return list(users)


@router.post("/receptionists", response_model=AdminReceptionistResponse, status_code=status.HTTP_201_CREATED)
def create_receptionist(
    payload: AdminReceptionistCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> User:
    clinic_id = _get_admin_clinic_id(admin)
    phone = payload.phone.strip()
    full_name = payload.full_name.strip()
    password = payload.password.strip()

    if not phone or not full_name or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Required fields cannot be empty",
        )

    # Check unique phone
    existing_user = db.scalar(select(User).where(User.phone == phone))
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number is already registered",
        )

    user = User(
        clinic_id=clinic_id,
        full_name=full_name,
        phone=phone,
        hashed_password=get_password_hash(password),
        role=UserRole.RECEPTIONIST,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.patch("/receptionists/{user_id}", response_model=AdminReceptionistResponse)
def update_receptionist(
    user_id: int,
    payload: AdminReceptionistUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> User:
    clinic_id = _get_admin_clinic_id(admin)
    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.clinic_id == clinic_id,
            User.role == UserRole.RECEPTIONIST,
        )
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Receptionist not found",
        )

    if payload.phone is not None:
        trimmed_phone = payload.phone.strip()
        if not trimmed_phone:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Phone cannot be empty",
            )
        if trimmed_phone != user.phone:
            conflict = db.scalar(select(User).where(User.phone == trimmed_phone))
            if conflict:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Phone number is already registered",
                )
            user.phone = trimmed_phone

    if payload.full_name is not None:
        trimmed_name = payload.full_name.strip()
        if not trimmed_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Full name cannot be empty",
            )
        user.full_name = trimmed_name

    if payload.password is not None and payload.password.strip():
        user.hashed_password = get_password_hash(payload.password.strip())

    if payload.is_active is not None:
        user.is_active = payload.is_active

    db.commit()
    db.refresh(user)
    return user


# =========================================================================
# Analytics / Overview
# =========================================================================

@router.get("/analytics/overview", response_model=AdminAnalyticsOverview)
def get_analytics_overview(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> AdminAnalyticsOverview:
    clinic_id = _get_admin_clinic_id(admin)
    today = date.today()

    # Active and total counts
    total_doctors = db.scalar(
        select(func.count(Doctor.id)).where(Doctor.clinic_id == clinic_id)
    ) or 0

    active_doctors = db.scalar(
        select(func.count(Doctor.id)).where(
            Doctor.clinic_id == clinic_id,
            Doctor.is_active == True,
        )
    ) or 0

    active_specs = db.scalar(
        select(func.count(Specialization.id)).where(
            Specialization.clinic_id == clinic_id,
            Specialization.is_active == True,
        )
    ) or 0

    active_receptionists = db.scalar(
        select(func.count(User.id)).where(
            User.clinic_id == clinic_id,
            User.role == UserRole.RECEPTIONIST,
            User.is_active == True,
        )
    ) or 0

    # Active shifts in this clinic (supports overnight shifts)
    today_queues = db.scalars(
        select(Queue)
        .join(Doctor, Queue.doctor_id == Doctor.id)
        .where(
            Doctor.clinic_id == clinic_id,
            Queue.is_active == True,
            Queue.shift_status.in_(ACTIVE_SHIFT_STATUSES),
        )
    ).all()
    today_opened_queues = len(today_queues)
    queue_ids = [q.id for q in today_queues]

    # Tickets breakdown today
    if queue_ids:
        ticket_counts = db.execute(
            select(QueueTicket.status, func.count(QueueTicket.id))
            .where(QueueTicket.queue_id.in_(queue_ids))
            .group_by(QueueTicket.status)
        ).all()
        status_map = {row[0]: row[1] for row in ticket_counts}
    else:
        status_map = {}

    waiting_count = status_map.get(TicketStatus.WAITING, 0)
    called_count = status_map.get(TicketStatus.CALLED, 0)
    serving_count = status_map.get(TicketStatus.SERVING, 0)
    completed_count = status_map.get(TicketStatus.COMPLETED, 0)
    skipped_count = status_map.get(TicketStatus.SKIPPED, 0)
    cancelled_count = status_map.get(TicketStatus.CANCELLED, 0)
    total_tickets = sum(status_map.values())

    # Doctors active shift summaries
    doctors_query = db.execute(
        select(Doctor, Specialization, Queue)
        .outerjoin(Specialization, Doctor.specialization_id == Specialization.id)
        .outerjoin(
            Queue,
            (Queue.doctor_id == Doctor.id)
            & (Queue.is_active == True)
            & (Queue.shift_status.in_(ACTIVE_SHIFT_STATUSES)),
        )
        .where(Doctor.clinic_id == clinic_id)
        .order_by(Doctor.full_name.asc())
    ).all()

    doctor_summaries: list[DoctorQueueSummary] = []
    for doc, spec, q in doctors_query:
        if q:
            # count tickets for this queue
            doc_tickets = db.execute(
                select(QueueTicket.status, func.count(QueueTicket.id))
                .where(QueueTicket.queue_id == q.id)
                .group_by(QueueTicket.status)
            ).all()
            d_map = {r[0]: r[1] for r in doc_tickets}
            d_total = sum(d_map.values())
            d_wait = d_map.get(TicketStatus.WAITING, 0)
            d_serv = d_map.get(TicketStatus.SERVING, 0)
            d_comp = d_map.get(TicketStatus.COMPLETED, 0)
        else:
            d_total = 0
            d_wait = 0
            d_serv = 0
            d_comp = 0

        doctor_summaries.append(
            DoctorQueueSummary(
                doctor_id=doc.id,
                doctor_name=doc.full_name,
                room_number=doc.room_number,
                specialization_name=spec.name_uz if spec else "-",
                has_queue_today=q is not None,
                queue_is_active=q.is_active if q else False,
                total_tickets=d_total,
                waiting_tickets=d_wait,
                serving_tickets=d_serv,
                completed_tickets=d_comp,
            )
        )

    return AdminAnalyticsOverview(
        active_doctors_count=active_doctors,
        total_doctors_count=total_doctors,
        active_specializations_count=active_specs,
        active_receptionists_count=active_receptionists,
        today_opened_queues_count=today_opened_queues,
        today_tickets_total=total_tickets,
        today_tickets_waiting=waiting_count,
        today_tickets_called=called_count,
        today_tickets_serving=serving_count,
        today_tickets_completed=completed_count,
        today_tickets_skipped=skipped_count,
        today_tickets_cancelled=cancelled_count,
        doctors_today=doctor_summaries,
    )


@router.get("/doctors/performance", response_model=AdminDoctorPerformanceResponse)
def get_doctor_performance_history(
    doctor_id: int | None = Query(default=None),
    specialization_id: int | None = Query(default=None),
    period: ReportingPeriod = Query(default="today"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> AdminDoctorPerformanceResponse:
    clinic_id = _get_admin_clinic_id(admin)
    clinic = db.scalar(select(Clinic).where(Clinic.id == clinic_id))
    if not clinic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clinic not found",
        )
    return compute_doctor_performance_and_history(
        db,
        clinic,
        doctor_id=doctor_id,
        specialization_id=specialization_id,
        period=period,
        date_from=date_from,
        date_to=date_to,
        lang=lang,
    )


@router.get("/doctors/performance/export")
def export_doctor_performance_csv(
    doctor_id: int | None = Query(default=None),
    specialization_id: int | None = Query(default=None),
    period: ReportingPeriod = Query(default="today"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> Response:
    clinic_id = _get_admin_clinic_id(admin)
    clinic = db.scalar(select(Clinic).where(Clinic.id == clinic_id))
    if not clinic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clinic not found",
        )
    report = compute_doctor_performance_and_history(
        db,
        clinic,
        doctor_id=doctor_id,
        specialization_id=specialization_id,
        period=period,
        date_from=date_from,
        date_to=date_to,
        lang=lang,
    )
    csv_text = render_performance_csv(report)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="doctor-performance-history.csv"',
            "Cache-Control": "no-store",
        },
    )


# =========================================================================
# Services & Pricing Catalog Management (v2 Module 1)
# =========================================================================

def _get_clinic_specialization_or_404(
    db: Session,
    clinic_id: int,
    specialization_id: int,
) -> Specialization:
    spec = db.scalar(
        select(Specialization).where(
            Specialization.id == specialization_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialization not found in this clinic",
        )
    return spec


def _get_clinic_service_or_404(
    db: Session,
    clinic_id: int,
    service_id: int,
) -> Service:
    service = db.scalar(
        select(Service).where(
            Service.id == service_id,
            Service.clinic_id == clinic_id,
        )
    )
    if not service:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found in this clinic",
        )
    return service


def _ensure_unique_service_name(
    db: Session,
    clinic_id: int,
    specialization_id: int,
    name: str,
    *,
    exclude_service_id: int | None = None,
) -> None:
    stmt = select(Service.id).where(
        Service.clinic_id == clinic_id,
        Service.specialization_id == specialization_id,
        func.lower(func.btrim(Service.name)) == name.strip().lower(),
    )
    if exclude_service_id is not None:
        stmt = stmt.where(Service.id != exclude_service_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with this name already exists in this department",
        )


@router.get("/services", response_model=list[ServiceResponse])
def list_admin_services(
    specialization_id: int | None = Query(default=None, gt=0),
    is_active: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> list[ServiceResponse]:
    clinic_id = _get_admin_clinic_id(admin)

    if specialization_id is not None:
        _get_clinic_specialization_or_404(db, clinic_id, specialization_id)

    stmt = (
        select(Service, Specialization)
        .join(Specialization, Service.specialization_id == Specialization.id)
        .where(
            Service.clinic_id == clinic_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    if specialization_id is not None:
        stmt = stmt.where(Service.specialization_id == specialization_id)
    if is_active is not None:
        stmt = stmt.where(Service.is_active == is_active)
    if q and q.strip():
        stmt = stmt.where(Service.name.ilike(f"%{q.strip()}%"))

    rows = db.execute(
        stmt.order_by(Service.is_active.desc(), func.lower(Service.name).asc(), Service.id.asc())
    ).all()
    return [build_service_response(svc, spec, lang) for svc, spec in rows]


@router.post(
    "/services",
    response_model=ServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_admin_service(
    payload: ServiceCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> ServiceResponse:
    clinic_id = _get_admin_clinic_id(admin)
    spec = _get_clinic_specialization_or_404(db, clinic_id, payload.specialization_id)
    _ensure_unique_service_name(db, clinic_id, spec.id, payload.name)

    service = Service(
        clinic_id=clinic_id,
        specialization_id=spec.id,
        name=payload.name,
        description=payload.description,
        price=payload.price,
        currency=payload.currency,
        is_active=payload.is_active,
    )
    db.add(service)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with this name already exists in this department",
        )
    db.refresh(service)
    return build_service_response(service, spec, lang)


@router.get("/services/{service_id}", response_model=ServiceResponse)
def get_admin_service_detail(
    service_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> ServiceResponse:
    clinic_id = _get_admin_clinic_id(admin)
    service = _get_clinic_service_or_404(db, clinic_id, service_id)
    spec = db.scalar(
        select(Specialization).where(
            Specialization.id == service.specialization_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    return build_service_response(service, spec, lang)


@router.patch("/services/{service_id}", response_model=ServiceResponse)
def update_admin_service(
    service_id: int,
    payload: ServiceUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> ServiceResponse:
    clinic_id = _get_admin_clinic_id(admin)
    service = _get_clinic_service_or_404(db, clinic_id, service_id)

    target_spec_id = service.specialization_id
    if payload.specialization_id is not None:
        target_spec = _get_clinic_specialization_or_404(db, clinic_id, payload.specialization_id)
        target_spec_id = target_spec.id
    else:
        target_spec = db.scalar(
            select(Specialization).where(
                Specialization.id == target_spec_id,
                Specialization.clinic_id == clinic_id,
            )
        )

    target_name = payload.name if payload.name is not None else service.name
    if payload.name is not None or payload.specialization_id is not None:
        _ensure_unique_service_name(
            db,
            clinic_id,
            target_spec_id,
            target_name,
            exclude_service_id=service.id,
        )

    service.specialization_id = target_spec_id
    if payload.name is not None:
        service.name = payload.name
    if "description" in payload.model_fields_set:
        service.description = payload.description
    if payload.price is not None:
        service.price = payload.price
    if payload.currency is not None:
        service.currency = payload.currency
    if payload.is_active is not None:
        service.is_active = payload.is_active

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with this name already exists in this department",
        )
    db.refresh(service)
    return build_service_response(service, target_spec, lang)


@router.patch("/services/{service_id}/activate", response_model=ServiceResponse)
def activate_admin_service(
    service_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> ServiceResponse:
    clinic_id = _get_admin_clinic_id(admin)
    service = _get_clinic_service_or_404(db, clinic_id, service_id)
    service.is_active = True
    db.commit()
    db.refresh(service)
    spec = db.scalar(
        select(Specialization).where(
            Specialization.id == service.specialization_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    return build_service_response(service, spec, lang)


@router.patch("/services/{service_id}/deactivate", response_model=ServiceResponse)
def deactivate_admin_service(
    service_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> ServiceResponse:
    clinic_id = _get_admin_clinic_id(admin)
    service = _get_clinic_service_or_404(db, clinic_id, service_id)
    service.is_active = False
    db.commit()
    db.refresh(service)
    spec = db.scalar(
        select(Specialization).where(
            Specialization.id == service.specialization_id,
            Specialization.clinic_id == clinic_id,
        )
    )
    return build_service_response(service, spec, lang)
