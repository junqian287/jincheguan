"""add color groups

Revision ID: 0051
Revises: 0050_stock_out_received_amount
Create Date: 2026-04-27 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0051"
down_revision = "0050_stock_out_received_amount"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "color_groups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("brand", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id", "brand", "name", name="uq_color_groups_owner_brand_name"),
    )
    op.create_index(op.f("ix_color_groups_brand"), "color_groups", ["brand"], unique=False)
    op.create_index(op.f("ix_color_groups_owner_user_id"), "color_groups", ["owner_user_id"], unique=False)

    op.create_table(
        "color_group_colors",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["color_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "name", name="uq_color_group_colors_group_name"),
    )
    op.create_index(op.f("ix_color_group_colors_group_id"), "color_group_colors", ["group_id"], unique=False)
    op.create_index(op.f("ix_color_group_colors_sort_order"), "color_group_colors", ["sort_order"], unique=False)

    op.add_column("vehicles", sa.Column("color_group_id", sa.UUID(), nullable=True))
    op.create_index(op.f("ix_vehicles_color_group_id"), "vehicles", ["color_group_id"], unique=False)
    op.create_foreign_key(
        "fk_vehicles_color_group_id_color_groups",
        "vehicles",
        "color_groups",
        ["color_group_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_vehicles_color_group_id_color_groups", "vehicles", type_="foreignkey")
    op.drop_index(op.f("ix_vehicles_color_group_id"), table_name="vehicles")
    op.drop_column("vehicles", "color_group_id")
    op.drop_index(op.f("ix_color_group_colors_sort_order"), table_name="color_group_colors")
    op.drop_index(op.f("ix_color_group_colors_group_id"), table_name="color_group_colors")
    op.drop_table("color_group_colors")
    op.drop_index(op.f("ix_color_groups_owner_user_id"), table_name="color_groups")
    op.drop_index(op.f("ix_color_groups_brand"), table_name="color_groups")
    op.drop_table("color_groups")
