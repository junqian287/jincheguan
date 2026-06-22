# 套色颜色校验 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 支持真实业务里的套色颜色名，例如 `冰沙绿/奶白`、`冰沙绿／奶白`、`冰沙绿 / 奶白`，并让颜色组和整车 SKU 都能使用。

**Architecture:** 颜色仍然作为一个字符串保存，不改数据库结构。前后端共享同一业务规则：单色沿用现有颜色关键词校验；包含 `/` 或 `／` 的套色只做结构校验，保存前统一规范成半角 `/`，不做颜色语义识别。后端作为最终校验层，前端负责给用户即时反馈和规范化显示。

**Tech Stack:** FastAPI、SQLAlchemy、Pydantic、pytest、Next.js、React、Zod、Node test runner、ESLint。

---

## Scope

本计划只修复套色无法创建和无法用于整车 SKU 的问题。

包含：
- 颜色组创建/更新时允许 `xxx/xxx` 套色。
- 全角 `／` 和分隔符两边空格统一成半角 `/`。
- 整车 SKU 颜色也使用同一规范化逻辑，避免颜色组是 `冰沙绿/奶白`，SKU 传 `冰沙绿／奶白` 时匹配失败。
- 增加后端 API 测试和前端校验单测。
- 更新 `docs/AI_LOG.md`。

不包含：
- 不新增颜色字典表。
- 不改数据库 schema。
- 不做 AI 或词库语义判断。
- 不阻止 `普通款/豪华版` 这种符合 `xxx/xxx` 结构的文本；这是本轮“先通过 xxx/xxx”方案的明确取舍。

## File Map

- Modify: `backend/app/modules/catalog/application/color_group_service.py`
  - 负责颜色名规范化和颜色组写入校验。
- Modify: `backend/app/modules/catalog/application/vehicle_service.py`
  - 负责整车 SKU 颜色规范化、重复判断和颜色组匹配。
- Modify: `backend/tests/modules/catalog/test_color_groups.py`
  - 覆盖颜色组套色创建、规范化、非法结构、重复判断、整车 SKU 使用套色。
- Modify: `frontend/src/features/catalog/color-groups/lib/colorValidation.ts`
  - 负责前端颜色名规范化和校验。
- Create: `frontend/src/features/catalog/color-groups/lib/colorValidation.test.ts`
  - 覆盖前端规范化、合法套色、非法套色结构、单色原行为。
- Modify: `frontend/src/features/catalog/color-groups/components/ColorTagEditor.tsx`
  - 更新错误提示示例，添加颜色时使用规范化值。
- Modify: `docs/AI_LOG.md`
  - 记录本次范围、验证和遗留。

---

### Task 1: Add Backend Failing Tests

**Files:**
- Modify: `backend/tests/modules/catalog/test_color_groups.py`

- [ ] **Step 1: Add API regression tests for dual-tone color groups**

In `backend/tests/modules/catalog/test_color_groups.py`, inside `test_color_group_crud_and_validation`, add this block after the existing `empty_colors_res` assertion and before `duplicate_name_res`:

```python
    dual_tone_res = await client.post(
        "/api/v1/color-groups",
        json={
            "brand": "金彭",
            "name": "套色颜色组",
            "colors": ["冰沙绿/奶白", "普通款/豪华版"],
        },
    )
    assert dual_tone_res.status_code == 201
    assert dual_tone_res.json()["colors"] == ["冰沙绿/奶白", "普通款/豪华版"]

    full_width_slash_res = await client.post(
        "/api/v1/color-groups",
        json={
            "brand": "金彭",
            "name": "全角套色颜色组",
            "colors": ["冰沙绿／奶白", "冰沙绿 / 中国红"],
        },
    )
    assert full_width_slash_res.status_code == 201
    assert full_width_slash_res.json()["colors"] == ["冰沙绿/奶白", "冰沙绿/中国红"]

    duplicate_dual_tone_res = await client.post(
        "/api/v1/color-groups",
        json={
            "brand": "金彭",
            "name": "重复套色颜色组",
            "colors": ["冰沙绿/奶白", "冰沙绿／奶白"],
        },
    )
    assert duplicate_dual_tone_res.status_code == 400
    assert "颜色重复" in duplicate_dual_tone_res.json()["detail"]

    malformed_dual_tone_cases = ["冰沙绿/", "/奶白", "冰沙绿//奶白"]
    for index, color in enumerate(malformed_dual_tone_cases):
        malformed_res = await client.post(
            "/api/v1/color-groups",
            json={
                "brand": "金彭",
                "name": f"非法套色颜色组{index}",
                "colors": [color],
            },
        )
        assert malformed_res.status_code == 400
        assert "不是有效的颜色名称" in malformed_res.json()["detail"]
```

