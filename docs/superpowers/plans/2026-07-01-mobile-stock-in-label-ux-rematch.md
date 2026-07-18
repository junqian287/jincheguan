# Mobile Stock-In Label UX Rematch Plan

> **For agentic workers:** This is a product and implementation plan for the mobile vehicle label stock-in flow. Do not start code changes until the product decisions below are accepted.

**Goal:** 手机端采购入库以现场拍照识别为入口，只自动填充车型、颜色、车架号；供应商和品牌来自系统主数据或商品匹配结果，不能由手机端随意新增脏数据。未匹配到商品时不让用户放弃本轮录入，而是保留识别结果并进入商品补全/待匹配流程。

**Architecture:** Keep the existing `/mobile` entry, stock-in order APIs, `Vehicle` + `VehicleSKU` catalog model, and `VehicleUnit.frame_number` uniqueness checks. Tighten the mobile label recognition contract so the model extracts visible label facts only, then the backend matches existing catalog data. Mobile stock-in should collect an inbound order session first and submit only after supplier and all unmatched products are resolved.

## Current Findings

1. 供应商来源目前是 `/api/v1/stock-in-orders/meta`，后端从往来单位中读取启用状态且带 `供应商` 角色的名称。
2. 手机端当前供应商控件是 `input + datalist`，因此用户仍然可以输入系统里不存在的供应商。
3. 图片识别接口本身不依赖供应商；当前供应商缺失主要卡在录入/提交阶段。
4. 当前多模态 prompt 要求模型输出 `brand`，容易把标签上的车型片段误填到品牌。
5. 当前未匹配商品时存在手机端 `mobile-label/create-product` 临时创建路径，并且创建 payload 仍包含 `battery_spec`、`motor_power`。
6. 当前本地代码已不是旧的“加入明细 / 待入库明细”文案，而是“录入本车 / 最近录入”；用户看到旧文案时需要核对运行页面或部署版本。
7. 当前实现偏“一辆车提交一个待审核入库单”，不是用户理解里的“先录多辆车，最后形成一个入库单”。

## Label Parsing Rule

For the supplied real label sample, the correct extraction rule is:

- `frame_number`: barcode text line below the 1D barcode, e.g. `LBUCWDTB9T1016682`.
- `model_name`: the full line after the frame number and before color, e.g. `豆奇2MAXBW4086-IBK/TBK尊享版-TS` depending on visual confidence.
- `color`: the value after `颜色`, e.g. `薰衣草紫/芳草白`.
- `brand`: do not infer from this label. Return `null` unless a real brand field is visibly present.
- Ignore the right-side QR code for this phase.
- Ignore production line, date, stamp, star marks, and other non-stock-in fields.

## Target Flow

1. User opens `/mobile` and can tap camera immediately.
2. Recognition fills only `车型名称`、`颜色`、`车架号`.
3. Backend matches existing `VehicleSKU` by normalized `model_name + color`; if brand is selected, use it as an additional filter.
4. If exactly one product matches, show the matched product and system brand as read-only context.
5. If multiple products match, ask the user to choose the brand/product from existing catalog options.
6. If no product matches, keep the scan result in the current inbound order as `待匹配`, not as a hidden temporary product.
7. The user can continue scanning more vehicles; unresolved rows stay visible in the inbound order.
8. Before final submit, the user must select a supplier from enabled supplier master data and resolve every `待匹配` row.
9. Submit creates or updates one stock-in order, then sends it to approval according to the current approval flow.

## Product Decisions

### Supplier

- Use a strict select/search picker backed by enabled `供应商` counterparties.
- Do not allow arbitrary mobile-side supplier input.
- Recognition and draft collection must not require supplier.
- Final submit must require supplier.
- If no supplier exists, show a clear empty state that sends the user to supplier master-data maintenance.

### Brand

- Do not ask the model to identify brand from labels like the sample.
- If product matching is unique, use the matched product's brand automatically.
- If matching is ambiguous, ask the user to choose an existing brand/product.
- If no product exists, brand is filled in the product creation/completion step, not in the scan form.

### Unknown Product

Preferred behavior:

- Keep the scanned vehicle in the inbound order as `待建商品` or `待匹配商品`.
- Offer an inline action: `补全商品资料`.
- The action opens the same rules as `增加整车`: brand, model, category, color group/SKU color, battery spec, motor power, prices if permitted.
- After creation, rematch the pending row and keep the user inside the same inbound order.

Rejected behavior:

- Do not force the user to abandon the current scan and go back to the product module manually.
- Do not silently create a temporary product with incomplete battery/motor data.
- Do not create a fake "other" product.

### Battery Spec And Motor Power

- Remove from the normal mobile vehicle recording form.
- After a product match, display them only as read-only catalog context if useful.
- Collect or edit them only in the vehicle master-data creation flow.

### Copy And Structure

- Replace `待入库明细` with `入库单`.
- Replace unclear `加入明细` with a concrete action:
  - `确认录入本车` after a scan is ready.
  - `拍下一辆` after a vehicle is added.
  - `提交入库单` for final submit.
