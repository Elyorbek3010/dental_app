"""add_visit_service_soft_void_audit

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
Create Date: 2026-12-19 20:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f7a8b9c0d1e2"
down_revision: Union[str, Sequence[str], None] = "e6f7a8b9c0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add audited soft-void columns and consistency constraint to visit_services."""
    op.add_column(
        "visit_services",
        sa.Column(
            "is_voided",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "visit_services",
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "visit_services",
        sa.Column("voided_by_user_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "visit_services",
        sa.Column("void_reason", sa.Text(), nullable=True),
    )

    op.create_foreign_key(
        "fk_visit_services_voided_by_user",
        "visit_services",
        "users",
        ["voided_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_visit_services_void_metadata_consistency",
        "visit_services",
        "(is_voided = false AND voided_at IS NULL AND voided_by_user_id IS NULL AND void_reason IS NULL) "
        "OR "
        "(is_voided = true AND voided_at IS NOT NULL AND voided_by_user_id IS NOT NULL "
        "AND void_reason IS NOT NULL AND length(btrim(void_reason)) > 0)",
    )
    op.create_index(
        "ix_visit_services_visit_active",
        "visit_services",
        ["visit_id", "is_voided"],
        unique=False,
    )


def downgrade() -> None:
    """Remove only the soft-void audit columns and constraints from visit_services."""
    op.drop_index("ix_visit_services_visit_active", table_name="visit_services")
    op.drop_constraint(
        "ck_visit_services_void_metadata_consistency",
        "visit_services",
        type_="check",
    )
    op.drop_constraint(
        "fk_visit_services_voided_by_user",
        "visit_services",
        type_="foreignkey",
    )
    op.drop_column("visit_services", "void_reason")
    op.drop_column("visit_services", "voided_by_user_id")
    op.drop_column("visit_services", "voided_at")
    op.drop_column("visit_services", "is_voided")
