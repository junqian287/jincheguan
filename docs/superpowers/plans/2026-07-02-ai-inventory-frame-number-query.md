# AI Inventory Frame Number Query Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the AI assistant answer inventory count and available frame-number questions for a model, optionally filtered by color.

**Architecture:** Keep the assistant read-only. The model understanding layer extracts structured fields (`intent`, `subject`, `color`, `inventory_query_kind`) from natural language, then the inventory service resolves real catalog candidates and reads stock/frame numbers from database truth. The LLM may identify what the user asked for, but never supplies stock counts or frame numbers.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, pytest, existing `Vehicle` / `VehicleSKU` / `VehicleUnit` catalog and inventory data.

---

## Product Scope

Supported examples:

- `开拓者有哪些车架号？`
- `把开拓者所有车架号列出来`
- `开拓者红色的车架号有哪些？`
- `红色开拓者还有几辆？`
- `开拓者黑色库存多少？`

Rules:

- Frame-number answers only include `vehicle_units.status = "in_stock"` records.
- Color-filtered questions must filter both stock count and frame-number output by SKU color.
- If one model matches, answer directly.
- If multiple model candidates match, list candidates and ask the user to confirm.
- If SKU stock is positive but no available `VehicleUnit` rows exist, explicitly say stock exists but available frame-number ledger is missing.
- Do not expose costs, purchase prices, or non-inventory details.

## File Structure

- Modify `backend/app/modules/assistant/application/query_understanding_service.py`
  - Extend `AssistantUnderstanding` with `color` and `inventory_query_kind`.
  - Update LLM prompt JSON schema and local fallback extraction.
- Modify `backend/app/modules/assistant/application/query_service.py`
  - Pass `decision.query_text`, `decision.color`, and `decision.inventory_query_kind` into inventory lookup.
  - Add these normalized fields to audit detail.
- Modify `backend/app/modules/assistant/application/inventory_query_agent_service.py`
  - Add explicit `color` and `include_available_frame_numbers` inputs to inventory lookup.
  - Keep color matching centralized in this service.
  - Format frame-number answers with color and warehouse context.
- Modify `backend/tests/modules/assistant/test_readonly_assistant.py`
  - Add inventory fixture helper for vehicle, SKU, and in-stock/out-stock frame ledger rows.
  - Add regression tests for model-level frame-number and color-filtered count queries.
- Modify `docs/AI_LOG.md`
  - Record scope, files, verification, and remaining limits after implementation.

## Task 1: Add Tests For Frame-Number Queries

**Files:**
- Modify: `backend/tests/modules/assistant/test_readonly_assistant.py`

- [ ] **Step 1: Add imports needed for frame-ledger fixtures**

Add:

```python
from datetime import datetime, timezone

from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit
```

Keep the existing `StockInOrder` import de-duplicated.

- [ ] **Step 2: Add a helper that creates a vehicle with colored SKUs and vehicle units**

Append before `_stock_in_order_count`:

```python
async def _seed_vehicle_with_units(
    db_session: AsyncSession,
    *,
    model_name: str = "开拓者",
) -> Vehicle:
    vehicle = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name=model_name,
        model_name_normalized=model_name,
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()

    red_sku = VehicleSKU(vehicle_id=vehicle.id, color="红色", stock=2)
    black_sku = VehicleSKU(vehicle_id=vehicle.id, color="黑色", stock=1)
    db_session.add_all([red_sku, black_sku])
    await db_session.flush()

    inbound_at = datetime(2026, 7, 2, 9, 0, tzinfo=timezone.utc)
    db_session.add_all(
        [
            VehicleUnit(
                frame_number="KTZRED000000001",
                vehicle_id=vehicle.id,
                sku_id=red_sku.id,
                order_no="RK-KTZ-001",
                vehicle_name=model_name,
                sku_color="红色",
                warehouse_name="主仓库",
                inbound_at=inbound_at,
                status="in_stock",
            ),
            VehicleUnit(
                frame_number="KTZRED000000002",
                vehicle_id=vehicle.id,
                sku_id=red_sku.id,
                order_no="RK-KTZ-001",
                vehicle_name=model_name,
                sku_color="红色",
                warehouse_name="主仓库",
                inbound_at=inbound_at,
                status="in_stock",
            ),
            VehicleUnit(
                frame_number="KTZBLK000000001",
                vehicle_id=vehicle.id,
                sku_id=black_sku.id,
                order_no="RK-KTZ-001",
                vehicle_name=model_name,
                sku_color="黑色",
                warehouse_name="主仓库",
                inbound_at=inbound_at,
                status="in_stock",
            ),
            VehicleUnit(
                frame_number="KTZOLD000000001",
                vehicle_id=vehicle.id,
                sku_id=red_sku.id,
                order_no="RK-KTZ-OLD",
                vehicle_name=model_name,
                sku_color="红色",
                warehouse_name="主仓库",
                inbound_at=inbound_at,
                status="out_stock",
            ),
        ]
    )
    await db_session.flush()
    return vehicle
```

