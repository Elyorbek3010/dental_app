from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_language, require_roles
from app.models.service import Service
from app.models.specialization import Specialization
from app.models.user import User, UserRole
from app.schemas.service import ServiceResponse

router = APIRouter(
    prefix="/api/services",
    tags=["Services"],
    dependencies=[Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN))],
)


def _get_staff_clinic_id(user: User) -> int:
    if not user.clinic_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff user is not assigned to any clinic",
        )
    return user.clinic_id


def build_service_response(
    service: Service,
    spec: Specialization | None,
    lang: str = "uz",
) -> ServiceResponse:
    return ServiceResponse(
        id=service.id,
        clinic_id=service.clinic_id,
        specialization_id=service.specialization_id,
        name=service.name,
        description=service.description,
        price=service.price,
        currency=service.currency,
        is_active=service.is_active,
        created_at=service.created_at,
        updated_at=service.updated_at,
        specialization_name=spec.get_localized_name(lang) if spec else None,
        specialization_name_uz=spec.name_uz if spec else None,
        specialization_name_ru=spec.name_ru if spec else None,
        specialization_name_en=spec.name_en if spec else None,
    )


@router.get("", response_model=list[ServiceResponse])
def list_active_services(
    specialization_id: int | None = Query(default=None, gt=0),
    q: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> list[ServiceResponse]:
    """
    Lists active services belonging exclusively to the authenticated staff member's clinic.
    Supports optional filtering by specialization (same clinic only) and case-insensitive name search.
    """
    clinic_id = _get_staff_clinic_id(current_user)

    if specialization_id is not None:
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

    stmt = (
        select(Service, Specialization)
        .join(Specialization, Service.specialization_id == Specialization.id)
        .where(
            Service.clinic_id == clinic_id,
            Specialization.clinic_id == clinic_id,
            Service.is_active == True,
        )
    )

    if specialization_id is not None:
        stmt = stmt.where(Service.specialization_id == specialization_id)

    if q and q.strip():
        search_term = f"%{q.strip()}%"
        stmt = stmt.where(Service.name.ilike(search_term))

    rows = db.execute(
        stmt.order_by(func.lower(Service.name).asc(), Service.id.asc())
    ).all()
    return [build_service_response(svc, spec, lang) for svc, spec in rows]


@router.get("/{service_id}", response_model=ServiceResponse)
def get_active_service_detail(
    service_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    lang: str = Depends(get_language),
) -> ServiceResponse:
    """Returns details for an active service belonging exclusively to the staff member's clinic."""
    clinic_id = _get_staff_clinic_id(current_user)

    row = db.execute(
        select(Service, Specialization)
        .join(Specialization, Service.specialization_id == Specialization.id)
        .where(
            Service.id == service_id,
            Service.clinic_id == clinic_id,
            Specialization.clinic_id == clinic_id,
            Service.is_active == True,
        )
    ).first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found",
        )

    svc, spec = row
    return build_service_response(svc, spec, lang)
