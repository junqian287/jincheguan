import test from "node:test";
import assert from "node:assert/strict";
import { buildAssistantContextualPrompts } from "./contextualPrompts";

const defaultPrompts = [
  { label: "经营概览", prompt: "今天经营情况" },
  { label: "查库存", prompt: "现在库存里面有多少辆车" },
  { label: "查客户", prompt: "帮我查一下张三" },
  { label: "开单", prompt: "帮客户开一单" },
];

test("buildAssistantContextualPrompts suggests default business intents without page context", () => {
  assert.deepEqual(buildAssistantContextualPrompts(null), defaultPrompts);
  assert.deepEqual(
    buildAssistantContextualPrompts({
      current_path: "/assistant",
      resource_type: "assistant",
      filters: {},
    }),
    defaultPrompts
  );
});

test("buildAssistantContextualPrompts suggests saving current order forms", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/sales-exchange",
    resource_type: "sales_exchange_form",
    filters: {
      customer_name: "张三",
      sales_exchange_form_items: [{ quantity: 1 }],
    },
  });

  assert.deepEqual(prompts, [{ label: "存草稿", prompt: "这单先存草稿" }]);
});

test("buildAssistantContextualPrompts suggests draft actions for selected business documents", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/sales-documents",
    resource_type: "sales_return_order",
    resource_id: "XSTH202605280001",
    filters: {
      order_no: "XSTH202605280001",
      status: "草稿",
    },
  });

  assert.deepEqual(prompts, [
    { label: "确认草稿", prompt: "确认这张销售退货草稿" },
    { label: "删除草稿", prompt: "删掉这张草稿" },
  ]);
});

test("buildAssistantContextualPrompts suggests inventory actions for selected products", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/inventory",
    resource_type: "product",
    resource_id: "550e8400-e29b-41d4-a716-446655440002",
    filters: {
      model_name: "金戈150-409D5",
    },
  });

  assert.deepEqual(prompts, [
    { label: "查库存", prompt: "金戈150-409D5 库存多少" },
    { label: "可卖车架号", prompt: "这款车有哪些车架号能卖" },
    { label: "开单", prompt: "帮客户开一单 金戈150-409D5" },
  ]);
});

test("buildAssistantContextualPrompts suggests executable actions for selected vehicle units", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/vehicle-status",
    resource_type: "vehicle_unit",
    resource_id: "LBUDWDTE2T1778301",
    filters: {
      frame_number: "LBUDWDTE2T1778301",
      vehicle_name: "金戈150-409D5",
    },
  });

  assert.deepEqual(prompts, [
    { label: "查手续", prompt: "车架号 LBUDWDTE2T1778301 手续办到哪" },
    { label: "调拨", prompt: "调拨车架号 LBUDWDTE2T1778301" },
  ]);
});

test("buildAssistantContextualPrompts suggests counterparty follow-ups", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/counterparties",
    resource_type: "counterparty",
    filters: {
      counterparty_name: "张三客户",
    },
  });

  assert.deepEqual(prompts, [
    { label: "查资料", prompt: "张三客户是谁？" },
    { label: "往来账", prompt: "这个客户往来账" },
  ]);
});

test("buildAssistantContextualPrompts suggests account follow-ups", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/accounts",
    resource_type: "account",
    filters: {
      account_name: "门店微信账户",
    },
  });

  assert.deepEqual(prompts, [
    { label: "查余额", prompt: "门店微信账户 余额多少" },
    { label: "查流水", prompt: "门店微信账户 流水" },
  ]);
});

test("buildAssistantContextualPrompts suggests admin user follow-ups", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/system-users",
    resource_type: "admin_user",
    filters: {
      username: "xiaoli",
      real_name: "小李",
    },
  });

  assert.deepEqual(prompts, [
    { label: "查权限", prompt: "xiaoli 有哪些权限" },
    { label: "查角色", prompt: "xiaoli 是什么角色" },
  ]);
});

test("buildAssistantContextualPrompts suggests warehouse follow-ups", () => {
  const prompts = buildAssistantContextualPrompts({
    current_path: "/stock/warehouses",
    resource_type: "warehouse",
    filters: {
      warehouse_name: "主仓库",
    },
  });

  assert.deepEqual(prompts, [
    { label: "查仓库", prompt: "主仓库 仓库资料" },
    { label: "停用仓库", prompt: "把主仓库停用" },
  ]);
});

test("buildAssistantContextualPrompts suggests audit and settings follow-ups", () => {
  assert.deepEqual(
    buildAssistantContextualPrompts({
      current_path: "/audit-logs",
      resource_type: "audit_log",
      filters: {
        resource_no: "CK202605280001",
      },
    }),
    [{ label: "查操作", prompt: "谁操作过 CK202605280001" }]
  );

  assert.deepEqual(
    buildAssistantContextualPrompts({
      current_path: "/settings/business",
      resource_type: "business_settings",
      filters: {},
    }),
    [
      { label: "查参数", prompt: "当前经营参数" },
      { label: "库存预警", prompt: "库存预警值是多少" },
    ]
  );
});

test("buildAssistantContextualPrompts suggests workflow page follow-ups", () => {
  assert.deepEqual(
    buildAssistantContextualPrompts({
      current_path: "/inspection",
      resource_type: "inspection",
      filters: {},
    }),
    [
      { label: "待验车", prompt: "哪些车待验车" },
      { label: "验车任务", prompt: "有哪些验车任务" },
    ]
  );

  assert.deepEqual(
    buildAssistantContextualPrompts({
      current_path: "/sales-documents",
      resource_type: "sales_document",
      filters: {},
    }),
    [
      { label: "销售单据", prompt: "这个月销售单据有哪些" },
      { label: "销售统计", prompt: "这个月销售额多少" },
    ]
  );
});
