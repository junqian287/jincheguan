# AI Vehicle Status Frame Query Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 AI 在单句查询里根据车架号查询车辆交付状态，例如“L6T... 现在到哪一步了？”能返回当前是待送验、等待验回、待选号、已完成等步骤。

**Architecture:** 不恢复跨轮上下文记忆。每条消息独立理解：当前句子里同时出现真实车架号和“状态/步骤/进度/验车/上牌/交付”等词时，路由到现有 `VehicleStatusService`；当前句子问库存或“车架号给我”时仍走库存工具。车辆状态结果只读现有 `vehicle_units`、销售出库、验车任务、选号/上牌字段，不新增业务表。

**Tech Stack:** FastAPI 后端、SQLAlchemy AsyncSession、Pydantic contracts、pytest + httpx AsyncClient。

---

## Current Facts

- 车辆状态服务已存在：`backend/app/modules/reporting/application/vehicle_status_service.py`。
- AI 车辆状态入口已存在：`BusinessQueryAgentService.answer_vehicle_status()` 调用 `VehicleStatusService.list_vehicle_status(search=query)`。
- `VehicleStatusService` 只统计 `VehicleUnit.status == "out_stock"` 的车辆。仍在库车辆应该回答库存，不属于交付状态流。
- 状态步骤由现有服务计算，关键步骤为：
  - `payment`：付款
  - `profile`：资料
  - `inspection_dispatch`：送验
  - `inspection_return`：验回
  - `plate_selection`：选号
  - `completion`：完成
- 当前风险点：`query_understanding_service.py` 里 `_understand_deterministically()` 对车架号类问题优先判成 `inventory_query`，会挡住“车架号 + 到哪一步”的车辆状态问题。

---

## File Structure

- Modify: `backend/app/modules/assistant/application/query_understanding_service.py`
  - 负责把“真实车架号 + 状态/步骤词”判为 `vehicle_status_query`。
  - 继续把“车型 + 车架号给我”判为库存车架号查询。

- Modify: `backend/app/modules/assistant/application/business_query_agent_service.py`
  - 保留现有 `VehicleStatusService` 查询。
  - 对单个精确车架号结果返回更像人话的单车状态回答。

- Modify: `backend/tests/modules/assistant/test_readonly_assistant.py`
  - 增加 AI 按车架号查交付状态测试。
  - 增加“车架号 + 库存问题”仍走库存测试，防止意图冲突。

- Modify: `docs/AI_LOG.md`
  - 记录本轮 AI 状态查询能力变更。

---

### Task 1: Add Failing Tests For VIN Status Queries

**Files:**
- Modify: `backend/tests/modules/assistant/test_readonly_assistant.py`

- [ ] **Step 1: Add imports for status fixture rows**

Add these imports near the existing domain imports:

```python
from app.modules.inspection.domain.vehicle_inspection_task import (
    VehicleInspectionTask,
    VehicleInspectionTaskItem,
)
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.sales.domain.stock_out import StockOutOrder
```

- [ ] **Step 2: Add a helper that creates an outbound vehicle currently waiting for inspection return**

Add this helper near the existing `_create_vehicle_with_available_unit` helper:

