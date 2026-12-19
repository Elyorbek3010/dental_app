"""enforce_services_same_clinic_fk

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-19 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, Sequence[str], None] = "c4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Enforce same-clinic specialization ownership on services at the DB level."""
    op.create_unique_constraint(
        "uq_specializations_id_clinic",
        "specializations",
        ["id", "clinic_id"],
    )
    op.create_foreign_key(
        "fk_services_specialization_clinic",
        "services",
        "specializations",
        ["specialization_id", "clinic_id"],
        ["id", "clinic_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    """Remove only the composite same-clinic FK and supporting unique constraint."""
    op.drop_constraint(
        "fk_services_specialization_clinic",
        "services",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_specializations_id_clinic",
        "specializations",
        type_="unique",
    )
