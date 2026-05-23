from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.assistant.application.stock_in_agent_service import (
    DashScopeVehicleLabelClient,
    UploadedAssistantImage,
    VehicleLabelExtraction,
)
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.identity.domain.user import User
from app.modules.procurement.application.vin_ocr_service import normalize_frame_number_candidate
from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit


@dataclass(frozen=True)
class InventorySkuSummary:
    color: str | None
    stock: int


@dataclass(frozen=True)
class InventoryVehicleSummary:
    brand: str
    model_name: str
    status: str
    total_stock: int
    skus: list[InventorySkuSummary]


class InventoryQueryAgentService:
    def __init__(
        self,
        db: AsyncSession,
        current_user: User,
        label_client: DashScopeVehicleLabelClient | None = None,
    ) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id
        self.label_client = label_client or DashScopeVehicleLabelClient()

    async def answer(self, message: str) -> str:
        vehicles = await self._load_vehicle_catalog()
        if not vehicles:
            return "系统里还没有整车商品资料。"

        query = _extract_inventory_query_text(message)
        color_filter = _extract_known_color_filter(message, vehicles)
        all_inventory_query = _looks_like_all_inventory_query(message, query=query, color_filter=color_filter)
        if not all_inventory_query and not query and not color_filter:
            return (
                "我还没识别到要查的车型、颜色或车架号。"
                "可以直接告诉我车型/颜色，或者上传车辆标签照片，我会按车架号帮你查这台车。"
            )
        matches = _match_inventory_vehicles(
            vehicles=vehicles,
            query=query,
            color_filter=color_filter,
            all_inventory_query=all_inventory_query,
        )
        if not matches:
            label = query or color_filter or "这个条件"
            return f"没找到“{label}”相关的整车库存。"

        summaries = [_build_vehicle_summary(vehicle, color_filter=color_filter) for vehicle in matches]
        total_stock = sum(item.total_stock for item in summaries)
        in_stock_summaries = [item for item in summaries if item.total_stock > 0]

        if all_inventory_query:
            return _format_all_inventory_answer(
                summaries=in_stock_summaries,
                total_stock=total_stock,
                color_filter=color_filter,
                omitted_zero_stock_count=len(summaries) - len(in_stock_summaries),
            )

        if len(summaries) == 1:
            item = summaries[0]
            lines = [f"{item.model_name} 当前库存 {item.total_stock} 辆。"]
            sku_text = _format_sku_breakdown(item.skus)
            if sku_text:
                lines.append(f"明细：{sku_text}。")
            if item.status != "在售":
                lines.append(f"注意：这个车型当前状态是“{item.status}”。")
            return "\n".join(lines)

        visible_summaries = summaries[:8]
        lines = [f"找到 {len(matches)} 个相关车型，当前合计 {total_stock} 辆："]
        for index, item in enumerate(visible_summaries, start=1):
            status_suffix = "" if item.status == "在售" else f"（{item.status}）"
            sku_text = _format_sku_breakdown(item.skus)
            detail = f"（{sku_text}）" if sku_text else ""
            lines.append(f"{index}. {item.model_name}{status_suffix}：{item.total_stock} 辆{detail}")
        if len(summaries) > len(visible_summaries):
            lines.append(f"还有 {len(summaries) - len(visible_summaries)} 个匹配车型未展开，可以把车型名说得更完整一点。")
        return "\n".join(lines)

    async def answer_from_images(self, *, images: list[UploadedAssistantImage], message: str) -> str:
        if not images:
            return await self.answer(message)

        answers: list[str] = []
        image_count = len(images)
        for index, image in enumerate(images, start=1):
            try:
                extraction = await self.label_client.extract(image)
            except Exception:
                answers.append(
                    _format_image_prefix(index, image_count=image_count)
                    + "图片识别失败，请重拍一张更清晰的车辆标签照片，或者直接输入车架号。"
                )
                continue
            answers.append(
                await self._answer_single_image(
                    index=index,
                    image_count=image_count,
                    extraction=extraction,
                )
            )
        return "\n\n".join(answers)

    async def _answer_single_image(
        self,
        *,
        index: int,
        image_count: int,
        extraction: VehicleLabelExtraction,
    ) -> str:
        frame_number = normalize_frame_number_candidate(extraction.raw_frame_number)
        if not frame_number and not extraction.model_name and not extraction.color:
            return (
                _format_image_prefix(index, image_count=image_count)
                + "我没有从图片里识别出可用于查询的车架号、车型或颜色。"
                "请重拍车辆标签，或者直接输入车架号。"
            )

        if frame_number:
            unit = await self._find_unit_by_frame_number(frame_number)
            if unit is not None:
                return _format_unit_inventory_answer(
                    prefix=_format_image_prefix(index, image_count=image_count),
                    unit=unit,
                )

        fallback = await self._format_same_model_fallback(
            extraction=extraction,
            frame_number=frame_number,
        )
        return _format_image_prefix(index, image_count=image_count) + fallback

    async def _find_unit_by_frame_number(self, frame_number: str) -> VehicleUnit | None:
        result = await self.db.execute(
            select(VehicleUnit)
            .join(StockInOrder, StockInOrder.id == VehicleUnit.order_id)
            .where(
                VehicleUnit.frame_number == frame_number,
                StockInOrder.owner_user_id == self.owner_user_id,
            )
        )
        return result.scalar_one_or_none()

    async def _format_same_model_fallback(
        self,
        *,
        extraction: VehicleLabelExtraction,
        frame_number: str | None,
    ) -> str:
        vehicles = await self._load_vehicle_catalog()
        if not vehicles:
            if frame_number:
                return "\n".join(
                    [
                        "没找到这台车的库存记录。",
                        f"车架号：{frame_number}",
                    ]
                )
            return "系统里还没有整车商品资料，暂时无法按车型继续匹配库存。"

        query = _normalize_optional_inventory_text(extraction.model_name)
        color_filter = _normalize_optional_inventory_text(extraction.color)
        if not query and not color_filter:
            if frame_number:
                return "\n".join(
                    [
                        "没找到这台车的库存记录。",
                        f"车架号：{frame_number}",
                        "提示：车型和颜色识别不清，暂时不能继续查同款库存。",
                    ]
                )
            return "图片里的车型和颜色不够明确，无法继续按同款库存查询。"

        matches = _match_inventory_vehicles(
            vehicles=vehicles,
            query=query or "",
            color_filter=color_filter,
            all_inventory_query=False,
        )
        if not matches:
            if frame_number:
                return "\n".join(
                    [
                        "没找到这台车的库存记录。",
                        f"车架号：{frame_number}",
                        *_format_extraction_detail_lines(extraction),
                        "同款库存：未找到",
                    ]
                )
            return "\n".join(
                [
                    "没有匹配到同款库存。",
                    *_format_extraction_detail_lines(extraction),
                ]
            )

        summaries = [_build_vehicle_summary(vehicle, color_filter=color_filter) for vehicle in matches]
        total_stock = sum(item.total_stock for item in summaries)
        detail = _format_matched_inventory_summaries(summaries)
        if frame_number:
            lines = [
                "没找到这台车的库存记录。",
                f"车架号：{frame_number}",
                *_format_extraction_detail_lines(extraction),
            ]
            if total_stock > 0:
                return "\n".join(
                    [
                        *lines,
                        f"同款库存：有，合计 {total_stock} 辆",
                        f"明细：{detail}",
                    ]
                )
            return "\n".join(
                [
                    *lines,
                    "同款库存：车型存在，但库存为 0",
                    f"明细：{detail}",
                ]
            )
        lines = _format_extraction_detail_lines(extraction)
        if total_stock > 0:
            return "\n".join(
                [
                    "按图片查到同款库存。",
                    *lines,
                    f"库存：合计 {total_stock} 辆",
                    f"明细：{detail}",
                ]
            )
        return "\n".join(
            [
                "同款车型存在，但当前库存为 0。",
                *lines,
                f"明细：{detail}",
            ]
        )

    async def _load_vehicle_catalog(self) -> list[Vehicle]:
        result = await self.db.execute(
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
            )
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.model_name.asc())
        )
        return list(result.scalars().all())


