# Mobile Multimodal Label Recognition Stock-In Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 门店人员拿手机走到每辆电动车旁边，对准车上二维码旁边的文字标签拍照，系统调用多模态大模型识别并纠错车型、颜色和车架号，自动匹配已有商品/SKU，确认后加入当前采购入库批次；匹配不到时支持手机端临时创建商品/SKU。

**Architecture:** 第一阶段不解析二维码内容，也不新增二维码映射表。手机端采集标签图片，后端调用多模态识别 provider，让模型输出结构化字段、原始可见文字、置信度和纠错说明；系统再用识别出的车型、颜色、车架号去匹配现有 `Vehicle`、`VehicleSKU` 和 `VehicleUnit`。模型只做识别和候选纠错，最终保存草稿/确认入库继续复用现有 `StockInService`，不绕过库存、车架号校验和人工确认。

**Tech Stack:** Next.js App Router, React Query, TypeScript, browser camera/file input, FastAPI, SQLAlchemy, existing catalog vehicle/SKU models, existing stock-in APIs, existing VIN normalization utilities, multimodal model provider integration.

---

## Requirement Analysis

用户纠正后的方案是“多模态标签识别优先”，不是解析二维码内容，也不是传统 OCR 后再手写大量规则：

1. 店里有很多电动车，车辆散落在不同位置。
2. 每辆车上有二维码，车型和颜色文字就在二维码旁边。
3. 手机端只需要对准二维码旁边的标签区域拍照或连续扫描画面。
4. 系统不必理解二维码内部内容，直接把图片交给多模态模型识别可见文字。
5. 多模态模型输出结构化字段：品牌、车型、颜色、车架号，并给出置信度和纠错说明。
6. 系统用车型 + 颜色匹配已有商品/SKU，用车架号做单车唯一校验。
7. 匹配成功后人工确认，加入当前入库批次。
8. 匹配不到商品时，手机端临时创建商品/SKU，再加入批次。
9. 模型识别失败、置信度低或联想纠错不确定时，允许手动修正车型、颜色和车架号。

当前仓库基础：

- `/mobile` 已存在，定位是“手机端入库录入”。
- 已有后端能力：`/stock-in-orders/meta`、`/vehicle-options`、`/product-options`、`/vin-ocr/recognize`、创建草稿、确认入库。
- 现有商品结构是 `Vehicle` + `VehicleSKU`，单车库存用 `VehicleUnit.frame_number` 追踪。
- 现有 `vin-ocr/recognize` 更偏车架号 OCR；识别车型/颜色需要新增“多模态标签识别 + 商品匹配”能力。

核心取舍：

- 不做二维码解析：避免适配厂家二维码格式、URL 参数、码值映射和持久化绑定。
- 不新增扫码映射表：第一阶段不需要 Alembic migration，降低库存高风险链路的改动面。
- 多模态模型可以联想纠错，但不能作为最终事实来源；最终仍以商品库匹配、车架号唯一校验和人工确认为准。
- 仍保留手动兜底：模型结果必须可编辑，不能直接静默入库。

## Product Scope

### Must Have

- 手机登录后进入 `/mobile`。
- 有 `purchase.manage` 权限才能现场录入入库批次。
- 批次级信息只填一次：仓库、供应商、经办人。
- 手机端可拍摄车上标签区域图片。
- 后端调用多模态模型识别图片中的文字，并返回原始可见文字、结构化字段、置信度和纠错说明。
- 系统从模型结果里提取：
  - `brand`
  - `model_name`
  - `color`
  - `frame_number`
- 系统用 `model_name + color` 匹配现有商品/SKU。
- 匹配成功后展示确认卡：品牌、车型、颜色、车架号、仓库、供应商、入库成本。
- 操作员确认后，系统立刻加入当前入库批次。
- 模型识别结果可人工修正。
- 匹配不到商品时支持手机端临时创建商品/SKU。
- 当前批次内重复车架号要立即拦截。
- 已存在库存中的车架号要拦截。
- 保存草稿和确认入库仍走现有采购入库接口。
- 刷新页面后尽量恢复未提交批次。

### Should Have

- 相机界面给出“把二维码旁边文字放进框内”的视觉提示。
- 模型低置信度或发生联想纠错时必须停在确认页，不自动加入批次。
- 商品匹配返回多个候选时，让用户选择最接近的一项。
- 最近识别记录显示在底部，方便现场核对。
- 手动修正后的车型/颜色用于重新匹配 SKU。
- 图片不长期保存，除非后续明确要做审计或训练样本。

### Not This Phase

- 不做原生 App。
- 不做微信小程序。
- 不解析二维码内容。
- 不新增二维码/条码映射表。
- 不自动相信模型联想结果直接入库。
- 不自动创建“其他商品”。
- 不做完全离线确认入库；离线只保留本地未提交批次。

