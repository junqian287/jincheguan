from __future__ import annotations

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.domain.user import User
from app.modules.reporting.application.dashboard_service import DashboardService
from app.modules.reporting.contracts.dashboard import DashboardTrendPointOut


class BusinessOverviewAgentService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def answer(self, *, mode: str = "overview", trend_period: str = "month") -> str:
        overview = await DashboardService(self.db, self.current_user).get_overview()
        if mode == "trend":
            points = overview.weekly_trend if trend_period == "week" else overview.monthly_trend
            title = "近 7 天经营趋势" if trend_period == "week" else "近 6 个月经营趋势"
            return _format_trend_answer(title=title, points=points)

        lines = [
            "当前经营概况：",
            f"本月收入：{_format_money(overview.hero.month_income)}",
            f"本月支出：{_format_money(overview.hero.month_expense)}",
            f"本月净收入：{_format_money(overview.hero.month_net)}",
            f"整车库存：{overview.kpis.total_stock} 辆",
            f"库存成本：约 {_format_money(overview.kpis.inventory_value)}",
            f"待处理单据：{overview.kpis.pending_documents} 个",
            f"未结清金额：{_format_money(overview.kpis.unsettled_amount)}",
        ]
        if overview.kpis.low_stock_models or overview.kpis.out_of_stock_models:
            lines.extend(
                [
                    "库存风险：",
                    f"- 低库存车型：{overview.kpis.low_stock_models} 个",
                    f"- 缺货车型：{overview.kpis.out_of_stock_models} 个",
                ]
            )
        if overview.todo_items:
            lines.append("")
            lines.append("待处理事项：")
            for item in overview.todo_items[:6]:
                lines.append(f"- {item.label}：{item.count}")
        if overview.risk_items:
            lines.append("")
            lines.append("库存风险车型：")
            for item in overview.risk_items[:4]:
                lines.append(f"- {item.vehicle_name}：{item.status_label}")
        return "\n".join(lines)


def _format_money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))} 元"


def _format_trend_answer(*, title: str, points: list[DashboardTrendPointOut]) -> str:
    if not points:
        return f"{title}：暂无数据。"
    lines = [f"{title}："]
    for item in points:
        lines.append(
            f"- {item.label}：收入 {_format_money(item.income)}，"
            f"支出 {_format_money(item.expense)}，净收入 {_format_money(item.net)}"
        )
    latest = points[-1]
    previous = points[-2] if len(points) >= 2 else None
    if previous is not None:
        diff = latest.net - previous.net
        direction = "增加" if diff > 0 else "减少" if diff < 0 else "持平"
        lines.append(f"最新一期净收入较上一期{direction}：{_format_money(abs(diff))}。")
    return "\n".join(lines)