def _extract_inventory_query_text(message: str) -> str:
    text = message.strip()
    text = re.sub(r"(库存里面|库存里|库存中|仓库里面|仓库里|店里|当前库存|现有库存)", "", text)
    text = re.sub(r"(都是什么车|都有什么车|有哪些车|什么车|所有车|全部车|整车)", "", text)
    text = re.sub(
        r"(有没有|有没|是否有|是否还有|这辆车|这个车|这台车|这车|该车|这一个|这台|这个|这)",
        "",
        text,
    )
    text = re.sub(
        r"(你|您|帮我|麻烦|请|看一下|查一下|查下|查询|看看|现在|当前|还有|剩余|剩下|库存|"
        r"有多少|多少|几|辆|台|车|吗|呢|一下|里面|里|中|都|是|什么|有|的)",
        "",
        text,
    )
    text = re.sub(r"[\s，,。；;：:？?！!]+", "", text)
    return text


def _extract_known_color_filter(message: str, vehicles: list[Vehicle]) -> str | None:
    normalized_message = _normalize_match_text(message)
    color_by_normalized: dict[str, str] = {}
    for vehicle in vehicles:
        for sku in vehicle.skus:
            color = (sku.color or "").strip()
            if not color:
                continue
            normalized_color = _normalize_color(color)
            if normalized_color:
                color_by_normalized.setdefault(normalized_color, color)

    matches = [
        (normalized_color, color)
        for normalized_color, color in color_by_normalized.items()
        if normalized_color and normalized_color in normalized_message
    ]
    if not matches:
        return None
    matches.sort(key=lambda item: len(item[0]), reverse=True)
    return matches[0][1]


