from __future__ import annotations

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.domain.user import User
from app.modules.reporting.application.dashboard_service import DashboardService


class BusinessOverviewAgentService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def answer(self) -> str:
        overview = await DashboardService(self.db, self.current_user).get_overview()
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
