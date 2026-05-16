import uuid
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.identity.domain.user import User
from app.modules.inspection.contracts.inspection import (
    InspectionPendingListResponse,
    InspectionPendingVehicleOut,
    PlateRecordIn,
    PlateSelectionScheduleIn,
    PlateVehicleListResponse,
    PlateVehicleOut,
    VehicleInspectionTaskCreate,
    VehicleInspectionTaskDetailOut,
    VehicleInspectionTaskItemOut,
    VehicleInspectionTaskListResponse,
    VehicleInspectionTaskResultsIn,
    VehicleInspectionTaskSummaryOut,
)
from app.modules.inspection.domain.vehicle_inspection_task import (
    VehicleInspectionTask,
    VehicleInspectionTaskItem,
)
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.partners.domain.counterparty import Counterparty
from app.shared.db.query_utils import count_rows, next_prefixed_number, paginate_scalars
from app.shared.web.exceptions import BadRequestError, NotFoundError


class InspectionService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_pending_vehicles(
        self,
        *,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> InspectionPendingListResponse:
        base_stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.needs_inspection.is_(True),
                VehicleUnit.inspection_status == "pending",
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
        )
        if search and search.strip():
            keyword = search.strip().lower()
            like = f"%{keyword}%"
            base_stmt = base_stmt.where(
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                )
            )
        total = await count_rows(self.db, base_stmt)
        rows = await paginate_scalars(self.db, base_stmt, skip=skip, limit=limit)
        return InspectionPendingListResponse(
            total=total,
            items=[self._pending_vehicle_out(u) for u in rows],
        )

    @staticmethod
    def _pending_vehicle_out(unit: VehicleUnit) -> InspectionPendingVehicleOut:
        return InspectionPendingVehicleOut(
            frame_number=unit.frame_number,
            vehicle_name=unit.vehicle_name,
            sku_color=unit.sku_color,
            customer_name=unit.customer_name,
            outbound_order_no=unit.outbound_order_no,
            needs_plate=unit.needs_plate,
            needs_inspection=unit.needs_inspection,
            inspection_status=unit.inspection_status,
            plate_status=unit.plate_status,
            outbound_at=unit.outbound_at,
        )

    async def list_tasks(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
    ) -> VehicleInspectionTaskListResponse:
        base_stmt = (
            select(VehicleInspectionTask)
            .where(VehicleInspectionTask.owner_user_id == self.owner_user_id)
            .order_by(VehicleInspectionTask.created_at.desc())
        )
        total = await count_rows(self.db, base_stmt)
        rows = await paginate_scalars(self.db, base_stmt, skip=skip, limit=limit)
        return VehicleInspectionTaskListResponse(
            total=total,
            items=[VehicleInspectionTaskSummaryOut.model_validate(r) for r in rows],
        )

    async def get_task(self, task_id: uuid.UUID) -> VehicleInspectionTaskDetailOut:
        task = await self._get_task_or_404(task_id)
        return VehicleInspectionTaskDetailOut.model_validate(task)

    async def create_task(self, data: VehicleInspectionTaskCreate) -> VehicleInspectionTaskDetailOut:
        site = await self._require_counterparty_role(data.inspection_site_id, "检测场")
        inspector = await self._require_counterparty_role(data.inspector_id, "检测人")

        frames = sorted(set(data.frame_numbers))
        if not frames:
            raise BadRequestError("请至少选择一辆车")

        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number.in_(frames),
            )
            .with_for_update()
        )
        units = {u.frame_number: u for u in result.scalars().all()}
        missing = [f for f in frames if f not in units]
        if missing:
            raise BadRequestError(f"车架号不存在或不属于当前租户：{', '.join(missing)}")

        for frame in frames:
            unit = units[frame]
            if unit.status != "out_stock":
                raise BadRequestError(f"车架号 {frame} 未处于已出库状态")
            if not unit.needs_inspection:
                raise BadRequestError(f"车架号 {frame} 未标记需要验车")
            if unit.inspection_status != "pending":
                raise BadRequestError(f"车架号 {frame} 不在待安排验车状态")

        task_no = await next_prefixed_number(
            self.db, namespace="vehicle_inspection_task", prefix="YC", digits=5
        )
        task = VehicleInspectionTask(
            owner_user_id=self.owner_user_id,
            task_no=task_no,
            inspection_site_id=site.id,
            inspector_id=inspector.id,
            scheduled_at=data.scheduled_at,
            status="scheduled",
            remark=data.remark,
        )
        self.db.add(task)
        await self.db.flush()

        for frame in frames:
            unit = units[frame]
            unit.inspection_status = "scheduled"
            unit.current_inspection_task_id = task.id
            self.db.add(
                VehicleInspectionTaskItem(
                    task_id=task.id,
                    frame_number=frame,
                    result="pending",
                )
            )

        await self.db.flush()
        await self.db.refresh(task)
        loaded = await self._get_task_or_404(task.id)
        return VehicleInspectionTaskDetailOut.model_validate(loaded)

    async def submit_task_results(
        self,
        task_id: uuid.UUID,
        payload: VehicleInspectionTaskResultsIn,
    ) -> VehicleInspectionTaskDetailOut:
        task = await self._get_task_or_404(task_id, for_update=True)
        if task.status in {"completed", "canceled"}:
            raise BadRequestError("该验车任务已结束")

        items_by_frame = {item.frame_number: item for item in task.items}
        for row in payload.items:
            if row.result not in {"passed", "failed"}:
                raise BadRequestError("验车结果必须是 passed 或 failed")
            task_item = items_by_frame.get(row.frame_number)
            if task_item is None:
                raise BadRequestError(f"任务中不包含车架号：{row.frame_number}")

            task_item.result = row.result
            task_item.result_remark = row.result_remark.strip() if row.result_remark else None
            task_item.result_reverted_at = None

            unit_result = await self.db.execute(
                select(VehicleUnit)
                .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
                .where(
                    Vehicle.owner_user_id == self.owner_user_id,
                    VehicleUnit.frame_number == row.frame_number,
                )
                .with_for_update()
            )
            unit = unit_result.scalar_one_or_none()
            if unit is None:
                raise NotFoundError("车辆台账")
            if unit.current_inspection_task_id != task.id:
                raise BadRequestError(f"车架号 {row.frame_number} 未关联当前任务")

            if row.result == "passed":
                unit.inspection_status = "passed"
                unit.current_inspection_task_id = None
            else:
                unit.inspection_status = "pending"
                unit.current_inspection_task_id = None

        pending_items = [it for it in task.items if it.result == "pending"]
        if pending_items:
            task.status = "in_progress"
        else:
            task.status = "completed"

        await self.db.flush()
        loaded = await self._get_task_or_404(task.id)
        return VehicleInspectionTaskDetailOut.model_validate(loaded)

    async def list_plate_vehicles(
        self,
        *,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> PlateVehicleListResponse:
        base_stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.needs_plate.is_(True),
                VehicleUnit.plate_status.in_(("pending", "numbered", "plated")),
                or_(
                    VehicleUnit.needs_inspection.is_(False),
                    VehicleUnit.inspection_status == "passed",
                ),
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
        )
        if search and search.strip():
            keyword = search.strip().lower()
            like = f"%{keyword}%"
            base_stmt = base_stmt.where(
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.plate_number.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                )
            )
        total = await count_rows(self.db, base_stmt)
        rows = await paginate_scalars(self.db, base_stmt, skip=skip, limit=limit)
        return PlateVehicleListResponse(
            total=total,
            items=[
                PlateVehicleOut(
                    frame_number=u.frame_number,
                    vehicle_name=u.vehicle_name,
                    sku_color=u.sku_color,
                    customer_name=u.customer_name,
                    outbound_order_no=u.outbound_order_no,
                    plate_status=u.plate_status,
                    plate_number=u.plate_number,
                    plate_selection_scheduled_at=u.plate_selection_scheduled_at,
                    plate_selection_site_id=u.plate_selection_site_id,
                    inspection_status=u.inspection_status,
                    needs_inspection=u.needs_inspection,
                )
                for u in rows
            ],
        )

    async def update_plate_selection_schedule(
        self,
        frame_number: str,
        data: PlateSelectionScheduleIn,
    ) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        self._ensure_plate_eligible(unit)
        if unit.plate_status != "pending":
            raise BadRequestError("已选号后不可修改选号预约时间")
        if data.scheduled_at is not None and data.inspection_site_id is None:
            raise BadRequestError("请选择选号预约检测场")
        site = (
            await self._require_counterparty_role(data.inspection_site_id, "检测场")
            if data.inspection_site_id is not None
            else None
        )
        unit.plate_selection_scheduled_at = data.scheduled_at
        unit.plate_selection_site_id = site.id if data.scheduled_at is not None and site is not None else None
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def cancel_current_inspection(self, frame_number: str) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        if unit.status != "out_stock" or not unit.needs_inspection:
            raise BadRequestError("该车辆不需要验车流程")
        if unit.current_inspection_task_id is None or unit.inspection_status != "scheduled":
            raise BadRequestError("该车没有可取消的验车预约")

        task = await self._get_task_or_404(unit.current_inspection_task_id, for_update=True)
        task_item = next((item for item in task.items if item.frame_number == frame_number), None)
        if task_item is None:
            raise BadRequestError("该车未关联当前验车任务")
        if task_item.result != "pending":
            raise BadRequestError("已有验车结果的车辆不能取消预约")

        if task_item in task.items:
            task.items.remove(task_item)
        await self.db.delete(task_item)
        unit.inspection_status = "pending"
        unit.current_inspection_task_id = None
        self._recompute_task_status(task)
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def revert_inspection_result(self, frame_number: str) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        if unit.status != "out_stock" or not unit.needs_inspection:
            raise BadRequestError("该车辆不需要验车流程")

        latest = await self._get_latest_inspection_task_item(frame_number)
        if latest is None or latest[0].result not in {"passed", "failed"}:
            raise BadRequestError("该车没有可撤销的验车结果")

        if unit.needs_plate and (
            unit.plate_status != "pending"
            or unit.plate_selection_scheduled_at is not None
            or unit.plate_selection_site_id is not None
        ):
            raise BadRequestError("请先回退或清除上牌进度，再撤销验车结果")

        task_item, task = latest
        task_item.result_reverted_at = datetime.now(timezone.utc)
        self._recompute_task_status(task)

        unit.inspection_status = "pending"
        unit.current_inspection_task_id = None
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def mark_number_picked(self, frame_number: str) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        self._ensure_plate_eligible(unit)
        if unit.plate_status != "pending":
            raise BadRequestError("当前状态不可标记为已选号")
        unit.plate_status = "numbered"
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def revert_number_picked(self, frame_number: str) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        self._ensure_plate_eligible(unit)
        if unit.plate_status != "numbered":
            raise BadRequestError("只有已选号状态可以退回待选号")
        unit.plate_status = "pending"
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def record_plate_number(self, frame_number: str, data: PlateRecordIn) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        self._ensure_plate_eligible(unit)
        if unit.plate_status not in {"pending", "numbered"}:
            raise BadRequestError("当前状态不可录入号牌")
        plate = data.plate_number.strip()
        unit.plate_number = plate
        unit.plate_status = "plated"
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def revert_plate_number(self, frame_number: str) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        self._ensure_plate_eligible(unit)
        if unit.plate_status != "plated":
            raise BadRequestError("只有已上牌状态可以退回已选号")
        unit.plate_status = "numbered"
        unit.plate_number = None
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def mark_plate_shipped(self, frame_number: str) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        self._ensure_plate_eligible(unit)
        if unit.plate_status != "plated":
            raise BadRequestError("请先完成上牌后再标记邮寄")
        unit.plate_status = "shipped"
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    async def revert_plate_shipment(self, frame_number: str) -> PlateVehicleOut:
        unit = await self._get_owned_unit_or_404(frame_number, for_update=True)
        self._ensure_plate_eligible(unit)
        if unit.plate_status != "shipped":
            raise BadRequestError("只有号牌已邮寄状态可以退回已上牌")
        unit.plate_status = "plated"
        await self.db.flush()
        await self.db.refresh(unit)
        return self._plate_vehicle_out(unit)

    def _ensure_plate_eligible(self, unit: VehicleUnit) -> None:
        if unit.status != "out_stock" or not unit.needs_plate:
            raise BadRequestError("该车辆不需要代办上牌流程")
        if unit.needs_inspection and unit.inspection_status != "passed":
            raise BadRequestError("该车需要先完成验车")

    def _plate_vehicle_out(self, unit: VehicleUnit) -> PlateVehicleOut:
        return PlateVehicleOut(
            frame_number=unit.frame_number,
            vehicle_name=unit.vehicle_name,
            sku_color=unit.sku_color,
            customer_name=unit.customer_name,
            outbound_order_no=unit.outbound_order_no,
            plate_status=unit.plate_status,
            plate_number=unit.plate_number,
            plate_selection_scheduled_at=unit.plate_selection_scheduled_at,
            plate_selection_site_id=unit.plate_selection_site_id,
            inspection_status=unit.inspection_status,
            needs_inspection=unit.needs_inspection,
        )

    async def _get_owned_unit_or_404(
        self,
        frame_number: str,
        *,
        for_update: bool = False,
    ) -> VehicleUnit:
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number == frame_number,
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        unit = result.scalar_one_or_none()
        if unit is None:
            raise NotFoundError("车辆")
        return unit

    async def _get_latest_inspection_task_item(
        self,
        frame_number: str,
        *,
        result: str | None = None,
        include_reverted: bool = False,
    ) -> tuple[VehicleInspectionTaskItem, VehicleInspectionTask] | None:
        stmt = (
            select(VehicleInspectionTaskItem, VehicleInspectionTask)
            .join(VehicleInspectionTask, VehicleInspectionTask.id == VehicleInspectionTaskItem.task_id)
            .where(
                VehicleInspectionTask.owner_user_id == self.owner_user_id,
                VehicleInspectionTaskItem.frame_number == frame_number,
            )
        )
        if not include_reverted:
            stmt = stmt.where(VehicleInspectionTaskItem.result_reverted_at.is_(None))
        if result is not None:
            stmt = stmt.where(VehicleInspectionTaskItem.result == result)
        stmt = (
            stmt.order_by(
                VehicleInspectionTaskItem.updated_at.desc(),
                VehicleInspectionTaskItem.created_at.desc(),
            )
            .limit(1)
            .with_for_update()
        )
        row = (await self.db.execute(stmt)).first()
        if row is None:
            return None
        return row[0], row[1]

    @staticmethod
    def _recompute_task_status(task: VehicleInspectionTask) -> None:
        if not task.items:
            task.status = "canceled"
            return
        pending_items = [item for item in task.items if item.result == "pending"]
        if len(pending_items) == len(task.items):
            task.status = "scheduled"
        elif pending_items:
            task.status = "in_progress"
        else:
            task.status = "completed"

    async def _require_counterparty_role(self, counterparty_id: uuid.UUID, role: str) -> Counterparty:
        result = await self.db.execute(
            select(Counterparty).where(
                Counterparty.id == counterparty_id,
                Counterparty.owner_user_id == self.owner_user_id,
                Counterparty.status == "启用",
            )
        )
        cp = result.scalar_one_or_none()
        if cp is None:
            raise NotFoundError("往来对象")
        if role not in (cp.roles or []):
            raise BadRequestError(f"所选往来对象未标记为「{role}」")
        return cp

    async def _get_task_or_404(
        self,
        task_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> VehicleInspectionTask:
        stmt = (
            select(VehicleInspectionTask)
            .options(selectinload(VehicleInspectionTask.items))
            .where(
                VehicleInspectionTask.id == task_id,
                VehicleInspectionTask.owner_user_id == self.owner_user_id,
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        task = result.scalar_one_or_none()
        if task is None:
            raise NotFoundError("验车任务")
        return task
