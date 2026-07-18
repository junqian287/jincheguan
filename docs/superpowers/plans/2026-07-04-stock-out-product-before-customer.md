# 销售出库先选商品后补客户 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 销售/批发出库录单时，未选择客户前允许先选择商品、颜色、车架号、数量和备注，但保存草稿/确认出库时仍必须填写客户。

**Architecture:** 保留现有 `customer_name` 业务必填规则，不改后端接口、不改库存扣减和单据保存结构。前端把当前 `requireCustomerFirst` 总开关拆成更细的提交前校验：商品明细录入不再依赖客户；收款账户、客户资料同步、最终保存/确认仍按现有客户规则校验。

**Tech Stack:** Next.js / React / TypeScript，Node 内置 test runner 静态回归测试，ESLint。

---

## File Structure

- Modify: `frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`
  - 负责销售/批发出库表单状态、商品选择弹窗、车架号弹窗、保存草稿和确认出库校验。
- Modify: `frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`
  - 增加静态回归测试，锁定“商品明细不再被客户选择禁用”和“提交仍校验客户”两个规则。
- Modify: `docs/AI_LOG.md`
  - 完成实现后追加简短工作日志。

## Current Problem

当前 `StockOutOrderDialog.tsx` 使用：

```tsx
const requireCustomerFirst = !readOnly && !hasSelectedCustomer;
const customerFirstMessage = `请先选择${customerLabel}`;
```

这个开关同时影响：

- 商品选择按钮：`disabled={readOnly || requireCustomerFirst}`
- 颜色选择：`disabled={readOnly || requireCustomerFirst || !row.vehicle_id}`
- 车架号选择：`disabled={readOnly || requireCustomerFirst}`
- 数量、备注、上牌方式、删除行、加行
- 商品弹窗渲染：`{vehiclePickerRowId && !requireCustomerFirst ? (` guarded branch
- 保存草稿按钮：`disabled={busy || !dirty || requireCustomerFirst}`
- 确认出库按钮：`disabled={busy || requireCustomerFirst}`
- `handleOpenVehiclePicker` / `handleOpenFramePicker` 里的客户优先拦截

导致空客户时无法先录商品。

## Desired Behavior

- 未选客户前，可以先选择商品、颜色、车架号、数量、备注、上牌方式，可以新增/删除明细行。
- 未选客户前，商品按钮文案显示 `选择出库商品`，不显示 `请先选择客户`。
- 未选客户前，保存草稿和确认出库可以点击，但点击后显示现有错误文案 `请先选择客户` / `请先选择经销商`。
- 收款账户仍可以依赖客户：未选客户时保持禁用和 `请先选择客户` 文案。
- 现有提交校验继续生效：至少一条明细、整车车架号、非整车数量、确认出库收款账户、金额格式、上牌方式等规则不放松。

## Task 1: Add Failing Regression Tests

**Files:**
- Modify: `frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`

- [ ] **Step 1: Add helpers for line-item and footer blocks**

Add these helpers after `getCustomerFieldBlock()`:

```ts
function getLineItemsBlock() {
  const source = readFileSync(dialogPath, "utf8");
  const start = source.indexOf("form.items.map((row) => {");
  assert.notEqual(start, -1, "line item map should exist");
  const end = source.indexOf("{vehiclePickerRowId", start);
  assert.notEqual(end, -1, "line item map should end before vehicle picker modal");
  return source.slice(start, end);
}

function getFooterActionBlock() {
  const source = readFileSync(dialogPath, "utf8");
  const start = source.indexOf("<OrderDialogFooter>");
  assert.notEqual(start, -1, "footer should exist");
  const end = source.indexOf("</OrderDialogFooter>", start);
  assert.notEqual(end, -1, "footer should close");
  return source.slice(start, end);
}
```

- [ ] **Step 2: Add test that line item controls are not customer-gated**

Add this test after `stock-out counterparty search dropdown waits for typed search text`:

```ts
test("stock-out line item entry stays available before customer selection", () => {
  const source = readFileSync(dialogPath, "utf8");
  const lineItemsBlock = getLineItemsBlock();

  assert.match(source, /const customerFirstMessage = `请先选择\$\{customerLabel\}`;/);
  assert.match(source, /const requireCustomerFirst = !readOnly && !hasSelectedCustomer;/);
  assert.doesNotMatch(lineItemsBlock, /disabled=\{readOnly \|\| requireCustomerFirst\}/);
  assert.doesNotMatch(lineItemsBlock, /requireCustomerFirst \? customerFirstMessage : "选择出库商品"/);
  assert.match(lineItemsBlock, /disabled=\{readOnly \|\| !row\.vehicle_id\}/);
  assert.match(lineItemsBlock, /row\.vehicle_label \|\| "选择出库商品"/);
  assert.match(source, /\{vehiclePickerRowId \? \(/);
  assert.doesNotMatch(source, /\{vehiclePickerRowId && !requireCustomerFirst \? \(/);
});
```