def _match_inventory_vehicles(
    *,
    vehicles: list[Vehicle],
    query: str,
    color_filter: str | None,
    all_inventory_query: bool,
) -> list[Vehicle]:
    query_without_color = query
    if color_filter:
        query_without_color = query_without_color.replace(color_filter, "")
    normalized_query = _normalize_match_text(query_without_color)
    scored: list[tuple[int, Vehicle]] = []

    for vehicle in vehicles:
        if color_filter and not any(_colors_match(sku.color, color_filter) for sku in vehicle.skus):
            continue
        if all_inventory_query:
            score = 1
        elif not normalized_query:
            score = 1 if color_filter else 0
        else:
            score = _vehicle_match_score(vehicle, normalized_query)
        if score > 0:
            scored.append((score, vehicle))

    scored.sort(key=lambda item: (-item[0], item[1].model_name))
    return [vehicle for _, vehicle in scored]


def _looks_like_all_inventory_query(message: str, *, query: str, color_filter: str | None) -> bool:
    if _looks_like_specific_vehicle_reference(message):
        return False
    if query:
        return False
    if color_filter:
        return bool(re.search(r"(库存|还有|剩余|多少|几辆|几台|哪些|什么车|有货)", message))
    return bool(
        re.search(r"(库存|仓库|店里|现有|当前)", message)
        and re.search(r"(多少|几辆|几台|哪些|什么车|都有什么|都是什么|所有|全部|有没有车|有车|有货|没货)", message)
    )


def _vehicle_match_score(vehicle: Vehicle, normalized_query: str) -> int:
    fields = [
        vehicle.model_name,
        vehicle.compatible_model,
        vehicle.brand,
        f"{vehicle.brand}{vehicle.model_name}",
    ]
    best = 0
    for value in fields:
        normalized_value = _normalize_match_text(value)
        if not normalized_value:
            continue
        if normalized_value == normalized_query:
            best = max(best, 100)
        elif normalized_query in normalized_value:
            best = max(best, 90)
        elif normalized_value in normalized_query:
            best = max(best, 78)
    return best


def _build_vehicle_summary(vehicle: Vehicle, *, color_filter: str | None) -> InventoryVehicleSummary:
    skus = [
        InventorySkuSummary(color=sku.color, stock=int(sku.stock or 0))
        for sku in vehicle.skus
        if color_filter is None or _colors_match(sku.color, color_filter)
    ]
    return InventoryVehicleSummary(
        brand=vehicle.brand,
        model_name=vehicle.model_name,
        status=vehicle.status,
        total_stock=sum(sku.stock for sku in skus),
        skus=skus,
    )


def _format_sku_breakdown(skus: list[InventorySkuSummary]) -> str:
    parts = [
        f"{sku.color or '无颜色'} {sku.stock} 辆"
        for sku in skus
        if sku.stock != 0
    ]
    if parts:
        return "，".join(parts)
    return "，".join(f"{sku.color or '无颜色'} 0 辆" for sku in skus)