## File Structure

Backend:

- Create: `backend/app/modules/procurement/contracts/mobile_label_recognition.py`
  - 定义多模态识别请求结果、字段置信度、纠错说明、商品匹配候选。
- Create: `backend/app/modules/procurement/application/mobile_label_recognition_service.py`
  - 负责图片校验、多模态 provider 调用、结构化结果校验、商品/SKU 匹配、车架号重复检查。
- Create: `backend/app/modules/procurement/application/mobile_label_model_client.py`
  - 封装大模型调用，要求返回严格 JSON，便于后续替换供应商或做 mock 测试。
- Modify: `backend/app/modules/procurement/api/stock_in_orders.py`
  - 新增手机端标签识别接口。
- Modify: `backend/app/modules/procurement/application/vin_ocr_service.py`
  - 复用图片读取、大小限制、车架号规范化逻辑；不要把车型/颜色识别硬塞进 VIN 专用接口。
- Create: `backend/tests/modules/procurement/test_mobile_label_recognition.py`
  - 覆盖模型结果清洗、商品匹配、重复车架号、未知商品。

Frontend:

- Modify: `frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`
  - 把现场录入主路径改成标签拍照/多模态识别确认。
- Create: `frontend/src/features/mobile/stock-in/components/LabelCapturePanel.tsx`
  - 负责拍照、上传、权限失败兜底。
- Create: `frontend/src/features/mobile/stock-in/components/LabelRecognitionConfirmCard.tsx`
  - 展示模型识别结果、匹配 SKU、置信度/纠错提醒和人工修正入口。
- Create: `frontend/src/features/mobile/stock-in/components/TemporaryProductForm.tsx`
  - 未匹配时临时创建商品/SKU。
- Create: `frontend/src/features/mobile/stock-in/lib/mobileLabelWorkflow.ts`
  - 负责前端纯函数：模型字段规范化、重复校验、构造入库 payload。
- Create: `frontend/src/features/mobile/stock-in/lib/mobileLabelWorkflow.test.ts`
  - 覆盖纯函数。
- Create: `frontend/src/features/mobile/stock-in/lib/mobileStockInSession.ts`
  - 保存未提交批次。
- Create: `frontend/src/features/mobile/stock-in/lib/mobileStockInSession.test.ts`
  - 覆盖刷新恢复和损坏数据丢弃。

Docs:

- Modify: `docs/AI_LOG.md`
  - 记录计划方向变更和验证结果。

## API Design

### Recognize Label With Multimodal Model

Endpoint:

```http
POST /api/v1/stock-in-orders/mobile-label/recognize
Content-Type: multipart/form-data
```

Request fields:

- `image`: 标签图片。
- `current_batch_frame_numbers`: JSON 字符串，可选，用于当前批次重复检查。

Response:

```json
{
  "status": "matched",
  "raw_text": "金彭 红果PRO 红色\\n车架号 L6J12345678901234",
  "fields": {
    "brand": "金彭",
    "model_name": "红果PRO",
    "color": "红色",
    "frame_number": "L6J12345678901234"
  },
  "confidence": {
    "brand": 0.86,
    "model_name": 0.92,
    "color": 0.9,
    "frame_number": 0.96
  },
  "corrections": [
    "图片中车型疑似为红果PR0，结合商品库候选纠正为红果PRO"
  ],
  "matched_product": {
    "vehicle_id": "00000000-0000-0000-0000-000000000001",
    "sku_id": "00000000-0000-0000-0000-000000000002",
    "brand": "金彭",
    "model_name": "红果PRO",
    "color": "红色",
    "default_unit_cost": "3200.00"
  },
  "candidates": [],
  "warnings": []
}
```

Statuses:

- `matched`: 车型/颜色唯一匹配，且车架号未重复。
- `needs_confirm`: 识别到了字段，但商品候选不唯一或字段置信度低。
- `needs_create`: 未匹配到商品/SKU。
- `duplicate_frame`: 当前批次或库存中已有该车架号。
- `invalid_image`: 图片为空、过大或无法被模型识别。
- `no_text`: 模型未识别到可用文字。

Provider output contract:

- 大模型必须返回严格 JSON，不允许只返回自然语言。
- JSON 只表达“看到了什么”和“可能的纠错”，不能直接创建商品或入库。
- 车型、颜色、车架号都要带字段级置信度。
- 如果模型做了联想纠错，必须写入 `corrections`，前端必须要求人工确认。
- 商品匹配由系统查询数据库完成，不让模型凭记忆决定 `sku_id`。

### Temporary Product Creation