- [ ] **Step 3: Add test that submit remains customer-gated by validation, not disabled buttons**

Add this test after the line-item test:

```ts
test("stock-out submit remains customer-gated by validation instead of disabled actions", () => {
  const source = readFileSync(dialogPath, "utf8");
  const footerBlock = getFooterActionBlock();
  const submitStart = source.indexOf('async function handleSubmit(kind: "draft" | "confirm")');
  assert.notEqual(submitStart, -1, "submit handler should exist");
  const submitBlock = source.slice(submitStart, source.indexOf("const discountValue", submitStart));

  assert.match(submitBlock, /if \(!form\.customer_name\.trim\(\)\) \{/);
  assert.match(submitBlock, /setValidationError\(customerFirstMessage\);/);
  assert.match(footerBlock, /disabled=\{busy \|\| !dirty\}/);
  assert.match(footerBlock, /disabled=\{busy\}/);
  assert.doesNotMatch(footerBlock, /disabled=\{busy \|\| !dirty \|\| requireCustomerFirst\}/);
  assert.doesNotMatch(footerBlock, /disabled=\{busy \|\| requireCustomerFirst\}/);
});
```

- [ ] **Step 4: Run the focused test and confirm it fails before implementation**

Run:

```bash
cd frontend
node --import tsx --test src/features/sales/stock-out/components/StockOutOrderDialog.test.ts
```

Expected before implementation:

```text
not ok: stock-out line item entry stays available before customer selection
```

The failure proves the current UI still blocks商品明细 before customer selection.

## Task 2: Allow Product Entry Before Customer Selection

**Files:**
- Modify: `frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`

- [ ] **Step 1: Keep customer-required constants but stop clearing product pickers when customer is empty**

Remove this effect:

```tsx
useEffect(() => {
  if (!requireCustomerFirst) return;
  setVehiclePickerRowId(null);
  setFramePickerRowId(null);
  setVehicleSearch("");
  setFrameSearch("");
}, [requireCustomerFirst]);
```

Reason: changing or clearing the customer should not close商品/车架号录入 by itself.

- [ ] **Step 2: Enable product option search without customer dependency**

Change:

```tsx
const vehicleSearchQuery = useStockOutVehicleOptions(
  deferredVehicleSearch,
  open && !readOnly && hasSelectedCustomer && Boolean(vehiclePickerRowId)
);
```

to:

```tsx
const vehicleSearchQuery = useStockOutVehicleOptions(
  deferredVehicleSearch,
  open && !readOnly && Boolean(vehiclePickerRowId)
);
```

Reason:商品可选范围来自仓库/库存，不应该依赖客户。

- [ ] **Step 3: Remove customer gating from picker open handlers**

Change:

```tsx
function handleOpenVehiclePicker(tempId: string) {
  if (requireCustomerFirst) {
    setValidationError(customerFirstMessage);
    return;
  }
  setVehiclePickerRowId(tempId);
  setVehicleSearch("");
}

function handleOpenFramePicker(tempId: string) {
  if (requireCustomerFirst) {
    setValidationError(customerFirstMessage);
    return;
  }
  setFramePickerRowId(tempId);
  setFrameSearch("");
}
```

to:

```tsx
function handleOpenVehiclePicker(tempId: string) {
  setVehiclePickerRowId(tempId);
  setVehicleSearch("");
}

function handleOpenFramePicker(tempId: string) {
  setFramePickerRowId(tempId);
  setFrameSearch("");
}
```

- [ ] **Step 4: Remove customer gating from line item controls**

Apply these exact replacements in the line-item table:

```tsx
disabled={readOnly || requireCustomerFirst}
```

for 商品按钮、车架号按钮、数量输入、备注输入, replace with:

```tsx
disabled={readOnly}
```

For color dropdown, replace:

```tsx
disabled={readOnly || requireCustomerFirst || !row.vehicle_id}
```

with:

```tsx
disabled={readOnly || !row.vehicle_id}
```

For商品按钮 label, replace:

```tsx
{row.vehicle_label || (requireCustomerFirst ? customerFirstMessage : "选择出库商品")}
```

with:

```tsx
{row.vehicle_label || "选择出库商品"}
```

- [ ] **Step 5: Remove customer gating from row actions**

Replace these row action disabled props:

```tsx
disabled={requireCustomerFirst}
```

with:

```tsx
disabled={readOnly}
```

Apply only to:

- 上牌方式按钮
- 删除明细行按钮
- 新增明细行按钮

Do not change `OwnerProfilePanel` validation or customer display props.

- [ ] **Step 6: Render product picker regardless of customer**

Change:

```tsx
{vehiclePickerRowId && !requireCustomerFirst ? (
```

to:

```tsx
{vehiclePickerRowId ? (
```

Inside the商品列表 button, replace:

```tsx
disabled={item.available === false || requireCustomerFirst}
onClick={() => {
  if (requireCustomerFirst) {
    setValidationError(customerFirstMessage);
    setVehiclePickerRowId(null);
    return;
  }
  if (!activeVehicleRow) return;
  handleSelectVehicle(activeVehicleRow.tempId, item.vehicle_id);
  setVehiclePickerRowId(null);
}}
```

