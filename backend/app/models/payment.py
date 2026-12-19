from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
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


class PaymentMethod(str, Enum):
    CASH = "CASH"
    CARD = "CARD"
    TRANSFER = "TRANSFER"


class PaymentEventType(str, Enum):
    VOID = "VOID"
    REFUND = "REFUND"
    CORRECTION = "CORRECTION"


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("id", "clinic_id", name="uq_payments_id_clinic"),
        UniqueConstraint("id", "clinic_id", "visit_id", name="uq_payments_id_clinic_visit"),
        ForeignKeyConstraint(
            ["visit_id", "clinic_id"],
            ["visits.id", "visits.clinic_id"],
            name="fk_payments_visit_clinic",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        CheckConstraint(
            "currency IN ('UZS', 'USD', 'EUR')",
            name="ck_payments_currency_valid",
        ),
        CheckConstraint(
            "payment_method IN ('CASH', 'CARD', 'TRANSFER')",
            name="ck_payments_method_valid",
        ),
        Index("ix_payments_clinic_visit", "clinic_id", "visit_id"),
        Index("ix_payments_clinic_received_at", "clinic_id", "received_at"),
        Index(
            "uq_payments_clinic_idempotency_key",
            "clinic_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    clinic_id: Mapped[int] = mapped_column(
        ForeignKey("clinics.id", ondelete="RESTRICT"),
        nullable=False,
    )

    visit_id: Mapped[int] = mapped_column(
        ForeignKey("visits.id", ondelete="RESTRICT"),
        nullable=False,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="UZS",
        server_default=text("'UZS'"),
    )

    payment_method: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    reference_number: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        default=None,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        default=None,
    )

    received_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["payment_id", "clinic_id", "visit_id"],
            ["payments.id", "payments.clinic_id", "payments.visit_id"],
            name="fk_payment_events_payment_clinic_visit",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["replacement_payment_id", "clinic_id", "visit_id"],
            ["payments.id", "payments.clinic_id", "payments.visit_id"],
            name="fk_payment_events_replacement_clinic_visit",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "event_type IN ('VOID', 'REFUND', 'CORRECTION')",
            name="ck_payment_events_type_valid",
        ),
        CheckConstraint("amount > 0", name="ck_payment_events_amount_positive"),
        CheckConstraint(
            "currency IN ('UZS', 'USD', 'EUR')",
            name="ck_payment_events_currency_valid",
        ),
        CheckConstraint(
            "length(btrim(reason)) > 0",
            name="ck_payment_events_reason_not_blank",
        ),
        CheckConstraint(
            "(event_type = 'CORRECTION' AND replacement_payment_id IS NOT NULL AND replacement_payment_id <> payment_id) "
            "OR "
            "(event_type IN ('VOID', 'REFUND') AND replacement_payment_id IS NULL)",
            name="ck_payment_events_replacement_consistency",
        ),
        Index("ix_payment_events_payment_id", "payment_id"),
        Index("ix_payment_events_clinic_visit", "clinic_id", "visit_id"),
        Index(
            "uq_payment_events_one_terminal_reversal",
            "payment_id",
            unique=True,
            postgresql_where=text("event_type IN ('VOID', 'CORRECTION')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    clinic_id: Mapped[int] = mapped_column(
        ForeignKey("clinics.id", ondelete="RESTRICT"),
        nullable=False,
    )

    visit_id: Mapped[int] = mapped_column(
        ForeignKey("visits.id", ondelete="RESTRICT"),
        nullable=False,
    )

    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    acted_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    replacement_payment_id: Mapped[int | None] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=True,
        default=None,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
