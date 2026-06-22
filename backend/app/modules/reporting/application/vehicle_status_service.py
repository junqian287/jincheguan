from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance.domain.finance import FinancialRecord
from app.modules.identity.domain.user import User
from app.modules.inspection.domain.vehicle_inspection_task import (
    VehicleInspectionTask,
    VehicleInspectionTaskItem,
)
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.reporting.contracts.vehicle_status import (
    VehicleOwnerCounterpartyBindIn,
    VehicleOwnerCounterpartyBindOut,
    VehicleStatusCompletionContextOut,
    VehicleStatusInspectionContextOut,
    VehicleStatusListResponse,
    VehicleStatusPaymentContextOut,
    VehicleStatusPlateContextOut,
    VehicleStatusProfileContextOut,
    VehicleStatusRowOut,
    VehicleStatusStepKey,
    VehicleStatusStepOut,
    VehicleStatusTone,
)
from app.modules.sales.domain.stock_out import StockOutOrder
from app.shared.security.permissions import has_permission
from app.shared.storage.service import storage_service
from app.shared.web.exceptions import BadRequestError, NotFoundError


STEP_LABELS: dict[VehicleStatusStepKey, str] = {
    "payment": "付款",
    "profile": "资料",
    "inspection_dispatch": "送验",
    "inspection_return": "验回",
    "plate_selection": "选号",
    "completion": "完成",
}