```python
async def _create_outbound_vehicle_waiting_for_inspection_return(
    db_session: AsyncSession,
    *,
    frame_number: str,
    model_name: str = "开拓者2-110-405D5标准版",
    color: str = "星河灰",
) -> None:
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

    sku = VehicleSKU(vehicle_id=vehicle.id, color=color, stock=0)
    db_session.add(sku)
    customer = Counterparty(
        owner_user_id=OWNER_USER_ID,
        subject_type="个人",
        name="AI状态查询客户",
        roles=["客户"],
        phone="13900001111",
        id_card_front_key=f"tenants/{OWNER_USER_ID}/counterparty-attachments/ai-status-front.jpg",
        id_card_back_key=f"tenants/{OWNER_USER_ID}/counterparty-attachments/ai-status-back.jpg",
        status="启用",
    )
    site = Counterparty(
        owner_user_id=OWNER_USER_ID,
        subject_type="企业",
        name="AI状态查询检测场",
        roles=["检测场"],
        status="启用",
    )
    inspector = Counterparty(
        owner_user_id=OWNER_USER_ID,
        subject_type="个人",
        name="AI状态查询检测人",
        roles=["检测人"],
        phone="13900002222",
        status="启用",
    )
    db_session.add_all([sku, customer, site, inspector])
    await db_session.flush()

    order = StockOutOrder(
        owner_user_id=OWNER_USER_ID,
        order_no="AI-STATUS-OUT",
        status="已出库",
        outbound_type="零售",
        customer_name=customer.name,
        total_vehicle_types=1,
        total_quantity=1,
        total_amount=4399,
        received_amount=4399,
    )
    db_session.add(order)
    await db_session.flush()

    task = VehicleInspectionTask(
        owner_user_id=OWNER_USER_ID,
        task_no="AI-INSPECT-001",
        inspection_site_id=site.id,
        inspector_id=inspector.id,
        status="scheduled",
    )
    db_session.add(task)
    await db_session.flush()

    unit = VehicleUnit(
        frame_number=frame_number,
        vehicle_id=vehicle.id,
        sku_id=sku.id,
        order_id=None,
        order_no="AI-STATUS-IN",
        source_order_type="stock_in",
        source_order_id=None,
        source_order_no="AI-STATUS-IN",
        vehicle_name=vehicle.model_name,
        sku_color=sku.color,
        supplier_name="测试供应商",
        handler_name="测试员",
        warehouse_name="主仓库",
        inbound_at=datetime.now(timezone.utc),
        status="out_stock",
        outbound_order_id=order.id,
        outbound_order_no=order.order_no,
        outbound_type="零售",
        customer_name=customer.name,
        outbound_at=datetime.now(timezone.utc),
        owner_counterparty_id=customer.id,
        needs_plate=False,
        needs_inspection=True,
        inspection_status="scheduled",
        plate_status="na",
        current_inspection_task_id=task.id,
    )
    db_session.add(unit)
    await db_session.flush()

    db_session.add(
        VehicleInspectionTaskItem(
            task_id=task.id,
            frame_number=frame_number,
            result="pending",
        )
    )
    await db_session.flush()
```

- [ ] **Step 3: Add the failing AI status test**

Add this test:

```python
@pytest.mark.asyncio
async def test_assistant_vehicle_status_query_uses_frame_number_for_current_step(
    client: AsyncClient,
    db_session: AsyncSession,
):
    frame_number = "L6TSTATUS000001"
    await _create_outbound_vehicle_waiting_for_inspection_return(
        db_session,
        frame_number=frame_number,
    )

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": f"{frame_number} 现在到什么步骤了？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "vehicle_status_query"
    assert frame_number in body["message"]
    assert "等待验回" in body["message"]
    assert "库存" not in body["message"]
```

- [ ] **Step 4: Add the inventory conflict test**

Add this test to ensure VIN inventory questions still use inventory:

```python
@pytest.mark.asyncio
async def test_assistant_frame_number_inventory_question_still_uses_inventory_tool(
    client: AsyncClient,
    db_session: AsyncSession,
):
    frame_number = "L6TSTATUS000002"
    await _create_outbound_vehicle_waiting_for_inspection_return(
        db_session,
        frame_number=frame_number,
    )

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": f"{frame_number} 还在库存里吗？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "已经出库" in body["message"]
    assert frame_number in body["message"]
```

- [ ] **Step 5: Run tests to verify they fail**

Run:

```bash
backend/.venv/bin/python -m pytest \
  backend/tests/modules/assistant/test_readonly_assistant.py::test_assistant_vehicle_status_query_uses_frame_number_for_current_step \
  backend/tests/modules/assistant/test_readonly_assistant.py::test_assistant_frame_number_inventory_question_still_uses_inventory_tool \
  -q
```

Expected before implementation:

```text
FAILED ... body["intent"] == "vehicle_status_query"
```

The first test should fail because the current deterministic layer routes the VIN to `inventory_query`.

---

### Task 2: Route VIN + Status Words To Vehicle Status Query

**Files:**
- Modify: `backend/app/modules/assistant/application/query_understanding_service.py`

- [ ] **Step 1: Import the shared VIN normalizer**

Add:

```python
from app.modules.procurement.application.vin_ocr_service import normalize_frame_number_candidate
```

