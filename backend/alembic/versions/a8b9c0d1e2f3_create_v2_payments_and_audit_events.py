"""create_v2_payments_and_audit_events

Revision ID: a8b9c0d1e2f3
Revises: f7a8b9c0d1e2
Create Date: 2026-12-19 20:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a8b9c0d1e2f3"
down_revision: Union[str, Sequence[str], None] = "f7a8b9c0d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive v2 Phase 3 migration: immutable payments & append-only payment_events."""
    op.create_unique_constraint(
        "uq_visits_id_clinic",
        "visits",
        ["id", "clinic_id"],
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("clinic_id", sa.Integer(), nullable=False),
        sa.Column("visit_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=10),
            nullable=False,
            server_default=sa.text("'UZS'"),
        ),
        sa.Column("payment_method", sa.String(length=16), nullable=False),
        sa.Column("reference_number", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("received_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "clinic_id", name="uq_payments_id_clinic"),
        sa.UniqueConstraint(
            "id", "clinic_id", "visit_id", name="uq_payments_id_clinic_visit"
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["visit_id"], ["visits.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["received_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["visit_id", "clinic_id"],
            ["visits.id", "visits.clinic_id"],
            name="fk_payments_visit_clinic",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        sa.CheckConstraint(
            "currency IN ('UZS', 'USD', 'EUR')",
            name="ck_payments_currency_valid",
        ),
        sa.CheckConstraint(
            "payment_method IN ('CASH', 'CARD', 'TRANSFER')",
            name="ck_payments_method_valid",
        ),
    )

    op.create_index(
        "ix_payments_clinic_visit",
        "payments",
        ["clinic_id", "visit_id"],
        unique=False,
    )
    op.create_index(
        "ix_payments_clinic_received_at",
        "payments",
        ["clinic_id", "received_at"],
        unique=False,
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_payments_clinic_idempotency_key "
        "ON payments (clinic_id, idempotency_key) WHERE idempotency_key IS NOT NULL"
    )

    op.create_table(
        "payment_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("clinic_id", sa.Integer(), nullable=False),
        sa.Column("visit_id", sa.Integer(), nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=16), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("acted_by_user_id", sa.Integer(), nullable=False),
        sa.Column("replacement_payment_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["visit_id"], ["visits.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["acted_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["replacement_payment_id"], ["payments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["payment_id", "clinic_id", "visit_id"],
            ["payments.id", "payments.clinic_id", "payments.visit_id"],
            name="fk_payment_events_payment_clinic_visit",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["replacement_payment_id", "clinic_id", "visit_id"],
            ["payments.id", "payments.clinic_id", "payments.visit_id"],
            name="fk_payment_events_replacement_clinic_visit",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "event_type IN ('VOID', 'REFUND', 'CORRECTION')",
            name="ck_payment_events_type_valid",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payment_events_amount_positive"),
        sa.CheckConstraint(
            "currency IN ('UZS', 'USD', 'EUR')",
            name="ck_payment_events_currency_valid",
        ),
        sa.CheckConstraint(
            "length(btrim(reason)) > 0",
            name="ck_payment_events_reason_not_blank",
        ),
        sa.CheckConstraint(
            "(event_type = 'CORRECTION' AND replacement_payment_id IS NOT NULL AND replacement_payment_id <> payment_id) "
            "OR "
            "(event_type IN ('VOID', 'REFUND') AND replacement_payment_id IS NULL)",
            name="ck_payment_events_replacement_consistency",
        ),
    )

    op.create_index(
        "ix_payment_events_payment_id",
        "payment_events",
        ["payment_id"],
        unique=False,
    )
    op.create_index(
        "ix_payment_events_clinic_visit",
        "payment_events",
        ["clinic_id", "visit_id"],
        unique=False,
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_payment_events_one_terminal_reversal "
        "ON payment_events (payment_id) WHERE event_type IN ('VOID', 'CORRECTION')"
    )


def downgrade() -> None:
    """Remove only Phase 3 payment_events, payments, and supporting unique constraint."""
    op.execute("DROP INDEX IF EXISTS uq_payment_events_one_terminal_reversal")
    op.drop_index("ix_payment_events_clinic_visit", table_name="payment_events")
    op.drop_index("ix_payment_events_payment_id", table_name="payment_events")
    op.drop_table("payment_events")

    op.execute("DROP INDEX IF EXISTS uq_payments_clinic_idempotency_key")
    op.drop_index("ix_payments_clinic_received_at", table_name="payments")
    op.drop_index("ix_payments_clinic_visit", table_name="payments")
    op.drop_table("payments")

    op.drop_constraint("uq_visits_id_clinic", "visits", type_="unique")