class VehicleStatusService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_vehicle_status(
        self,
        *,
        search: str | None = None,
        step: VehicleStatusStepKey | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> VehicleStatusListResponse:
        if step is None:
            total = await self._count_outbound_units(search=search)
            if total == 0:
                return VehicleStatusListResponse(total=0, items=[])

            units = await self._load_outbound_units(search=search, skip=skip, limit=limit)
            if not units:
                return VehicleStatusListResponse(total=total, items=[])
            return VehicleStatusListResponse(total=total, items=await self._build_rows(units))

        units = await self._load_outbound_units(search=search)
        if not units:
            return VehicleStatusListResponse(total=0, items=[])

        rows = await self._build_rows(units)
        rows = [row for row in rows if row.current_step_key == step]
        total = len(rows)
        return VehicleStatusListResponse(total=total, items=rows[skip : skip + limit])

    async def _build_rows(self, units: list[VehicleUnit]) -> list[VehicleStatusRowOut]:
        order_ids = [unit.outbound_order_id for unit in units if unit.outbound_order_id is not None]
        frame_numbers = [unit.frame_number for unit in units]
        owner_ids = [
            unit.owner_counterparty_id
            for unit in units
            if unit.owner_counterparty_id is not None
        ]
        customer_names = [unit.customer_name for unit in units if unit.customer_name]

        orders_by_id = await self._load_orders(order_ids)
        records_by_order_id = await self._load_latest_financial_records(order_ids)
        counterparties_by_id, counterparties_by_name = await self._load_counterparties(
            owner_ids=owner_ids,
            customer_names=customer_names,
        )
        latest_tasks_by_frame = await self._load_latest_inspection_tasks(frame_numbers)

        rows = [
            self._build_row(
                unit,
                order=orders_by_id.get(unit.outbound_order_id),
                financial_record=records_by_order_id.get(unit.outbound_order_id),
                counterparty=self._pick_counterparty(
                    unit,
                    counterparties_by_id=counterparties_by_id,
                    counterparties_by_name=counterparties_by_name,
                ),
                latest_task=latest_tasks_by_frame.get(unit.frame_number),
            )
            for unit in units
        ]
        return rows

    async def bind_owner_counterparty(
        self,
        frame_number: str,
        data: VehicleOwnerCounterpartyBindIn,
    ) -> VehicleOwnerCounterpartyBindOut:
        unit = await self._get_outbound_unit_or_404(frame_number, for_update=True)
        result = await self.db.execute(
            select(Counterparty).where(
                Counterparty.id == data.owner_counterparty_id,
                Counterparty.owner_user_id == self.owner_user_id,
                Counterparty.status == "启用",
            )
        )
        counterparty = result.scalar_one_or_none()
        if counterparty is None:
            raise NotFoundError("车主档案")
        unit.owner_counterparty_id = counterparty.id
        await self.db.flush()
        return VehicleOwnerCounterpartyBindOut(
            frame_number=unit.frame_number,
            owner_counterparty_id=counterparty.id,
        )

    async def _count_outbound_units(self, *, search: str | None) -> int:
        stmt = self._build_outbound_units_stmt(search=search).order_by(None)
        result = await self.db.execute(select(func.count()).select_from(stmt.subquery()))
        return int(result.scalar_one())

    def _build_outbound_units_stmt(self, *, search: str | None):
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(VehicleUnit.status == "out_stock")
            .where(Vehicle.owner_user_id == self.owner_user_id)
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
        )
        keyword = search.strip() if search else ""
        if keyword:
            like = f"%{keyword}%"
            stmt = stmt.where(
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.sku_color.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                )
            )
        return stmt

    async def _load_outbound_units(
        self,
        *,
        search: str | None,
        skip: int | None = None,
        limit: int | None = None,
    ) -> list[VehicleUnit]:
        stmt = self._build_outbound_units_stmt(search=search)
        if skip is not None:
            stmt = stmt.offset(skip)
        if limit is not None:
            stmt = stmt.limit(limit)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def _get_outbound_unit_or_404(
        self,
        frame_number: str,
        *,
        for_update: bool = False,
    ) -> VehicleUnit:
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                VehicleUnit.frame_number == frame_number,
                VehicleUnit.status == "out_stock",
                Vehicle.owner_user_id == self.owner_user_id,
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        unit = result.scalar_one_or_none()
        if unit is None:
            raise NotFoundError("车辆")
        return unit

    async def _load_orders(self, order_ids: list[uuid.UUID | None]) -> dict[uuid.UUID, StockOutOrder]:
        ids = [order_id for order_id in order_ids if order_id is not None]
        if not ids:
            return {}
        result = await self.db.execute(
            select(StockOutOrder).where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.id.in_(ids),
            )
        )
        return {order.id: order for order in result.scalars().all()}

    async def _load_latest_financial_records(
        self,
        order_ids: list[uuid.UUID | None],
    ) -> dict[uuid.UUID, FinancialRecord]:
        ids = [order_id for order_id in order_ids if order_id is not None]
        if not ids:
            return {}
        result = await self.db.execute(
            select(FinancialRecord)
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.related_order_type.in_(["出库单", "销售换货"]),
                FinancialRecord.related_order_id.in_(ids),
            )
            .order_by(FinancialRecord.created_at.desc())
        )
        records_by_order_id: dict[uuid.UUID, FinancialRecord] = {}
        for record in result.scalars().all():
            if record.related_order_id is None or record.related_order_id in records_by_order_id:
                continue
            records_by_order_id[record.related_order_id] = record
        return records_by_order_id

    async def _load_counterparties(
        self,
        *,
        owner_ids: list[uuid.UUID | None],
        customer_names: list[str | None],
    ) -> tuple[dict[uuid.UUID, Counterparty], dict[str, Counterparty]]:
        ids = [owner_id for owner_id in owner_ids if owner_id is not None]
        names = [name for name in customer_names if name]
        if not ids and not names:
            return {}, {}
        filters = []
        if ids:
            filters.append(Counterparty.id.in_(ids))
        if names:
            filters.append(Counterparty.name.in_(names))
        result = await self.db.execute(
            select(Counterparty).where(
                Counterparty.owner_user_id == self.owner_user_id,
                or_(*filters),
            )
        )
        counterparties = list(result.scalars().all())
        return (
            {item.id: item for item in counterparties},
            {item.name: item for item in counterparties},
        )

    async def _load_latest_inspection_tasks(
        self,
        frame_numbers: list[str],
    ) -> dict[str, tuple[VehicleInspectionTaskItem, VehicleInspectionTask]]:
        if not frame_numbers:
            return {}
        result = await self.db.execute(
            select(VehicleInspectionTaskItem, VehicleInspectionTask)
            .join(VehicleInspectionTask, VehicleInspectionTask.id == VehicleInspectionTaskItem.task_id)
            .where(
                VehicleInspectionTask.owner_user_id == self.owner_user_id,
                VehicleInspectionTaskItem.frame_number.in_(frame_numbers),
                VehicleInspectionTaskItem.result_reverted_at.is_(None),
            )
            .order_by(
                VehicleInspectionTaskItem.frame_number.asc(),
                VehicleInspectionTaskItem.updated_at.desc(),
                VehicleInspectionTaskItem.created_at.desc(),
            )
        )
        latest: dict[str, tuple[VehicleInspectionTaskItem, VehicleInspectionTask]] = {}
        for item, task in result.all():
            if item.frame_number not in latest:
                latest[item.frame_number] = (item, task)
        return latest

    @staticmethod
    def _pick_counterparty(
        unit: VehicleUnit,
        *,
        counterparties_by_id: dict[uuid.UUID, Counterparty],
        counterparties_by_name: dict[str, Counterparty],
    ) -> Counterparty | None:
        if unit.owner_counterparty_id is not None:
            by_id = counterparties_by_id.get(unit.owner_counterparty_id)
            if by_id is not None:
                return by_id
        if unit.customer_name:
            return counterparties_by_name.get(unit.customer_name)
        return None

    def _build_row(
        self,
        unit: VehicleUnit,
        *,
        order: StockOutOrder | None,
        financial_record: FinancialRecord | None,
        counterparty: Counterparty | None,
        latest_task: tuple[VehicleInspectionTaskItem, VehicleInspectionTask] | None,
    ) -> VehicleStatusRowOut:
        payment_complete, payment_detail, payment_context = self._payment_snapshot(order, financial_record)
        profile_context = self._profile_context(unit, counterparty)
        inspection_context = self._inspection_context(unit, latest_task)
        plate_context = self._plate_context(unit)
        payment_step = self._payment_step(payment_complete, payment_detail)
        if self._uses_assisted_plate_flow(unit):
            steps = [
                payment_step,
                self._profile_step(unit, profile_context),
                self._inspection_dispatch_step(unit, latest_task),
                self._inspection_return_step(unit, latest_task),
                self._plate_selection_step(unit),
            ]
        else:
            steps = [payment_step]
        steps.append(self._completion_step(unit, payment_complete, steps))

        current_step_key = self._mark_current_step(steps)
        overall_tone = self._overall_tone(steps)
        completion_context = self._completion_context(steps)
        return VehicleStatusRowOut(
            frame_number=unit.frame_number,
            vehicle_name=unit.vehicle_name,
            sku_color=unit.sku_color,
            customer_name=unit.customer_name,
            outbound_order_id=unit.outbound_order_id,
            outbound_order_no=unit.outbound_order_no,
            outbound_at=unit.outbound_at,
            plate_selection_scheduled_at=unit.plate_selection_scheduled_at,
            plate_selection_site_id=unit.plate_selection_site_id,
            current_step_key=current_step_key,
            overall_tone=overall_tone,
            steps=steps,
            payment=payment_context,
            profile=profile_context,
            inspection=inspection_context,
            plate=plate_context,
            completion=completion_context,
        )

    @staticmethod
    def _uses_assisted_plate_flow(unit: VehicleUnit) -> bool:
        return unit.needs_plate or unit.needs_inspection

    def _payment_step(self, complete: bool, detail: str) -> VehicleStatusStepOut:
        return self._step(
            "payment",
            "done" if complete else "pending",
            "success" if complete else "muted",
            "已全款" if complete else "未全款",
            detail,
        )

    def _profile_step(
        self,
        unit: VehicleUnit,
        profile_context: VehicleStatusProfileContextOut,
    ) -> VehicleStatusStepOut:
        if not unit.needs_plate and not unit.needs_inspection:
            return self._step("profile", "skipped", "muted", "不涉及", "该车未设置代办验车或上牌")

        if profile_context.missing_fields:
            return self._step(
                "profile",
                "pending",
                "muted",
                "资料未全",
                f"缺：{'、'.join(profile_context.missing_fields)}",
            )
        return self._step("profile", "done", "success", "资料已齐", "姓名、手机号、身份证正反面已齐")

    def _inspection_dispatch_step(
        self,
        unit: VehicleUnit,
        latest_task: tuple[VehicleInspectionTaskItem, VehicleInspectionTask] | None,
    ) -> VehicleStatusStepOut:
        if not unit.needs_inspection:
            return self._step("inspection_dispatch", "skipped", "muted", "不涉及", "该车未设置代办验车")
        if latest_task is not None or unit.inspection_status in {"scheduled", "passed", "failed"}:
            task = latest_task[1] if latest_task is not None else None
            detail = f"任务 {task.task_no}" if task is not None else None
            if task is not None and task.scheduled_at is not None:
                detail = f"{detail} · {self._format_datetime(task.scheduled_at)}"
            return self._step("inspection_dispatch", "done", "success", "已送验", detail)
        return self._step("inspection_dispatch", "pending", "muted", "待送验", "尚未创建验车任务")

    def _inspection_return_step(
        self,
        unit: VehicleUnit,
        latest_task: tuple[VehicleInspectionTaskItem, VehicleInspectionTask] | None,
    ) -> VehicleStatusStepOut:
        if not unit.needs_inspection:
            return self._step("inspection_return", "skipped", "muted", "不涉及", "该车未设置代办验车")
        latest_item = latest_task[0] if latest_task is not None else None
        if unit.inspection_status == "passed" or (latest_item is not None and latest_item.result == "passed"):
            return self._step("inspection_return", "done", "success", "验车通过", latest_item.result_remark if latest_item else None)
        if unit.inspection_status == "failed" or (latest_item is not None and latest_item.result == "failed"):
            return self._step(
                "inspection_return",
                "issue",
                "danger",
                "验车未过",
                latest_item.result_remark if latest_item else None,
            )
        if latest_item is not None or unit.inspection_status == "scheduled":
            return self._step("inspection_return", "pending", "warning", "等待验回", "验车任务未录入通过结果")
        return self._step("inspection_return", "pending", "muted", "待验回", "需先安排送验")

    def _plate_selection_step(self, unit: VehicleUnit) -> VehicleStatusStepOut:
        if not unit.needs_plate:
            return self._step("plate_selection", "skipped", "muted", "不涉及", "该车未设置代办上牌")
        if unit.plate_status in {"numbered", "plated", "shipped"}:
            summary = {
                "numbered": "已选号",
                "plated": "已上牌",
                "shipped": "号牌已寄",
            }[unit.plate_status]
            return self._step("plate_selection", "done", "success", summary, unit.plate_number)
        if unit.needs_inspection and unit.inspection_status != "passed":
            return self._step("plate_selection", "pending", "muted", "待验车通过", "验车通过后可预约选号")
        if unit.plate_selection_scheduled_at is not None:
            return self._step(
                "plate_selection",
                "pending",
                "warning",
                "已预约",
                self._format_datetime(unit.plate_selection_scheduled_at),
            )
        return self._step("plate_selection", "pending", "muted", "待预约", "尚未录入选号预约时间")

    def _completion_step(
        self,
        unit: VehicleUnit,
        payment_complete: bool,
        prior_steps: list[VehicleStatusStepOut],
    ) -> VehicleStatusStepOut:
        if not self._uses_assisted_plate_flow(unit):
            if payment_complete:
                return self._step("completion", "done", "success", "已完成", "付款已完成")
            return self._step("completion", "pending", "muted", "未完成", "付款完成后结束")

        profile_done = self._step_done_or_skipped(prior_steps, "profile")
        inspection_done = self._step_done_or_skipped(prior_steps, "inspection_return")
        if unit.needs_plate:
            plate_done = unit.plate_status == "shipped"
        else:
            plate_done = self._step_done_or_skipped(prior_steps, "plate_selection")
        complete = payment_complete and profile_done and inspection_done and plate_done
        if complete:
            return self._step("completion", "done", "success", "已完成", "必需流程已完成")
        if unit.needs_plate and unit.plate_status in {"numbered", "plated"}:
            return self._step("completion", "pending", "muted", "待收尾", "号牌邮寄后完成")
        return self._step("completion", "pending", "muted", "未完成", "仍有必需节点未完成")

    @staticmethod
    def _completion_context(steps: list[VehicleStatusStepOut]) -> VehicleStatusCompletionContextOut:
        blocking_reasons = [
            f"{step.label}：{step.summary}"
            for step in steps
            if step.key != "completion" and step.state not in {"done", "skipped"}
        ]
        return VehicleStatusCompletionContextOut(blocking_reasons=blocking_reasons)

    def _profile_context(
        self,
        unit: VehicleUnit,
        counterparty: Counterparty | None,
    ) -> VehicleStatusProfileContextOut:
        owner_name = (counterparty.name if counterparty is not None else unit.customer_name) or None
        can_view_sensitive_profile = counterparty is not None and has_permission(
            self.current_user.permissions,
            "counterparties.manage",
        )
        missing: list[str] = []
        if not (owner_name or "").strip():
            missing.append("姓名")
        if not (counterparty and counterparty.phone):
            missing.append("手机号")
        if not (
            counterparty
            and (counterparty.id_card_front_key or counterparty.id_card_front_url)
        ):
            missing.append("身份证正面")
        if not (
            counterparty
            and (counterparty.id_card_back_key or counterparty.id_card_back_url)
        ):
            missing.append("身份证反面")
        return VehicleStatusProfileContextOut(
            owner_counterparty_id=counterparty.id if counterparty is not None else unit.owner_counterparty_id,
            owner_name=owner_name,
            phone=counterparty.phone if can_view_sensitive_profile else None,
            id_card_front_key=counterparty.id_card_front_key if can_view_sensitive_profile else None,
            id_card_front_url=(
                storage_service.resolve_access_url(
                    counterparty.id_card_front_key or counterparty.id_card_front_url,
                    expected_owner_user_id=self.owner_user_id,
                )
                if can_view_sensitive_profile
                else None
            ),
            id_card_back_key=counterparty.id_card_back_key if can_view_sensitive_profile else None,
            id_card_back_url=(
                storage_service.resolve_access_url(
                    counterparty.id_card_back_key or counterparty.id_card_back_url,
                    expected_owner_user_id=self.owner_user_id,
                )
                if can_view_sensitive_profile
                else None
            ),
            missing_fields=missing,
        )

    @staticmethod
    def _inspection_context(
        unit: VehicleUnit,
        latest_task: tuple[VehicleInspectionTaskItem, VehicleInspectionTask] | None,
    ) -> VehicleStatusInspectionContextOut:
        latest_item = latest_task[0] if latest_task is not None else None
        task = latest_task[1] if latest_task is not None else None
        return VehicleStatusInspectionContextOut(
            needs_inspection=unit.needs_inspection,
            inspection_status=unit.inspection_status,
            current_task_id=unit.current_inspection_task_id,
            latest_task_id=task.id if task is not None else None,
            latest_task_no=task.task_no if task is not None else None,
            latest_task_status=task.status if task is not None else None,
            scheduled_at=task.scheduled_at if task is not None else None,
            inspection_site_id=task.inspection_site_id if task is not None else None,
            inspector_id=task.inspector_id if task is not None else None,
            latest_result=latest_item.result if latest_item is not None else None,
            latest_result_remark=latest_item.result_remark if latest_item is not None else None,
        )

    @staticmethod
    def _plate_context(unit: VehicleUnit) -> VehicleStatusPlateContextOut:
        return VehicleStatusPlateContextOut(
            needs_plate=unit.needs_plate,
            plate_status=unit.plate_status,
            plate_number=unit.plate_number,
            plate_selection_scheduled_at=unit.plate_selection_scheduled_at,
            plate_selection_site_id=unit.plate_selection_site_id,
        )

    @staticmethod
    def _step_done_or_skipped(steps: list[VehicleStatusStepOut], key: VehicleStatusStepKey) -> bool:
        step = next(item for item in steps if item.key == key)
        return step.state in {"done", "skipped"}

    @staticmethod
    def _mark_current_step(steps: list[VehicleStatusStepOut]) -> VehicleStatusStepKey | None:
        issue = next((step for step in steps if step.state == "issue"), None)
        if issue is not None:
            return issue.key
        current = next((step for step in steps if step.state == "pending"), None)
        if current is None:
            return None
        current.state = "current"
        return current.key

    @staticmethod
    def _overall_tone(steps: list[VehicleStatusStepOut]) -> VehicleStatusTone:
        if any(step.tone == "danger" for step in steps):
            return "danger"
        completion = next(step for step in steps if step.key == "completion")
        if completion.state == "done":
            return "success"
        return "muted"

    @staticmethod
    def _step(
        key: VehicleStatusStepKey,
        state: str,
        tone: VehicleStatusTone,
        summary: str,
        detail: str | None = None,
    ) -> VehicleStatusStepOut:
        return VehicleStatusStepOut(
            key=key,
            label=STEP_LABELS[key],
            state=state,  # type: ignore[arg-type]
            tone=tone,
            summary=summary,
            detail=detail,
        )

    def _payment_snapshot(
        self,
        order: StockOutOrder | None,
        financial_record: FinancialRecord | None,
    ) -> tuple[bool, str, VehicleStatusPaymentContextOut]:
        if order is None:
            if financial_record is None:
                zero = Decimal("0.00")
                return (
                    False,
                    "未找到关联出库单",
                    VehicleStatusPaymentContextOut(
                        reference_amount=zero,
                        received_amount=zero,
                        unsettled_amount=zero,
                        status="未结清",
                    ),
                )
            received = self._decimal(financial_record.amount)
            reference = (
                self._decimal(financial_record.reference_amount)
                if financial_record.reference_amount is not None
                else received
            )
            complete = received >= reference
            unsettled = reference - received if reference > received else Decimal("0.00")
            return (
                complete,
                f"已收 {self._format_money(received)} / 应收 {self._format_money(reference)}",
                VehicleStatusPaymentContextOut(
                    financial_record_id=financial_record.id,
                    financial_record_no=financial_record.record_no,
                    reference_amount=reference,
                    received_amount=received,
                    unsettled_amount=unsettled,
                    status="已结清" if complete else "未结清",
                ),
            )

        total = self._decimal(order.manual_total_amount if order.manual_total_amount is not None else order.total_amount)
        if financial_record is not None:
            received = self._decimal(financial_record.amount)
            reference = self._decimal(financial_record.reference_amount) if financial_record.reference_amount is not None else total
        elif order.received_amount is not None:
            received = self._decimal(order.received_amount)
            reference = total
        else:
            received = total
            reference = total

        complete = received >= reference
        unsettled = reference - received if reference > received else Decimal("0.00")
        return (
            complete,
            f"已收 {self._format_money(received)} / 应收 {self._format_money(reference)}",
            VehicleStatusPaymentContextOut(
                financial_record_id=financial_record.id if financial_record is not None else None,
                financial_record_no=financial_record.record_no if financial_record is not None else None,
                reference_amount=reference,
                received_amount=received,
                unsettled_amount=unsettled,
                status="已结清" if complete else "未结清",
            ),
        )

    @staticmethod
    def _decimal(value: object) -> Decimal:
        return Decimal(str(value or 0)).quantize(Decimal("0.01"))

    @staticmethod
    def _format_money(value: Decimal) -> str:
        return f"¥{value:,.2f}"

    @staticmethod
    def _format_datetime(value: datetime) -> str:
        return value.strftime("%Y-%m-%d %H:%M")