- [ ] **Step 3: Add failing test for all available frame numbers**

Add:

```python
@pytest.mark.asyncio
async def test_assistant_inventory_query_lists_all_available_frame_numbers(
    client: AsyncClient,
    db_session: AsyncSession,
):
    await _seed_vehicle_with_units(db_session)

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "开拓者所有车架号列出来"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "开拓者 当前库存 3 辆" in body["message"]
    assert "KTZRED000000001" in body["message"]
    assert "KTZRED000000002" in body["message"]
    assert "KTZBLK000000001" in body["message"]
    assert "KTZOLD000000001" not in body["message"]
    assert "红色" in body["message"]
    assert "黑色" in body["message"]
```

- [ ] **Step 4: Add failing test for color-filtered frame numbers**

Add:

```python
@pytest.mark.asyncio
async def test_assistant_inventory_query_lists_color_filtered_frame_numbers(
    client: AsyncClient,
    db_session: AsyncSession,
):
    await _seed_vehicle_with_units(db_session)

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "红色开拓者有哪些车架号"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "开拓者 当前库存 2 辆" in body["message"]
    assert "KTZRED000000001" in body["message"]
    assert "KTZRED000000002" in body["message"]
    assert "KTZBLK000000001" not in body["message"]
```

- [ ] **Step 5: Add failing test for color-filtered stock count**

Add:

```python
@pytest.mark.asyncio
async def test_assistant_inventory_query_counts_color_filtered_stock(
    client: AsyncClient,
    db_session: AsyncSession,
):
    await _seed_vehicle_with_units(db_session)

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "红色开拓者还有几辆"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "开拓者 当前库存 2 辆" in body["message"]
    assert "明细：红色 2 辆" in body["message"]
    assert "黑色" not in body["message"]
    assert "KTZRED000000001" not in body["message"]
```

- [ ] **Step 6: Run tests and verify they fail for the right reason**

Run:

```bash
backend/.venv/bin/python -m pytest backend/tests/modules/assistant/test_readonly_assistant.py -q
```

Expected: new tests fail because the assistant does not yet request `include_available_frame_numbers` or pass explicit color fields through structured understanding.

## Task 2: Extend Query Understanding

**Files:**
- Modify: `backend/app/modules/assistant/application/query_understanding_service.py`

- [ ] **Step 1: Extend `AssistantUnderstanding`**

Change the dataclass to:

```python
@dataclass(frozen=True)
class AssistantUnderstanding:
    intent: AssistantIntent
    tool_name: str | None
    summary: str
    query_text: str | None = None
    color: str | None = None
    inventory_query_kind: str = "stock_count"
    source: str = "local"
    model: str = "local-fallback"
    provider: str = "local"
```

Accepted `inventory_query_kind` values for this iteration:

- `"stock_count"`
- `"frame_numbers"`

- [ ] **Step 2: Update model prompt schema**

Replace the prompt schema sentence with:

```python
"只输出 JSON，字段为：intent、subject、color、inventory_query_kind、summary。\n"
```

Add:

