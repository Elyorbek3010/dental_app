"""create_v2_services_catalog

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-12-19 18:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4d5e6f7a8b9"
down_revision: Union[str, Sequence[str], None] = "b3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive v2 migration: create clinic & specialization-scoped services catalog."""
    op.create_table(
        "services",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("clinic_id", sa.Integer(), nullable=False),
        sa.Column("specialization_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=10),
            nullable=False,
            server_default=sa.text("'UZS'"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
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
        sa.CheckConstraint("price >= 0", name="ck_services_price_non_negative"),
        sa.CheckConstraint("length(btrim(name)) > 0", name="ck_services_name_not_blank"),
        sa.CheckConstraint(
            "length(btrim(currency)) > 0", name="ck_services_currency_not_blank"
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"]),
        sa.ForeignKeyConstraint(["specialization_id"], ["specializations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_services_clinic_id", "services", ["clinic_id"], unique=False)
    op.create_index(
        "ix_services_specialization_id", "services", ["specialization_id"], unique=False
    )
    op.create_index(
        "ix_services_clinic_active",
        "services",
        ["clinic_id", "is_active"],
        unique=False,
    )
    op.create_index(
        "ix_services_clinic_spec_active",
        "services",
        ["clinic_id", "specialization_id", "is_active"],
        unique=False,
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_services_clinic_spec_name "
        "ON services (clinic_id, specialization_id, lower(btrim(name)))"
    )


def downgrade() -> None:
    """Drop only the additive v2 services catalog table and indexes."""
    op.execute("DROP INDEX IF EXISTS uq_services_clinic_spec_name")
    op.drop_index("ix_services_clinic_spec_active", table_name="services")
    op.drop_index("ix_services_clinic_active", table_name="services")
    op.drop_index("ix_services_specialization_id", table_name="services")
    op.drop_index("ix_services_clinic_id", table_name="services")
    op.drop_table("services")