with:

```tsx
disabled={item.available === false}
onClick={() => {
  if (!activeVehicleRow) return;
  handleSelectVehicle(activeVehicleRow.tempId, item.vehicle_id);
  setVehiclePickerRowId(null);
}}
```

- [ ] **Step 7: Keep收款账户 customer-gated**

Do not change the收款账户 field:

```tsx
disabled={readOnly || requireCustomerFirst}
placeholder={requireCustomerFirst ? customerFirstMessage : "选择收款账户"}
```

This is intentional because收款账户和客户结算对象有关。

## Task 3: Keep Save and Confirm Validation Correct

**Files:**
- Modify: `frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`

- [ ] **Step 1: Make footer actions clickable before customer selection**

Change保存草稿:

```tsx
disabled={busy || !dirty || requireCustomerFirst}
```

to:

```tsx
disabled={busy || !dirty}
```

Change确认出库:

```tsx
disabled={busy || requireCustomerFirst}
```

to:

```tsx
disabled={busy}
```

- [ ] **Step 2: Keep submit customer validation at the top of `handleSubmit`**

Leave this block unchanged:

```tsx
if (!form.customer_name.trim()) {
  setValidationError(customerFirstMessage);
  return;
}
```

This keeps both保存草稿 and确认出库 customer-required, while allowing the user to discover the requirement by clicking the action after录明细。

- [ ] **Step 3: Run the focused test**

Run:

```bash
cd frontend
node --import tsx --test src/features/sales/stock-out/components/StockOutOrderDialog.test.ts
```

Expected:

```text
pass 8
fail 0
```

The exact test count may be higher if other tests are added before execution; no failing tests are acceptable.

## Task 4: Verification and Documentation

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Run formatting and static checks**

Run:

```bash
git diff --check -- frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts docs/AI_LOG.md
```

Expected: no output and exit code 0.

- [ ] **Step 2: Run frontend lint**

Run:

```bash
cd frontend
npm run lint
```

Expected:

```text
> ev-erp-frontend@0.1.0 lint
> eslint .
```

Exit code 0.

- [ ] **Step 3: Run full frontend tests**

Run:

```bash
cd frontend
npm test
```

Expected:

```text
fail 0
```

- [ ] **Step 4: Browser smoke check when logged in**

Open:

```text
http://localhost:3100/stock-out
```

Manual smoke:

1. Do not choose客户.
2. Click first row商品 field.
3. 商品选择弹窗 opens.
4. Select one商品.
5. If商品 has colors, color selector is enabled after商品 selection.
6. If商品 needs车架号,车架号选择 can open and select available frame numbers.
7. Click确认出库 without客户.
8. Error shows `请先选择客户` or `请先选择经销商`.
9. Select客户.
10. Existing收款账户 flow still works.

If browser redirects to `/login`, record that login-state smoke was not completed.

- [ ] **Step 5: Append AI log**

Run:

```bash
date '+%Y-%m-%d %H:%M %z'
```

Add a new top entry to `docs/AI_LOG.md` using that exact timestamp:

```md
## 2026-07-04 16:40 +08:00

- 范围：销售出库先选商品后补客户
- 做了什么：销售/批发出库未选客户时允许先录商品、颜色、车架号、数量和备注；保存草稿和确认出库按钮不再被客户选择禁用，但提交时仍校验客户必填；收款账户继续在选客户后可用。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`
- 验证：运行聚焦测试、`npm run lint`、`npm test`、`git diff --check`。
- 遗留：如登录态不可用，记录未做真实页面截图复核。
```

## Acceptance Criteria

- 未选择客户时，商品字段显示 `选择出库商品`，不是 `请先选择客户`。
- 未选择客户时，点击商品字段能打开 `选择商品` 弹窗。
- 未选择客户时，能选商品、颜色、车架号、数量、备注，并能新增/删除明细行。
- 未选择客户时，收款账户仍禁用，并显示 `请先选择客户` / `请先选择经销商`。
- 未选择客户时，点击保存草稿或确认出库，不提交单据，显示客户必填错误。
- 选择客户后，收款账户恢复现有选择逻辑。
- 确认出库的原有校验仍生效：至少一条明细、整车车架号、非整车数量、上牌方式、收款账户、金额格式。
- `frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts` 通过。
- `cd frontend && npm run lint` 通过。
- `cd frontend && npm test` 通过。
- `git diff --check` 通过。

## Self-Review

- Spec coverage: 覆盖“先选商品后补客户”“客户仍必填”“收款账户仍依赖客户”“验收标准”。
- Incomplete-marker scan: plan contains no unresolved work markers.
- Type consistency: 计划只使用现有 `requireCustomerFirst`、`customerFirstMessage`、`handleSubmit`、`vehiclePickerRowId`、`handleOpenVehiclePicker`、`handleOpenFramePicker`、`readOnly` 等当前文件已有名称。