```python
"color 是用户指定的颜色，例如红色、黑色、蓝色；没有则返回 null。\n"
"inventory_query_kind 只能是 stock_count 或 frame_numbers；用户问车架号、车架号列表、所有车架号时返回 frame_numbers，其余库存数量问题返回 stock_count。\n"
"示例：红色开拓者有哪些车架号 => {\"intent\":\"inventory_query\",\"subject\":\"开拓者\",\"color\":\"红色\",\"inventory_query_kind\":\"frame_numbers\",\"summary\":\"inventory_frame_numbers\"}\n"
"示例：红色开拓者还有几辆 => {\"intent\":\"inventory_query\",\"subject\":\"开拓者\",\"color\":\"红色\",\"inventory_query_kind\":\"stock_count\",\"summary\":\"inventory_count\"}\n"
```

- [ ] **Step 3: Parse new model payload fields**

Inside `_understanding_from_payload`, add:

```python
color = _coerce_optional_text(payload.get("color"))
raw_kind = _coerce_optional_text(payload.get("inventory_query_kind")) or "stock_count"
inventory_query_kind = raw_kind if raw_kind in {"stock_count", "frame_numbers"} else "stock_count"
```

Return:

```python
return AssistantUnderstanding(
    intent=intent,
    tool_name=_tool_name_for_intent(intent),
    summary=summary,
    query_text=subject,
    color=color,
    inventory_query_kind=inventory_query_kind,
    source=source,
    model=model,
    provider=provider,
)
```

- [ ] **Step 4: Add local color extraction**

Add:

```python
def _extract_color_subject(message: str, vehicles: list[Vehicle]) -> str | None:
    normalized_message = _normalize_match_text(message)
    colors: set[str] = set()
    for vehicle in vehicles:
        for sku in vehicle.skus:
            color = (sku.color or "").strip()
            if color:
                colors.add(color)
    matches = [
        color
        for color in colors
        if _normalize_match_text(color).replace("色", "") in normalized_message
    ]
    matches.sort(key=lambda item: len(_normalize_match_text(item)), reverse=True)
    return matches[0] if matches else None
```

Update `_load_vehicle_catalog` to include SKUs:

```python
from sqlalchemy.orm import selectinload
...
.options(selectinload(Vehicle.skus))
```

- [ ] **Step 5: Add local query kind detection**

Add:

```python
def _inventory_query_kind(message: str) -> str:
    return "frame_numbers" if any(term in message for term in ("车架号", "车架", "架号")) else "stock_count"
```

- [ ] **Step 6: Include color and kind in local inventory understanding**

In `_understand_locally`, after loading `catalog_subject`, load catalog once and compute:

```python
vehicles = await self._load_vehicle_catalog()
catalog_subject = self._extract_catalog_subject_from_vehicles(message, vehicles)
color = _extract_color_subject(message, vehicles)
```

Then return inventory understanding with:

```python
return AssistantUnderstanding(
    intent="inventory_query",
    tool_name="inventory_query.answer_lookup",
    summary="inventory_query",
    query_text=catalog_subject or message,
    color=color,
    inventory_query_kind=_inventory_query_kind(message),
)
```

Do not run two catalog queries for the same local understanding pass.

## Task 3: Pass Structured Fields Into Inventory Lookup

**Files:**
- Modify: `backend/app/modules/assistant/application/query_service.py`

- [ ] **Step 1: Pass color and frame-number flag**

Change the inventory branch to:

```python
answer = await self.inventory_query.answer_lookup(
    query=decision.query_text or normalized_message,
    scope="filtered",
    color=decision.color,
    include_available_frame_numbers=decision.inventory_query_kind == "frame_numbers",
)
```

- [ ] **Step 2: Record normalized fields in audit logs**

Add to `decision` detail:

```python
"color": decision.color,
"inventory_query_kind": decision.inventory_query_kind,
```

Change normalized tool arguments to:

```python
"normalized_arguments": {
    "message": message,
    "query_text": decision.query_text,
    "color": decision.color,
    "inventory_query_kind": decision.inventory_query_kind,
},
"final_arguments": {
    "message": decision.query_text or message,
    "color": decision.color,
    "include_available_frame_numbers": decision.inventory_query_kind == "frame_numbers",
},
```

## Task 4: Support Explicit Color In Inventory Service