def _format_matched_inventory_summaries(summaries: list[InventoryVehicleSummary]) -> str:
    parts: list[str] = []
    for item in summaries[:5]:
        sku_text = _format_sku_breakdown(item.skus)
        detail = f"（{sku_text}）" if sku_text else ""
        parts.append(f"{item.model_name}：{item.total_stock} 辆{detail}")
    if len(summaries) > 5:
        parts.append(f"另有 {len(summaries) - 5} 个相近车型未展开")
    return "；".join(parts)


def _format_all_inventory_answer(
    *,
    summaries: list[InventoryVehicleSummary],
    total_stock: int,
    color_filter: str | None,
    omitted_zero_stock_count: int,
) -> str:
    prefix = f"{color_filter}整车" if color_filter else "整车"
    if not summaries:
        return f"当前没有在库的{prefix}。"

    lines = [f"当前在库{prefix}共 {total_stock} 辆，涉及 {len(summaries)} 个车型："]
    for index, item in enumerate(summaries[:12], start=1):
        sku_text = _format_sku_breakdown(item.skus)
        detail = f"（{sku_text}）" if sku_text else ""
        lines.append(f"{index}. {item.model_name}：{item.total_stock} 辆{detail}")
    if len(summaries) > 12:
        lines.append(f"还有 {len(summaries) - 12} 个有库存车型未展开。")
    if omitted_zero_stock_count:
        lines.append(f"另有 {omitted_zero_stock_count} 个整车型号当前库存为 0。")
    return "\n".join(lines)


def _colors_match(system_color: str | None, requested_color: str | None) -> bool:
    left = _normalize_color(system_color)
    right = _normalize_color(requested_color)
    return bool(left and right and left == right)


def _normalize_color(value: str | None) -> str:
    return _normalize_match_text(value).replace("色", "")


def _normalize_match_text(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKC", value).upper()
    return re.sub(r"[^0-9A-Z\u4E00-\u9FFF]", "", normalized)


def _looks_like_specific_vehicle_reference(message: str) -> bool:
    return bool(re.search(r"(这辆车|这个车|这台车|这车|该车|图片里.*车|照片里.*车|标签上.*车)", message))


def _normalize_optional_inventory_text(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def _format_image_prefix(index: int, *, image_count: int) -> str:
    if image_count <= 1:
        return ""
    return f"第 {index} 张：\n"


def _format_extraction_detail_lines(extraction: VehicleLabelExtraction) -> list[str]:
    lines: list[str] = []
    if extraction.model_name:
        lines.append(f"车型：{extraction.model_name}")
    if extraction.color:
        lines.append(f"颜色：{extraction.color}")
    if extraction.confidence is not None and extraction.confidence < 80:
        lines.append("提示：图片识别置信度偏低，建议人工复核")
    if extraction.warnings:
        lines.append("提示：" + "；".join(extraction.warnings[:3]))
    return lines


def _format_unit_inventory_answer(
    *,
    prefix: str,
    unit: VehicleUnit,
) -> str:
    if unit.status == "in_stock":
        lines = [
            "找到了，在库存里。",
            f"车型：{unit.vehicle_name}",
            f"颜色：{unit.sku_color or '未记录'}",
            f"车架号：{unit.frame_number}",
            f"仓库：{unit.warehouse_name}",
            f"入库单：{unit.order_no}",
        ]
        return prefix + "\n".join(lines)
    if unit.status == "out_stock":
        lines = [
            "查到了，但已经出库。",
            f"车型：{unit.vehicle_name}",
            f"颜色：{unit.sku_color or '未记录'}",
            f"车架号：{unit.frame_number}",
        ]
        if unit.outbound_order_no:
            lines.append(f"出库单：{unit.outbound_order_no}")
        if unit.customer_name:
            lines.append(f"客户：{unit.customer_name}")
        return prefix + "\n".join(lines)
    lines = [
        "查到了，但记录已作废。",
        f"车型：{unit.vehicle_name}",
        f"颜色：{unit.sku_color or '未记录'}",
        f"车架号：{unit.frame_number}",
    ]
    return prefix + "\n".join(lines)
