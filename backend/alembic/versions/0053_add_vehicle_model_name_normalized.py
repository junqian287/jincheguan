"""add normalized vehicle model name

Revision ID: 0053
Revises: 0052
Create Date: 2026-04-29 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "vehicles",
        sa.Column(
            "model_name_normalized",
            sa.String(length=100),
            nullable=True,
            server_default="",
        ),
    )
    op.execute(
        """
        UPDATE vehicles
        SET model_name_normalized = lower(
            regexp_replace(btrim(coalesce(model_name, '')), '\\s+', ' ', 'g')
        )
        """
    )

    duplicates = op.get_bind().execute(
        sa.text(
            """
            SELECT owner_user_id, model_name_normalized, count(*) AS duplicate_count
            FROM vehicles
            WHERE product_type = '整车'
            GROUP BY owner_user_id, model_name_normalized
            HAVING count(*) > 1
            """
        )
    ).fetchall()
    if duplicates:
        raise RuntimeError("存在重复车型名称，请先合并或重命名后再执行迁移")

    op.alter_column(
        "vehicles",
        "model_name_normalized",
        existing_type=sa.String(length=100),
        nullable=False,
        server_default="",
    )
    op.create_index(
        "uq_vehicles_owner_model_name_normalized",
        "vehicles",
        ["owner_user_id", "model_name_normalized"],
        unique=True,
        postgresql_where=sa.text("product_type = '整车'"),
        sqlite_where=sa.text("product_type = '整车'"),
    )


def downgrade() -> None:
    op.drop_index("uq_vehicles_owner_model_name_normalized", table_name="vehicles")
    op.drop_column("vehicles", "model_name_normalized")
