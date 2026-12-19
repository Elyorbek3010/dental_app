"""create_v2_visits_and_performed_services

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-12-19 20:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e6f7a8b9c0d1"
down_revision: Union[str, Sequence[str], None] = "d5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive v2 Phase 2 migration: create visits and visit_services with DB-level isolation."""
    # Supporting composite unique constraints on doctors and services
    op.create_unique_constraint(
        "uq_doctors_id_clinic_spec",
        "doctors",
        ["id", "clinic_id", "specialization_id"],
    )
    op.create_unique_constraint(
        "uq_services_id_clinic_spec",
        "services",
        ["id", "clinic_id", "specialization_id"],
    )

    op.create_table(
        "visits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("clinic_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("specialization_id", sa.Integer(), nullable=False),
        sa.Column("queue_ticket_id", sa.Integer(), nullable=True),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.Column("diagnosis", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id",
            "clinic_id",
            "specialization_id",
            name="uq_visits_id_clinic_spec",
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["specialization_id"], ["specializations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["queue_ticket_id"], ["queue_tickets.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["doctor_id", "clinic_id", "specialization_id"],
            ["doctors.id", "doctors.clinic_id", "doctors.specialization_id"],
            name="fk_visits_doctor_clinic_spec",
            ondelete="RESTRICT",
        ),
    )

    op.create_index("ix_visits_clinic_id", "visits", ["clinic_id"], unique=False)
    op.create_index("ix_visits_patient_id", "visits", ["patient_id"], unique=False)
    op.create_index("ix_visits_doctor_id", "visits", ["doctor_id"], unique=False)
    op.create_index(
        "ix_visits_specialization_id", "visits", ["specialization_id"], unique=False
    )
    op.create_index(
        "ix_visits_clinic_date", "visits", ["clinic_id", "visit_date"], unique=False
    )
    op.create_index(
        "ix_visits_clinic_patient_date",
        "visits",
        ["clinic_id", "patient_id", "visit_date"],
        unique=False,
    )
    op.create_index(
        "ix_visits_clinic_doctor_date",
        "visits",
        ["clinic_id", "doctor_id", "visit_date"],
        unique=False,
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_visits_queue_ticket_id "
        "ON visits (queue_ticket_id) WHERE queue_ticket_id IS NOT NULL"
    )

    op.create_table(
        "visit_services",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("visit_id", sa.Integer(), nullable=False),
        sa.Column("clinic_id", sa.Integer(), nullable=False),
        sa.Column("specialization_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("service_name", sa.String(length=200), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=10),
            nullable=False,
            server_default=sa.text("'UZS'"),
        ),
        sa.Column(
            "quantity",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column("total_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tooth_number", sa.String(length=10), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "length(btrim(service_name)) > 0",
            name="ck_visit_services_name_not_blank",
        ),
        sa.CheckConstraint(
            "unit_price >= 0",
            name="ck_visit_services_unit_price_non_negative",
        ),
        sa.CheckConstraint(
            "quantity > 0",
            name="ck_visit_services_quantity_positive",
        ),
        sa.CheckConstraint(
            "total_price >= 0",
            name="ck_visit_services_total_price_non_negative",
        ),
        sa.CheckConstraint(
            "total_price = unit_price * quantity",
            name="ck_visit_services_total_matches",
        ),
        sa.CheckConstraint(
            "length(btrim(currency)) > 0",
            name="ck_visit_services_currency_not_blank",
        ),
        sa.ForeignKeyConstraint(["visit_id"], ["visits.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["specialization_id"], ["specializations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["service_id"], ["services.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["visit_id", "clinic_id", "specialization_id"],
            ["visits.id", "visits.clinic_id", "visits.specialization_id"],
            name="fk_visit_services_visit_clinic_spec",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["service_id", "clinic_id", "specialization_id"],
            ["services.id", "services.clinic_id", "services.specialization_id"],
            name="fk_visit_services_service_clinic_spec",
            ondelete="RESTRICT",
        ),
    )

    op.create_index("ix_visit_services_visit_id", "visit_services", ["visit_id"], unique=False)
    op.create_index("ix_visit_services_clinic_id", "visit_services", ["clinic_id"], unique=False)
    op.create_index("ix_visit_services_service_id", "visit_services", ["service_id"], unique=False)


def downgrade() -> None:
    """Drop only Phase 2 visit_services, visits, and supporting composite unique constraints."""
    op.drop_index("ix_visit_services_service_id", table_name="visit_services")
    op.drop_index("ix_visit_services_clinic_id", table_name="visit_services")
    op.drop_index("ix_visit_services_visit_id", table_name="visit_services")
    op.drop_table("visit_services")

    op.execute("DROP INDEX IF EXISTS uq_visits_queue_ticket_id")
    op.drop_index("ix_visits_clinic_doctor_date", table_name="visits")
    op.drop_index("ix_visits_clinic_patient_date", table_name="visits")
    op.drop_index("ix_visits_clinic_date", table_name="visits")
    op.drop_index("ix_visits_specialization_id", table_name="visits")
    op.drop_index("ix_visits_doctor_id", table_name="visits")
    op.drop_index("ix_visits_patient_id", table_name="visits")
    op.drop_index("ix_visits_clinic_id", table_name="visits")
    op.drop_table("visits")

    op.drop_constraint("uq_services_id_clinic_spec", "services", type_="unique")
    op.drop_constraint("uq_doctors_id_clinic_spec", "doctors", type_="unique")