- [ ] **Step 2: Add a vehicle SKU regression test**

In the same file, add this new test after `test_vehicle_colors_must_come_from_selected_group`:

```python
@pytest.mark.asyncio
async def test_vehicle_sku_accepts_normalized_dual_tone_color(client: AsyncClient):
    await create_brand(client, "金彭")

    group_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "套色车颜色组", "colors": ["冰沙绿/奶白"]},
    )
    assert group_res.status_code == 201
    group = group_res.json()

    vehicle_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "整车",
            "brand": "金彭",
            "model_name": "套色测试车",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "color_group_id": group["id"],
            "skus": [{"color": "冰沙绿／奶白"}],
        },
    )
    assert vehicle_res.status_code == 201
    assert vehicle_res.json()["skus"][0]["color"] == "冰沙绿/奶白"
```

- [ ] **Step 3: Run backend test and confirm it fails**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/catalog/test_color_groups.py -q
```

Expected before implementation:

```text
FAILED ... test_color_group_crud_and_validation
FAILED ... test_vehicle_sku_accepts_normalized_dual_tone_color
```

At least one failure should show the current error:

```text
“冰沙绿/奶白”不是有效的颜色名称
```

---

### Task 2: Implement Backend Normalization And Validation

**Files:**
- Modify: `backend/app/modules/catalog/application/color_group_service.py`
- Modify: `backend/app/modules/catalog/application/vehicle_service.py`

- [ ] **Step 1: Add color normalization to ColorGroupService**

In `backend/app/modules/catalog/application/color_group_service.py`, replace the existing `_normalize_colors` and `is_valid_color_name` methods with this implementation:

```python
    @classmethod
    def _normalize_colors(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for value in values:
            color = cls.normalize_color_name(value)
            if not color:
                raise BadRequestError("颜色不能为空")
            if len(color) > 50:
                raise BadRequestError("颜色名称不能超过 50 个字符")
            if not cls.is_valid_color_name(color):
                raise BadRequestError(f"“{color}”不是有效的颜色名称")
            key = color.casefold()
            if key in seen:
                raise BadRequestError(f"颜色重复：{color}")
            seen.add(key)
            normalized.append(color)
        return normalized

    @classmethod
    def normalize_color_name(cls, value: str | None) -> str | None:
        color = cls._normalize_optional_text(value)
        if color is None:
            return None
        color = color.replace("／", "/")
        if "/" not in color:
            return color
        return "/".join(part.strip() for part in color.split("/"))

    @staticmethod
    def _is_single_color_name(value: str) -> bool:
        return all("\u4e00" <= char <= "\u9fff" for char in value) and any(
            keyword in value for keyword in COLOR_KEYWORDS
        )

    @classmethod
    def is_valid_color_name(cls, value: str) -> bool:
        if not value:
            return False
        if "/" not in value:
            return cls._is_single_color_name(value)
        parts = value.split("/")
        return len(parts) >= 2 and all(part for part in parts)
```

This keeps single-color behavior unchanged and makes slash-separated text structural only.

- [ ] **Step 2: Normalize vehicle SKU duplicate checks**

In `backend/app/modules/catalog/application/vehicle_service.py`, replace `_ensure_unique_sku_colors` with:

```python
    @staticmethod
    def _ensure_unique_sku_colors(skus: list) -> None:
        seen: dict[str, str] = {}
        for sku in skus:
            color = ColorGroupService.normalize_color_name(getattr(sku, "color", None)) or ""
            if not color:
                continue
            key = color.casefold()
            if key in seen:
                raise BadRequestError(f"颜色重复：{color}")
            seen[key] = color
```

- [ ] **Step 3: Normalize add_vehicle_sku_color input**

In `add_vehicle_sku_color`, replace:

```python
        normalized_color = self._normalize_required_text(color, "颜色")
```

with:

```python
        normalized_color = ColorGroupService.normalize_color_name(color)
        if not normalized_color:
            raise BadRequestError("请填写颜色")
```

Keep the following `ColorGroupService.is_valid_color_name(normalized_color)` check.

- [ ] **Step 4: Normalize SKU payload colors before matching color groups**

In `_build_sku_payloads`, replace:

```python
            color = self._normalize_optional_text(getattr(sku, "color", None))
```

with:

```python
            color = ColorGroupService.normalize_color_name(getattr(sku, "color", None))
```

This ensures `冰沙绿／奶白` matches a color group that stores `冰沙绿/奶白`.

- [ ] **Step 5: Run backend tests**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/catalog/test_color_groups.py -q
```

Expected:

```text
passed
```

---

### Task 3: Add Frontend Failing Tests

**Files:**
- Create: `frontend/src/features/catalog/color-groups/lib/colorValidation.test.ts`

- [ ] **Step 1: Add frontend tests for normalization and validation**

Create `frontend/src/features/catalog/color-groups/lib/colorValidation.test.ts`:

```typescript
import test from "node:test";
import assert from "node:assert/strict";
import { isValidColorName, normalizeColor } from "./colorValidation";

test("normalizeColor keeps single colors and normalizes dual-tone separators", () => {
  assert.equal(normalizeColor(" 冰沙绿 "), "冰沙绿");
  assert.equal(normalizeColor("冰沙绿／奶白"), "冰沙绿/奶白");
  assert.equal(normalizeColor("冰沙绿 / 奶白"), "冰沙绿/奶白");
});

test("isValidColorName keeps existing single-color behavior", () => {
  assert.equal(isValidColorName("冰沙绿"), true);
  assert.equal(isValidColorName("中国红"), true);
  assert.equal(isValidColorName("普通款"), false);
});

test("isValidColorName allows slash-structured dual-tone text without semantic color checks", () => {
  assert.equal(isValidColorName("冰沙绿/奶白"), true);
  assert.equal(isValidColorName("普通款/豪华版"), true);
});

test("isValidColorName rejects malformed dual-tone structures", () => {
  assert.equal(isValidColorName("冰沙绿/"), false);
  assert.equal(isValidColorName("/奶白"), false);
  assert.equal(isValidColorName("冰沙绿//奶白"), false);
});
```

- [ ] **Step 2: Run frontend test and confirm it fails**

Run:

```bash
cd frontend
npm run test -- --test-name-pattern='color'
```

Expected before implementation:

```text
not ok ... normalizeColor keeps single colors and normalizes dual-tone separators
not ok ... isValidColorName allows slash-structured dual-tone text without semantic color checks
```

---

### Task 4: Implement Frontend Normalization And Validation

**Files:**
- Modify: `frontend/src/features/catalog/color-groups/lib/colorValidation.ts`
- Modify: `frontend/src/features/catalog/color-groups/components/ColorTagEditor.tsx`

- [ ] **Step 1: Replace frontend normalization and validation**

In `frontend/src/features/catalog/color-groups/lib/colorValidation.ts`, replace the current `normalizeColor` and `isValidColorName` functions with:

```typescript
export function normalizeColor(value: string | null | undefined) {
  const normalized = (value ?? "").trim().replaceAll("／", "/");
  if (!normalized.includes("/")) return normalized;
  return normalized
    .split("/")
    .map((part) => part.trim())
    .join("/");
}

function isSingleColorName(value: string) {
  if (!/^[\u4e00-\u9fff]+$/u.test(value)) return false;
  return COLOR_KEYWORDS.some((keyword) => value.includes(keyword));
}

export function isValidColorName(value: string | null | undefined) {
  const normalized = normalizeColor(value);
  if (!normalized) return false;

  if (!normalized.includes("/")) {
    return isSingleColorName(normalized);
  }

  const parts = normalized.split("/");
  return parts.length >= 2 && parts.every((part) => part.length > 0);
}
```

- [ ] **Step 2: Update the user-facing validation message**

In `frontend/src/features/catalog/color-groups/components/ColorTagEditor.tsx`, replace:

```typescript
    return { ok: false, error: "请输入中文颜色名称，例如白色、冰沙绿、冰川蓝" };
```

with:

```typescript
    return { ok: false, error: "请输入颜色名称，例如白色、冰沙绿、冰沙绿/奶白" };
```

Do not change `addColorToList` beyond this unless the implementation reveals it is not using `normalizeColor`. The existing first line already does:

```typescript
  const color = normalizeColor(rawValue);
```

- [ ] **Step 3: Run frontend tests**

Run:

```bash
cd frontend
npm run test -- --test-name-pattern='color'
```

Expected:

```text
ok
```

---

### Task 5: Documentation And Full Verification

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Append AI log entry**

Append this entry to `docs/AI_LOG.md` after the latest entry:

```markdown
## 2026-06-22 15:05 +08:00

- 范围：catalog 颜色组套色校验
- 做了什么：支持 `xxx/xxx` 和 `xxx／xxx` 套色颜色名，保存时统一成半角 `/`；整车 SKU 颜色同步使用规范化逻辑，避免全角斜杠和空格导致颜色组匹配失败。
- 关键文件：`backend/app/modules/catalog/application/color_group_service.py`、`backend/app/modules/catalog/application/vehicle_service.py`、`frontend/src/features/catalog/color-groups/lib/colorValidation.ts`、`frontend/src/features/catalog/color-groups/components/ColorTagEditor.tsx`
- 验证：运行 `cd backend && .venv/bin/python -m pytest tests/modules/catalog/test_color_groups.py tests/modules/catalog/test_vehicles.py -q`、`cd frontend && npm run test -- --test-name-pattern='color'`、`cd frontend && npm run lint`、`git diff --check`。
- 遗留：本轮不做颜色语义识别，符合 `xxx/xxx` 结构的文本都会作为套色通过。
```

If implementation time is not `15:05 +08:00`, replace it with the actual current time from:

```bash
date '+%Y-%m-%d %H:%M %z'
```

- [ ] **Step 2: Run backend verification**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/catalog/test_color_groups.py tests/modules/catalog/test_vehicles.py -q
```

Expected:

```text
passed
```

- [ ] **Step 3: Run frontend targeted test**

Run:

```bash
cd frontend
npm run test -- --test-name-pattern='color'
```

Expected:

```text
ok
```

- [ ] **Step 4: Run frontend lint**

Run:

```bash
cd frontend
npm run lint
```

Expected:

```text
no ESLint errors
```

- [ ] **Step 5: Run whitespace check**

Run:

```bash
git diff --check
```

Expected:

```text
no output
```

---

## Acceptance Criteria

- `冰沙绿/奶白` 可以创建颜色组。
- `冰沙绿／奶白` 可以创建颜色组，返回和展示为 `冰沙绿/奶白`。
- `冰沙绿 / 奶白` 可以创建颜色组，返回和展示为 `冰沙绿/奶白`。
- `普通款/豪华版` 可以创建颜色组；本轮不做颜色语义判断。
- `冰沙绿/` 创建失败。
- `/奶白` 创建失败。
- `冰沙绿//奶白` 创建失败。
- 同一颜色组内 `冰沙绿/奶白` 和 `冰沙绿／奶白` 判定重复。
- 单色 `冰沙绿`、`中国红` 原行为不变。
- 单色 `普通款` 仍按原规则失败。
- 整车 SKU 使用 `冰沙绿／奶白` 时，后端保存为 `冰沙绿/奶白`，且能匹配颜色组。
- 后端相关测试通过。
- 前端颜色校验测试通过。
- 前端 lint 通过。
- `git diff --check` 通过。

## Self-Review

- Spec coverage: 套色创建、全角斜杠、空格规范化、非法结构、重复判断、整车 SKU 使用、文档日志都有对应任务。
- Placeholder scan: 未发现空泛任务描述，每个代码修改步骤都包含具体代码。
- Type consistency: 后端复用 `ColorGroupService.normalize_color_name`，前端复用 `normalizeColor`；命名在测试和实现任务中一致。