- [ ] **Step 2: Add explicit status and inventory phrase sets**

Near the existing term tuples, add:

```python
_FRAME_STATUS_TERMS = (
    "到哪一步",
    "到什么步骤",
    "什么步骤",
    "当前步骤",
    "现在步骤",
    "进度",
    "流程",
    "状态",
    "验车",
    "送验",
    "验回",
    "上牌",
    "选号",
    "交付",
)
_FRAME_INVENTORY_TERMS = (
    "库存",
    "在库",
    "库里",
    "仓库",
    "还有",
    "有没有",
    "有货",
    "在哪里",
    "在哪",
)
```

- [ ] **Step 3: Add helpers for exact VIN detection and routing**

Add these helpers near `_looks_like_frame_number_inventory_request`:

```python
def _extract_frame_number_subject(message: str) -> str | None:
    candidate = normalize_frame_number_candidate(message)
    if not candidate or len(candidate) < 10:
        return None
    if not re.search(r"[A-Z]", candidate) or not re.search(r"\d", candidate):
        return None
    return candidate


def _looks_like_frame_number_status_request(message: str) -> bool:
    if _extract_frame_number_subject(message) is None:
        return False
    return _contains_any(message, _FRAME_STATUS_TERMS)


def _looks_like_frame_number_inventory_request(message: str) -> bool:
    upper = message.upper()
    has_frame_word = "车架号" in message or "车架" in message or "VIN" in upper
    frame_number = _extract_frame_number_subject(message)
    if frame_number is not None:
        return _contains_any(message, _FRAME_INVENTORY_TERMS)
    return has_frame_word
```

Replace the existing `_looks_like_frame_number_inventory_request()` function with the version above.

- [ ] **Step 4: Update deterministic routing order**

Change `_understand_deterministically()` to:

```python
async def _understand_deterministically(self, message: str) -> AssistantUnderstanding | None:
    frame_number = _extract_frame_number_subject(message)
    if frame_number is not None and _looks_like_frame_number_status_request(message):
        return AssistantUnderstanding(
            intent="vehicle_status_query",
            tool_name="business_query.answer_vehicle_status",
            summary="vehicle_status_frame_query",
            query_text=frame_number,
        )
    if not _looks_like_frame_number_inventory_request(message):
        return None
    catalog_subject = await self._extract_catalog_subject(message)
    return AssistantUnderstanding(
        intent="inventory_query",
        tool_name="inventory_query.answer_lookup",
        summary="inventory_frame_number_query",
        query_text=frame_number or catalog_subject or message,
    )
```

- [ ] **Step 5: Run the two focused tests**

Run:

```bash
backend/.venv/bin/python -m pytest \
  backend/tests/modules/assistant/test_readonly_assistant.py::test_assistant_vehicle_status_query_uses_frame_number_for_current_step \
  backend/tests/modules/assistant/test_readonly_assistant.py::test_assistant_frame_number_inventory_question_still_uses_inventory_tool \
  -q
```

Expected:

```text
2 passed
```

---

### Task 3: Improve Single-VIN Vehicle Status Answer

**Files:**
- Modify: `backend/app/modules/assistant/application/business_query_agent_service.py`

- [ ] **Step 1: Add a helper to detect exact VIN queries**

Add near the bottom helper functions:

```python
def _looks_like_exact_frame_number(value: str | None) -> bool:
    if not value:
        return False
    compact = re.sub(r"[^0-9A-Za-z]", "", value).upper()
    return len(compact) >= 10 and bool(re.search(r"[A-Z]", compact)) and bool(re.search(r"\d", compact))
```

- [ ] **Step 2: Add compact single-vehicle formatting**

Add this helper near `answer_vehicle_status()` or near other formatting helpers:

```python
def _format_single_vehicle_status_answer(item) -> str:
    current_step = next((step_item for step_item in item.steps if step_item.key == item.current_step_key), None)
    step_text = current_step.summary if current_step else "流程已完成或暂无待处理步骤"
    lines = [
        f"{item.vehicle_name or '未知车型'} {item.sku_color or '未记录颜色'}，车架号 {item.frame_number}。",
        f"当前步骤：{step_text}。",
    ]
    if current_step and current_step.detail:
        lines.append(f"说明：{current_step.detail}。")
    if item.outbound_order_no:
        lines.append(f"出库单：{item.outbound_order_no}。")
    if item.customer_name:
        lines.append(f"客户：{item.customer_name}。")
    return "\n".join(lines)
```

