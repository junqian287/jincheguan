from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.domain.navigation import NavigationItemOrder
from app.modules.identity.domain.user import User
from app.modules.admin.contracts.navigation import (
    NAVIGATION_ITEM_OPTIONS,
    NavigationItemOrderItem,
    NavigationItemOrderUpdateItem,
)


class NavigationService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def list_navigation_orders(self) -> list[NavigationItemOrderItem]:
        await self._ensure_navigation_orders()
        result = await self.db.execute(
            select(NavigationItemOrder)
            .where(NavigationItemOrder.owner_user_id == self.current_user.id)
            .order_by(NavigationItemOrder.sort_order, NavigationItemOrder.key)
        )
        rows = list(result.scalars().all())
        return [
            NavigationItemOrderItem(key=row.key, label=row.label, sort_order=row.sort_order)
            for row in rows
        ]

    async def update_navigation_orders(
        self, items: list[NavigationItemOrderUpdateItem]
    ) -> list[NavigationItemOrderItem]:
        await self._ensure_navigation_orders()
        payload_by_key = {item.key: item.sort_order for item in items}
        if set(payload_by_key) != {key for key, _ in NAVIGATION_ITEM_OPTIONS}:
            raise ValueError("导航顺序配置不完整")

        result = await self.db.execute(
            select(NavigationItemOrder).where(
                NavigationItemOrder.owner_user_id == self.current_user.id
            )
        )
        rows = {row.key: row for row in result.scalars().all()}
        for key, sort_order in payload_by_key.items():
            rows[key].sort_order = sort_order

        await self.db.flush()
        return await self.list_navigation_orders()

    async def _ensure_navigation_orders(self) -> None:
        result = await self.db.execute(
            select(NavigationItemOrder).where(
                NavigationItemOrder.owner_user_id == self.current_user.id
            )
        )
        rows = {row.key: row for row in result.scalars().all()}
        changed = False
        valid_keys = {key for key, _ in NAVIGATION_ITEM_OPTIONS}

        obsolete_keys = [key for key in rows if key not in valid_keys]
        if obsolete_keys:
            await self.db.execute(
                delete(NavigationItemOrder).where(
                    NavigationItemOrder.owner_user_id == self.current_user.id,
                    NavigationItemOrder.key.in_(obsolete_keys),
                )
            )
            rows = {key: row for key, row in rows.items() if key in valid_keys}
            changed = True

        next_missing_sort_order = (
            max((row.sort_order for row in rows.values()), default=-1) + 1
            if rows
            else 0
        )
        for index, (key, label) in enumerate(NAVIGATION_ITEM_OPTIONS):
            existing = rows.get(key)
            if existing is None:
                self.db.add(
                    NavigationItemOrder(
                        owner_user_id=self.current_user.id,
                        key=key,
                        label=label,
                        sort_order=index if not rows else next_missing_sort_order,
                    )
                )
                if rows:
                    next_missing_sort_order += 1
                changed = True
                continue
            if existing.label != label:
                existing.label = label
                changed = True
            if existing.sort_order != index and existing.sort_order >= len(NAVIGATION_ITEM_OPTIONS):
                existing.sort_order = index
                changed = True

        if changed:
            await self.db.flush()