第一阶段优先复用现有 catalog 商品创建能力；如果手机端权限或交互不适合直接调用 catalog API，再在采购模块补一个轻包装接口：

```http
POST /api/v1/stock-in-orders/mobile-label/create-product
```

Request:

```json
{
  "brand": "金彭",
  "model_name": "红果PRO",
  "vehicle_category": "两轮车",
  "vehicle_type": null,
  "battery_spec": "60V",
  "color": "红色",
  "cost_price": "3200.00"
}
```

Behavior:

- 复用 catalog 商品校验规则。
- 创建 `Vehicle` 和对应 `VehicleSKU`，或给已有车型补一个颜色 SKU。
- 返回可直接加入当前入库批次的 `matched_product`。
- 临时创建后仍要求用户确认车架号，最终入库不绕过 `StockInService`。

## Frontend Flow

手机端主路径：

1. 打开 `/mobile`。
2. 填一次批次信息：仓库、供应商、经办人。
3. 点击“拍标签”。
4. 对准二维码旁边的车型/颜色/车架号文字拍照。
5. 上传图片到 `mobile-label/recognize`。
6. 后端返回 `matched`：
   - 展示确认卡。
   - 用户确认后加入当前批次。
   - 自动回到拍标签状态。
7. 后端返回 `needs_confirm`：
   - 展示候选商品。
   - 用户选择或修正车型/颜色/车架号。
   - 再加入批次。
8. 后端返回 `needs_create`：
   - 打开临时创建表单。
   - 用户补齐品牌、车型、颜色、成本价。
   - 创建成功后加入批次。
9. 保存草稿/确认入库：
   - 前端把本地批次合并成现有 `StockInOrderUpsert`。
   - 仍调用 `POST /stock-in-orders` 或 `POST /stock-in-orders/confirm`。

兜底路径：

- 摄像头权限失败：允许从相册选择图片。
- 模型识别失败：允许手动输入车型、颜色、车架号。
- 商品匹配失败：允许搜索已有车型/SKU 或临时创建。

## Task 1: Backend Multimodal Recognition Contracts

**Files:**

- Create: `backend/app/modules/procurement/contracts/mobile_label_recognition.py`
- Create: `backend/tests/modules/procurement/test_mobile_label_recognition.py`

- [x] Define `MobileLabelFields` with `brand`, `model_name`, `color`, `frame_number`.
- [x] Define `MobileLabelConfidence` with numeric confidence for `brand`, `model_name`, `color`, `frame_number`.
- [x] Define `MobileLabelProductMatch` with `vehicle_id`, `sku_id`, `brand`, `model_name`, `color`, `default_unit_cost`.
- [x] Define `MobileLabelRecognizeResult.status` as `matched | needs_confirm | needs_create | duplicate_frame | invalid_image | no_text`.
- [x] Include `raw_text`, `confidence`, `corrections`, `matched_product`, `candidates`, `warnings` in the result contract.
- [x] Add tests that serialize a matched result with corrections and a needs-create result.

## Task 2: Multimodal Provider Client And Result Cleaning

**Files:**

- Create: `backend/app/modules/procurement/application/mobile_label_model_client.py`
- Create: `backend/app/modules/procurement/application/mobile_label_recognition_service.py`
- Modify: `backend/app/modules/procurement/application/vin_ocr_service.py`
- Modify: `backend/tests/modules/procurement/test_mobile_label_recognition.py`

- [x] Reuse existing image size/content-type validation from VIN OCR where practical.
- [x] Add a model client method that accepts image bytes and returns strict JSON.
- [x] Prompt the model to extract only visible label information: `brand`, `model_name`, `color`, `frame_number`, `raw_text`, `confidence`, `corrections`.
- [ ] Reject model responses that are not valid JSON.
- [x] Normalize full-width characters in returned fields.
- [x] Normalize frame numbers to uppercase alphanumeric.
- [x] Clamp confidence values to `0..1`.
- [x] Treat model corrections as `needs_confirm` unless database match and user confirmation are both present.
- [ ] Test model JSON cleaning examples:
  - visible text `车型：红果PRO 颜色：红色 车架号：L6J12345678901234`.
  - model correction from `红果PR0` to `红果PRO`.
  - malformed model response returns `no_text` or validation error without crashing.

## Task 3: Backend Product Matching

**Files:**

- Modify: `backend/app/modules/procurement/application/mobile_label_recognition_service.py`
- Modify: `backend/app/modules/procurement/api/stock_in_orders.py`
- Modify: `backend/tests/modules/procurement/test_mobile_label_recognition.py`