- [ ] **Step 3: Use compact formatting for exact VIN queries**

Update `answer_vehicle_status()` after the empty-response branch:

```python
if response.total == 1 and _looks_like_exact_frame_number(query):
    return _format_single_vehicle_status_answer(response.items[0])
```

Keep the existing multi-row formatting for non-exact searches.

- [ ] **Step 4: Run the focused status test**

Run:

```bash
backend/.venv/bin/python -m pytest \
  backend/tests/modules/assistant/test_readonly_assistant.py::test_assistant_vehicle_status_query_uses_frame_number_for_current_step \
  -q
```

Expected:

```text
1 passed
```

---

### Task 4: Full Assistant Verification And Documentation

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Run assistant tests**

Run:

```bash
backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q
```

Expected:

```text
all assistant tests passed
```

- [ ] **Step 2: Run whitespace diff check**

Run:

```bash
git diff --check -- \
  backend/app/modules/assistant/application/query_understanding_service.py \
  backend/app/modules/assistant/application/business_query_agent_service.py \
  backend/tests/modules/assistant/test_readonly_assistant.py \
  docs/AI_LOG.md
```

Expected: no output, exit code 0.

- [ ] **Step 3: Append AI log entry**

Append:

```markdown
## 2026-07-02 HH:mm +08:00

- 范围：AI助手按车架号查询车辆状态
- 做了什么：当前句子包含真实车架号且询问状态、步骤、进度、验车或上牌时，AI 路由到车辆状态查询；库存类车架号问题仍走库存查询；单个车架号状态结果返回当前步骤、说明、出库单和客户。
- 关键文件：`backend/app/modules/assistant/application/query_understanding_service.py`、`backend/app/modules/assistant/application/business_query_agent_service.py`、`backend/tests/modules/assistant/test_readonly_assistant.py`
- 验证：运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`、`git diff --check -- <本轮相关文件>`。
- 遗留：车辆状态只覆盖已出库并进入交付流程的车辆；仍在库车辆应走库存查询，不返回交付步骤。
```

Replace `HH:mm` with the local current time.

---

## Acceptance Criteria

- `L6TSTATUS000001 现在到什么步骤了？` 返回 `vehicle_status_query`。
- 返回内容包含该车架号、车型颜色、当前步骤，例如 `等待验回`。
- `L6TSTATUS000002 还在库存里吗？` 返回 `inventory_query`，并能说明已出库或在库。
- 不使用上一轮上下文；当前句子没有车架号时，不按上一轮车架号补全。
- 不写入任何业务数据。

---

## 本轮验收标准

1. **车架号 + 状态问题**：输入 `L6TSTATUS000001 现在到什么步骤了？`，接口返回 `intent=vehicle_status_query`。
2. **状态回答内容**：回答里必须包含车架号、车型/颜色、当前步骤；已安排验车但未录验回结果时，当前步骤必须能表达为 `等待验回`。
3. **库存问题不误判**：输入 `L6TSTATUS000002 还在库存里吗？`，接口返回 `intent=inventory_query`，不能被路由成车辆状态。
4. **单句单动作**：本功能不读取上一轮对话上下文；当前句子没有车架号时，不补上一轮车架号。
5. **只读安全**：本功能只查询 `VehicleStatusService` 和库存台账，不新增、不修改、不确认任何业务数据。
6. **回归验证**：`backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q` 必须通过，且本轮相关文件 `git diff --check` 必须通过。

---

## Product Boundary

可实现，但产品边界要固定：

- 支持：用户给出明确车架号，问“现在到哪一步、什么状态、验车到哪了、上牌到哪了、交付进度”。
- 不支持：用户只说“这辆车/他的状态”但当前句子没有车架号或车型。按当前“单句单动作”口径，这类问题应提示用户补充车架号。
- 状态来源：只读现有销售出库后的 `VehicleUnit` 和车辆状态服务。
- 在库车辆：没有交付状态流，只能回答库存状态。
