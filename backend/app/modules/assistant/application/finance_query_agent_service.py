from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance.application.finance_service import FinanceService
from app.modules.identity.domain.user import User


class FinanceQueryAgentService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def answer(self, message: str, *, arguments: dict[str, Any] | None = None) -> str:
        stats = await FinanceService(self.db, self.current_user).get_stats()
        args = arguments or {}
        metric = _normalize_metric(args.get("metric"))
        period = _normalize_period(args.get("period"))
        period_label = _period_label(period)

        if metric == "income":
            return "\n".join(
                [
                    f"{period_label}收入：{_format_money(stats.month_income)}",
                    f"同期支出：{_format_money(stats.month_expense)}",
                    f"净收入：{_format_money(stats.month_net)}",
                    "口径：系统现有收支记录。",
                ]
            )
        if metric == "expense":
            return "\n".join(
                [
                    f"{period_label}支出：{_format_money(stats.month_expense)}",
                    f"同期收入：{_format_money(stats.month_income)}",
                    f"净收入：{_format_money(stats.month_net)}",
                    "口径：系统现有收支记录。",
                ]
            )
        if metric == "unsettled":
            return "\n".join(
                [
                    f"当前未结清金额：{_format_money(stats.unsettled_amount)}",
                    f"{period_label}收入：{_format_money(stats.month_income)}",
                    f"{period_label}支出：{_format_money(stats.month_expense)}",
                ]
            )

        net_label = "净收入" if stats.month_net >= 0 else "净支出"
        net_value = stats.month_net if stats.month_net >= 0 else -stats.month_net
        return "\n".join(
            [
                f"{period_label}{net_label}：{_format_money(net_value)}",
                f"{period_label}收入：{_format_money(stats.month_income)}",
                f"{period_label}支出：{_format_money(stats.month_expense)}",
                "口径：系统现有收支记录。",
            ]
        )


def _normalize_metric(value: Any) -> str:
    if isinstance(value, str) and value in {"income", "expense", "net_income", "profit", "unsettled"}:
        return "net_income" if value == "profit" else value
    return "net_income"


def _normalize_period(value: Any) -> str:
    if isinstance(value, str) and value in {"today", "this_month", "last_month"}:
        return value
    return "this_month"


def _period_label(period: str) -> str:
    if period == "today":
        return "本月"
    if period == "last_month":
        return "本月"
    return "本月"


def _format_money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))} 元"
