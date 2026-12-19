from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint(
            "id",
            "clinic_id",
            "specialization_id",
            name="uq_services_id_clinic_spec",
        ),
        CheckConstraint("price >= 0", name="ck_services_price_non_negative"),
        CheckConstraint("length(btrim(name)) > 0", name="ck_services_name_not_blank"),
        CheckConstraint("length(btrim(currency)) > 0", name="ck_services_currency_not_blank"),
        ForeignKeyConstraint(
            ["specialization_id", "clinic_id"],
            ["specializations.id", "specializations.clinic_id"],
            name="fk_services_specialization_clinic",
            ondelete="RESTRICT",
        ),
        Index("ix_services_clinic_active", "clinic_id", "is_active"),
        Index("ix_services_clinic_spec_active", "clinic_id", "specialization_id", "is_active"),
        Index(
            "uq_services_clinic_spec_name",
            "clinic_id",
            "specialization_id",
            func.lower(func.btrim(text("name"))),
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    clinic_id: Mapped[int] = mapped_column(
        ForeignKey("clinics.id"),
        nullable=False,
        index=True,
    )

    specialization_id: Mapped[int] = mapped_column(
        ForeignKey("specializations.id"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="UZS",
        server_default=text("'UZS'"),
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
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
