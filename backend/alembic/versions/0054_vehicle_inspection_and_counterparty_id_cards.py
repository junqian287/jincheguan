"""vehicle inspection tasks, vehicle unit plate flags, counterparty id cards

Revision ID: 0054
Revises: 0053
Create Date: 2026-05-03 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0054"
down_revision = "0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "counterparties",
        sa.Column("id_card_number", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "counterparties",
        sa.Column("id_card_front_key", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "counterparties",
        sa.Column("id_card_front_url", sa.String(length=1024), nullable=True),
    )
    op.add_column(
        "counterparties",
        sa.Column("id_card_back_key", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "counterparties",
        sa.Column("id_card_back_url", sa.String(length=1024), nullable=True),
    )

    op.add_column(
        "stock_out_order_items",
        sa.Column(
            "vehicle_unit_inputs",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
    )

    op.create_table(
        "vehicle_inspection_tasks",
        sa.Column("id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("task_no", sa.String(length=30), nullable=False),
        sa.Column("inspection_site_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("inspector_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'scheduled', 'in_progress', 'completed', 'canceled')",
            name="ck_vehicle_inspection_tasks_status",
        ),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["inspection_site_id"], ["counterparties.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["inspector_id"], ["counterparties.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_no", name="uq_vehicle_inspection_tasks_task_no"),
    )
    op.create_index(
        op.f("ix_vehicle_inspection_tasks_owner_user_id"),
        "vehicle_inspection_tasks",
        ["owner_user_id"],
        unique=False,
    )

    op.add_column(
        "vehicle_units",
        sa.Column("owner_counterparty_id", pg.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "vehicle_units",
        sa.Column("needs_plate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "vehicle_units",
        sa.Column("needs_inspection", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "vehicle_units",
        sa.Column("inspection_status", sa.String(length=20), nullable=False, server_default="na"),
    )
    op.add_column(
        "vehicle_units",
        sa.Column("plate_status", sa.String(length=20), nullable=False, server_default="na"),
    )
    op.add_column(
        "vehicle_units",
        sa.Column("plate_number", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "vehicle_units",
        sa.Column("current_inspection_task_id", pg.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_vehicle_units_owner_counterparty",
        "vehicle_units",
        "counterparties",
        ["owner_counterparty_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_vehicle_units_current_inspection_task",
        "vehicle_units",
        "vehicle_inspection_tasks",
        ["current_inspection_task_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_vehicle_units_inspection_status",
        "vehicle_units",
        "inspection_status IN ('na', 'pending', 'scheduled', 'passed', 'failed')",
    )
    op.create_check_constraint(
        "ck_vehicle_units_plate_status",
        "vehicle_units",
        "plate_status IN ('na', 'pending', 'numbered', 'plated', 'shipped')",
    )

    op.create_table(
        "vehicle_inspection_task_items",
        sa.Column("id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("frame_number", sa.String(length=30), nullable=False),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("result_remark", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "result IN ('pending', 'passed', 'failed')",
            name="ck_vehicle_inspection_task_items_result",
        ),
        sa.ForeignKeyConstraint(["task_id"], ["vehicle_inspection_tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["frame_number"], ["vehicle_units.frame_number"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "frame_number", name="uq_inspection_task_frame"),
    )
    op.create_index(
        op.f("ix_vehicle_inspection_task_items_task_id"),
        "vehicle_inspection_task_items",
        ["task_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_vehicle_inspection_task_items_task_id"), table_name="vehicle_inspection_task_items")
    op.drop_table("vehicle_inspection_task_items")

    op.drop_constraint("ck_vehicle_units_plate_status", "vehicle_units", type_="check")
    op.drop_constraint("ck_vehicle_units_inspection_status", "vehicle_units", type_="check")
    op.drop_constraint("fk_vehicle_units_current_inspection_task", "vehicle_units", type_="foreignkey")
    op.drop_constraint("fk_vehicle_units_owner_counterparty", "vehicle_units", type_="foreignkey")
    op.drop_column("vehicle_units", "current_inspection_task_id")
    op.drop_column("vehicle_units", "plate_number")
    op.drop_column("vehicle_units", "plate_status")
    op.drop_column("vehicle_units", "inspection_status")
    op.drop_column("vehicle_units", "needs_inspection")
    op.drop_column("vehicle_units", "needs_plate")
    op.drop_column("vehicle_units", "owner_counterparty_id")

    op.drop_index(op.f("ix_vehicle_inspection_tasks_owner_user_id"), table_name="vehicle_inspection_tasks")
    op.drop_table("vehicle_inspection_tasks")

    op.drop_column("stock_out_order_items", "vehicle_unit_inputs")

    op.drop_column("counterparties", "id_card_back_url")
    op.drop_column("counterparties", "id_card_back_key")
    op.drop_column("counterparties", "id_card_front_url")
    op.drop_column("counterparties", "id_card_front_key")
    op.drop_column("counterparties", "id_card_number")
