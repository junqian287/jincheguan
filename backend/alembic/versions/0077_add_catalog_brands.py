"""add catalog brands

Revision ID: 0077
Revises: 0076
Create Date: 2026-06-22 14:45:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0077"
down_revision = "0076"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_brands",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("name_normalized", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="启用", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('启用', '停用')", name="ck_catalog_brands_status"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_user_id",
            "name_normalized",
            name="uq_catalog_brands_owner_name_normalized",
        ),
    )
    op.create_index(op.f("ix_catalog_brands_name"), "catalog_brands", ["name"], unique=False)
    op.create_index(op.f("ix_catalog_brands_owner_user_id"), "catalog_brands", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_catalog_brands_status"), "catalog_brands", ["status"], unique=False)

    op.execute(
        """
        WITH source_brands AS (
            SELECT
                owner_user_id,
                btrim(brand) AS name,
                lower(regexp_replace(btrim(brand), '\\s+', ' ', 'g')) AS name_normalized
            FROM vehicles
            WHERE brand IS NOT NULL AND btrim(brand) <> ''
            UNION
            SELECT
                owner_user_id,
                btrim(brand) AS name,
                lower(regexp_replace(btrim(brand), '\\s+', ' ', 'g')) AS name_normalized
            FROM color_groups
            WHERE brand IS NOT NULL AND btrim(brand) <> ''
        ),
        deduped AS (
            SELECT owner_user_id, name_normalized, min(name) AS name
            FROM source_brands
            GROUP BY owner_user_id, name_normalized
        )
        INSERT INTO catalog_brands (id, owner_user_id, name, name_normalized, status)
        SELECT gen_random_uuid(), owner_user_id, name, name_normalized, '启用'
        FROM deduped
        ON CONFLICT (owner_user_id, name_normalized) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_catalog_brands_status"), table_name="catalog_brands")
    op.drop_index(op.f("ix_catalog_brands_owner_user_id"), table_name="catalog_brands")
    op.drop_index(op.f("ix_catalog_brands_name"), table_name="catalog_brands")
    op.drop_table("catalog_brands")