- The inbound order should show rows grouped by `车型 + 颜色`, with frame numbers under each group.

### Speed

- Compress and resize photos on the client before upload.
- Add a label-area crop hint and crop before sending when possible.
- Try 1D barcode-first VIN extraction locally or server-side, then call the model only for model/color when needed.
- In same-model continuous mode, keep the matched product/color and scan only new frame numbers.
- Reduce model output fields to `model_name`、`color`、`frame_number` and lower token budget.
- Do not reload product options after every successful scan unless catalog data changed.

## Implementation Order

1. Tighten backend recognition prompt and contracts so `brand` is optional or removed from auto-fill.
2. Add tests for the supplied label pattern: model line must not be split into brand.
3. Change mobile supplier input to strict system supplier picker.
4. Rework mobile scan state into an inbound order session with rows and unresolved states.
5. Replace hidden temporary creation with `待匹配/补全商品资料`.
6. Remove battery spec and motor power from normal scan form.
7. Add barcode-first and client compression for speed.
8. Update mobile tests and docs.

## 2026-07-01 Iteration Scope

Do now:

- Supplier strict picker and final-submit validation.
- Recognition contract cleanup: auto-fill only `model_name`、`color`、`frame_number`; product match supplies brand context.
- Allow recognition before supplier selection.
- Remove battery spec and motor power from the normal scan form.
- Replace the primary submit copy with `确认录入本车`.
- Add focused backend/frontend tests and update this acceptance checklist.

Do not do in this iteration:

- Unknown-product `待匹配/补全商品资料` workflow.
- Barcode-first, client image compression, or other speed optimizations.

## Acceptance Criteria

- User can tap `拍照识别整车信息` before selecting supplier.
- Missing supplier blocks only `确认录入本车`, not image recognition.
- Mobile supplier values can only come from enabled system suppliers returned by `/api/v1/stock-in-orders/meta`.
- If a user somehow submits a supplier outside that list, mobile submit is blocked with `供应商必须从系统供应商中选择`.
- The recognition prompt says to ignore the right-side QR code and non-stock-in fields.
- Auto-filled recognition fields are limited to `车型名称`、`颜色`、`车架号`.
- If a model returns a fake brand that is really a model-name prefix, the backend repairs it when `brand + model_name` matches an existing catalog vehicle.
- If model/color matches one catalog product, the response leaves `fields.brand` empty and returns the product's real brand in `matched_product.brand`.
- Battery spec and motor power are absent from the normal mobile scan form.
- The primary action says `确认录入本车`.
- Unknown-product handling remains the existing temporary-create behavior for this iteration.
- No barcode-first or image-compression speed optimization is included in this iteration.

## 2026-07-01 Unknown Product + Color Group Scope

Do now:

- When recognition fills `车型名称`、`颜色`、`车架号` but no existing catalog SKU matches, keep the scan result in the current mobile page and show `未找到车辆信息，需要创建车型`.
- Add a horizontally scrollable vehicle area: first card remains `车辆信息`, second card is `创建车型`.
- The `创建车型` card reuses the system `新增整车` fields needed for a real catalog vehicle: image, brand, model name, vehicle category, vehicle type for tricycles, motor power, battery spec, cost price, sale price, wholesale price, color group, and SKU color.
- Color group is required and must come from the existing system color groups for the selected brand.
- Do not create or use a default `现场录入` color group.
- If the recognized SKU color already exists in a system color group for the selected brand, show that group as the recommendation and allow it to be selected directly.
- If the selected color group does not contain the recognized SKU color, update that selected color group to include the color before creating the vehicle.
- After vehicle creation, convert the created SKU to the current stock-in product option, fill it back into the mobile vehicle form, return to the `车辆信息` card, and let the user continue `确认录入本车` without leaving the current flow.

Do not do in this iteration:

- Full multi-row inbound order session.
- New color-group creation from the mobile stock-in page.
- Speed work such as barcode-first recognition or client compression.

## Unknown Product Acceptance Criteria

- Recognition can still run before selecting supplier.
- If recognition has no matched product, the page shows `未找到车辆信息，需要创建车型` and does not silently call the old temporary product creation path.
- The vehicle area contains a horizontally scrollable/snap layout with `车辆信息` and `创建车型`.
- `创建车型` includes fields for image, brand, model name, vehicle category, tricycle vehicle type, motor power, battery spec, cost price, sale price, wholesale price, color group, and SKU color.
- `颜色组` is a required select backed by system color groups filtered by the selected brand.
- Creating a vehicle without selecting `颜色组` is blocked with `请选择颜色组`.
- The page does not contain `现场录入` as a hidden/default color group fallback.
- If the selected color group already contains the SKU color, vehicle creation calls `createVehicle` directly and does not update the color group.
- If the selected color group does not contain the SKU color, vehicle creation calls `updateColorGroup` with the selected group plus the new color before `createVehicle`.
- After successful vehicle creation, the created SKU becomes the current matched stock-in product, the scan form is filled from it, the page returns to `车辆信息`, and the user can press `确认录入本车`.