- [x] Add `POST /stock-in-orders/mobile-label/recognize`.
- [x] Match catalog rows by current `owner_user_id`.
- [x] Prefer exact `Vehicle.model_name_normalized` + `VehicleSKU.color` match.
- [x] If exact match fails, return up to 5 candidates by model name keyword.
- [x] If one candidate exists and every required confidence is above threshold, return `matched`.
- [x] If multiple candidates exist, return `needs_confirm`.
- [x] If no candidate exists, return `needs_create`.
- [x] If model returned corrections, return `needs_confirm` unless user already confirmed the corrected fields.
- [x] Check `current_batch_frame_numbers` before returning `matched`.
- [x] Check existing `VehicleUnit.frame_number` before returning `matched`.

## Task 4: Temporary Product Creation Path

**Files:**

- Modify: `backend/app/modules/procurement/application/mobile_label_recognition_service.py`
- Modify: `backend/app/modules/procurement/api/stock_in_orders.py`
- Modify: `backend/tests/modules/procurement/test_mobile_label_recognition.py`

- [x] Decide permission explicitly: use `purchase.manage` only if采购入库人员允许现场建商品； otherwise require existing catalog product permission.
- [x] Add create-product endpoint only if direct catalog API cannot be reused safely from `/mobile`.
- [x] Reuse `VehicleService` validation for brand、车型、颜色、车辆分类 and cost price.
- [x] Return `matched_product` after creation.
- [x] Do not create an order or adjust stock in this step.

## Task 5: Frontend Recognition Workflow Pure Functions

**Files:**

- Create: `frontend/src/features/mobile/stock-in/lib/mobileLabelWorkflow.ts`
- Create: `frontend/src/features/mobile/stock-in/lib/mobileLabelWorkflow.test.ts`

- [ ] Normalize model-recognized frame numbers using the same uppercase alphanumeric rule as backend.
- [ ] Detect duplicate frame numbers in the current batch.
- [ ] Convert confirmed recognition records into existing `StockInOrderUpsert` items grouped by SKU.
- [ ] Test grouping two confirmed frames under the same SKU into quantity `2`.
- [ ] Test rejecting duplicate frame numbers before submit.
- [ ] Test that records with corrections or low confidence require explicit confirmation.

## Task 6: Frontend Label Capture And Confirmation UI

**Files:**

- Modify: `frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`
- Create: `frontend/src/features/mobile/stock-in/components/LabelCapturePanel.tsx`
- Create: `frontend/src/features/mobile/stock-in/components/LabelRecognitionConfirmCard.tsx`
- Create: `frontend/src/features/mobile/stock-in/components/TemporaryProductForm.tsx`

- [x] Replace the primary action with “拍标签识别”.
- [x] Use mobile camera capture input first; support album upload fallback.
- [x] Upload image to `mobile-label/recognize`.
- [ ] Render recognized fields, confidence and correction notes in editable inputs.
- [ ] Render matched product and candidate list.
- [x] Let the user confirm one record into the current batch.
- [x] Let the user open temporary creation when status is `needs_create`.
- [x] Keep existing manual product/SKU search as fallback.

## Task 7: Session Recovery And Submit

**Files:**

- Create: `frontend/src/features/mobile/stock-in/lib/mobileStockInSession.ts`
- Create: `frontend/src/features/mobile/stock-in/lib/mobileStockInSession.test.ts`
- Modify: `frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`

- [ ] Persist warehouse、supplier、handler and confirmed recognition records in local storage.
- [ ] Restore session after refresh.
- [ ] Drop corrupted session data safely.
- [ ] Clear session only after save draft or confirm inbound succeeds.
- [x] Submit through existing stock-in draft/confirm APIs.

## Task 8: Verification

Backend:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/procurement/test_mobile_label_recognition.py -q
.venv/bin/python -m pytest tests/modules/procurement/test_stock_in.py -q
```

Frontend:

```bash
cd frontend
npm run test -- --test-name-pattern='mobile'
npm run lint
```

Browser QA:

- Mobile viewport 390x844.
- Visit `/mobile`.
- Fill warehouse、supplier、handler once.
- Capture a label image with model/color/frame text.
- Verify model result appears in editable confirmation card.
- Confirm matched product into current batch.
- Capture same frame again and verify duplicate warning.
- Capture unknown model/color and verify temporary creation path.
- Refresh page and verify local batch restored.
- Save draft and verify order status is 草稿.
- Confirm inbound and verify `VehicleUnit` created and SKU stock increments.

## Rollout Notes

- Before coding parser rules, collect 5-10 real label photos from the shop.
- If labels vary a lot by manufacturer, keep parser rules data-driven and small; do not hardcode one brand as universal.
- If model recognition accuracy is poor, first improve camera framing and manual correction UX before adding QR parsing.
- QR parsing can remain a later enhancement if multimodal recognition cannot reliably distinguish model/color.
