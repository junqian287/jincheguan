"""repair color group brand column

Revision ID: 0052
Revises: 0051
Create Date: 2026-04-29 00:00:00.000000
"""

from __future__ import annotations

from alembic import op


revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE color_groups ADD COLUMN IF NOT EXISTS brand VARCHAR(50)")
    op.execute(
        """
        WITH inferred AS (
            SELECT color_group_id, MIN(brand) AS brand
            FROM vehicles
            WHERE color_group_id IS NOT NULL
              AND brand IS NOT NULL
              AND btrim(brand) <> ''
            GROUP BY color_group_id
        )
        UPDATE color_groups AS cg
        SET brand = inferred.brand
        FROM inferred
        WHERE cg.id = inferred.color_group_id
          AND (cg.brand IS NULL OR btrim(cg.brand) = '')
        """
    )
    op.execute(
        """
        UPDATE color_groups
        SET brand = '未归类'
        WHERE brand IS NULL OR btrim(brand) = ''
        """
    )
    op.execute("ALTER TABLE color_groups ALTER COLUMN brand SET NOT NULL")
    op.execute("CREATE INDEX IF NOT EXISTS ix_color_groups_brand ON color_groups (brand)")
    op.execute("ALTER TABLE color_groups DROP CONSTRAINT IF EXISTS uq_color_groups_owner_name")
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'uq_color_groups_owner_brand_name'
            ) THEN
                ALTER TABLE color_groups
                ADD CONSTRAINT uq_color_groups_owner_brand_name
                UNIQUE (owner_user_id, brand, name);
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE color_groups DROP CONSTRAINT IF EXISTS uq_color_groups_owner_brand_name"
    )
    op.execute("DROP INDEX IF EXISTS ix_color_groups_brand")
    op.execute("ALTER TABLE color_groups DROP COLUMN IF EXISTS brand")
