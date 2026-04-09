"""add counterparty subject type

Revision ID: 0018
Revises: 0017
Create Date: 2026-04-09 10:20:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "counterparties",
        sa.Column("subject_type", sa.String(length=20), server_default="企业", nullable=False),
    )
    op.create_index(op.f("ix_counterparties_subject_type"), "counterparties", ["subject_type"], unique=False)
    op.create_check_constraint(
        "ck_counterparties_subject_type",
        "counterparties",
        "subject_type IN ('个人', '企业')",
    )
    op.execute("UPDATE counterparties SET subject_type = '企业' WHERE subject_type IS NULL")


def downgrade() -> None:
    op.drop_constraint("ck_counterparties_subject_type", "counterparties", type_="check")
    op.drop_index(op.f("ix_counterparties_subject_type"), table_name="counterparties")
    op.drop_column("counterparties", "subject_type")