**Files:**
- Modify: `backend/app/modules/assistant/application/inventory_query_agent_service.py`

- [ ] **Step 1: Extend `answer_lookup` signature**

Change:

```python
async def answer_lookup(
    self,
    *,
    query: str | None,
    scope: str = "filtered",
    include_available_frame_numbers: bool = False,
) -> str:
```

to:

```python
async def answer_lookup(
    self,
    *,
    query: str | None,
    scope: str = "filtered",
    color: str | None = None,
    include_available_frame_numbers: bool = False,
) -> str:
```

- [ ] **Step 2: Prefer explicit color over query-extracted color**

Change:

```python
color_filter = _extract_known_color_filter(normalized_query, vehicles) if normalized_query else None
```

to:

```python
explicit_color = _normalize_optional_inventory_text(color)
color_filter = explicit_color or (_extract_known_color_filter(normalized_query, vehicles) if normalized_query else None)
```

- [ ] **Step 3: Improve frame-number answer formatting**

Update `_format_available_frame_numbers_answer` so the single-match header stays:

```python
lines = [f"{item.model_name} 当前库存 {item.total_stock} 辆。"]
```

For each color row, output color first:

```python
available_lines.append(f"{label}：{len(units)} 个可销售车架号：{frame_text}{suffix}")
```

This is already close to existing behavior; keep it, but confirm test expectations include color text through `label`.

- [ ] **Step 4: Keep non-frame-number stock count clean**

Do not include `VehicleUnit.frame_number` values when `include_available_frame_numbers=False`.

## Task 5: Verification And Docs

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Run assistant tests**

Run:

```bash
backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q
```

Expected: all assistant tests pass.

- [ ] **Step 2: Run whitespace check**

Run:

```bash
git diff --check -- backend/app/modules/assistant/application/query_understanding_service.py backend/app/modules/assistant/application/query_service.py backend/app/modules/assistant/application/inventory_query_agent_service.py backend/tests/modules/assistant/test_readonly_assistant.py docs/AI_LOG.md
```

Expected: no output and exit 0.

- [ ] **Step 3: Optional local HTTP verification**

If backend is running on port 8001, login with local test account and verify:

```bash
# Question: 开拓者所有车架号列出来
# Expected intent: inventory_query
# Expected message contains available in-stock frame numbers and excludes out-stock frame numbers.

# Question: 红色开拓者有哪些车架号
# Expected message only contains red frame numbers.

# Question: 红色开拓者还有几辆
# Expected message contains red stock count and no frame numbers.
```

- [ ] **Step 4: Update AI_LOG**

Append:

```markdown
## 2026-07-02 HH:MM +08:00

- 范围：AI助手库存车架号查询
- 做了什么：查询理解层新增颜色和库存查询类型；支持车型全部可销售车架号、指定颜色车架号、指定颜色库存数量；库存和车架号仍从数据库读取，多候选车型要求用户确认。
- 关键文件：`backend/app/modules/assistant/application/query_understanding_service.py`、`backend/app/modules/assistant/application/query_service.py`、`backend/app/modules/assistant/application/inventory_query_agent_service.py`、`backend/tests/modules/assistant/test_readonly_assistant.py`
- 验证：运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`、`git diff --check -- <本轮相关文件>`。
- 遗留：本轮只输出在库可销售车架号；如要查已出库或历史车架号，需要单独设计“车辆状态/历史流转”查询。
```

## Self-Review

- Spec coverage:
  - `开拓者所有车架号` covered by Task 1 test and Task 4 service flag.
  - `指定颜色的开拓者车架号` covered by explicit color extraction and color-filtered frame-number test.
  - `指定颜色的车辆库存数量` covered by explicit color extraction and count test.
  - Multi-candidate protection remains covered by existing ambiguous model test.
- Placeholder scan: no `TBD`, `TODO`, or “write tests for above” placeholders remain.
- Type consistency:
  - `AssistantUnderstanding.color` and `AssistantUnderstanding.inventory_query_kind` are defined in Task 2 and consumed in Task 3.
  - `InventoryQueryAgentService.answer_lookup(color=..., include_available_frame_numbers=...)` is defined in Task 4 and called in Task 3.
