from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Visit(Base):
    __tablename__ = "visits"
    __table_args__ = (
        UniqueConstraint("id", "clinic_id", name="uq_visits_id_clinic"),
        UniqueConstraint(
            "id",
            "clinic_id",
            "specialization_id",
            name="uq_visits_id_clinic_spec",
        ),
        ForeignKeyConstraint(
            ["doctor_id", "clinic_id", "specialization_id"],
            ["doctors.id", "doctors.clinic_id", "doctors.specialization_id"],
            name="fk_visits_doctor_clinic_spec",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_visits_queue_ticket_id",
            "queue_ticket_id",
            unique=True,
            postgresql_where=text("queue_ticket_id IS NOT NULL"),
        ),
        Index("ix_visits_clinic_date", "clinic_id", "visit_date"),
        Index("ix_visits_clinic_patient_date", "clinic_id", "patient_id", "visit_date"),
        Index("ix_visits_clinic_doctor_date", "clinic_id", "doctor_id", "visit_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    clinic_id: Mapped[int] = mapped_column(
        ForeignKey("clinics.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    patient_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    doctor_id: Mapped[int] = mapped_column(
        ForeignKey("doctors.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    specialization_id: Mapped[int] = mapped_column(
        ForeignKey("specializations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    queue_ticket_id: Mapped[int | None] = mapped_column(
        ForeignKey("queue_tickets.id", ondelete="RESTRICT"),
        nullable=True,
    )

    visit_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    diagnosis: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    created_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class VisitService(Base):
    __tablename__ = "visit_services"
    __table_args__ = (
        CheckConstraint(
            "length(btrim(service_name)) > 0",
            name="ck_visit_services_name_not_blank",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_visit_services_unit_price_non_negative",
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_visit_services_quantity_positive",
        ),
        CheckConstraint(
            "total_price >= 0",
            name="ck_visit_services_total_price_non_negative",
        ),
        CheckConstraint(
            "total_price = unit_price * quantity",
            name="ck_visit_services_total_matches",
        ),
        CheckConstraint(
            "length(btrim(currency)) > 0",
            name="ck_visit_services_currency_not_blank",
        ),
        CheckConstraint(
            "(is_voided = false AND voided_at IS NULL AND voided_by_user_id IS NULL AND void_reason IS NULL) "
            "OR "
            "(is_voided = true AND voided_at IS NOT NULL AND voided_by_user_id IS NOT NULL "
            "AND void_reason IS NOT NULL AND length(btrim(void_reason)) > 0)",
            name="ck_visit_services_void_metadata_consistency",
        ),
        ForeignKeyConstraint(
            ["visit_id", "clinic_id", "specialization_id"],
            ["visits.id", "visits.clinic_id", "visits.specialization_id"],
            name="fk_visit_services_visit_clinic_spec",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["service_id", "clinic_id", "specialization_id"],
            ["services.id", "services.clinic_id", "services.specialization_id"],
            name="fk_visit_services_service_clinic_spec",
            ondelete="RESTRICT",
        ),
        Index("ix_visit_services_visit_id", "visit_id"),
        Index("ix_visit_services_visit_active", "visit_id", "is_voided"),
        Index("ix_visit_services_clinic_id", "clinic_id"),
        Index("ix_visit_services_service_id", "service_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    visit_id: Mapped[int] = mapped_column(
        ForeignKey("visits.id", ondelete="RESTRICT"),
        nullable=False,
    )

    clinic_id: Mapped[int] = mapped_column(
        ForeignKey("clinics.id", ondelete="RESTRICT"),
        nullable=False,
    )

    specialization_id: Mapped[int] = mapped_column(
        ForeignKey("specializations.id", ondelete="RESTRICT"),
        nullable=False,
    )

    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )

    service_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="UZS",
        server_default=text("'UZS'"),
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )

    total_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    tooth_number: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
        default=None,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    is_voided: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    voided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    voided_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "users.id",
            name="fk_visit_services_voided_by_user",
            ondelete="RESTRICT",
        ),
        nullable=True,
        default=None,
    )

    void_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )
