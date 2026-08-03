import assert from "node:assert/strict";
import test from "node:test";
import type { User } from "@/shared/auth/types/user";
import {
  getMobileHomeShortcuts,
  getVisibleMobileTabs,
  getVisibleMobileModules,
  MOBILE_HOME_SHORTCUTS,
  MOBILE_MODULE_GROUPS,
  MOBILE_TABS,
} from "./navigation";

function userWith(permissions: User["permissions"]): Pick<User, "permissions" | "is_platform_admin"> {
  return { permissions, is_platform_admin: false };
}

test("mobile tabs use the approved five-entry information architecture", () => {
  assert.deepEqual(
    MOBILE_TABS.map((item) => item.label),
    ["首页", "业务", "库存", "报表", "我的"]
  );
});

test("mobile tabs hide protected top-level destinations without leaving empty slots", () => {
  const salesUser = userWith(["sales.manage", "counterparties.manage", "inspection.manage"]);
  const salesTabs = getVisibleMobileTabs(salesUser).map((item) => item.label);
  assert.deepEqual(salesTabs, ["首页", "业务", "我的"]);

  const manager = userWith([
    "inventory.manage",
    "finance.manage",
    "profit.view",
    "sales.manage",
  ]);
  assert.deepEqual(
    getVisibleMobileTabs(manager).map((item) => item.label),
    ["首页", "业务", "库存", "报表", "我的"]
  );
});

test("mobile module groups cover the current web ERP capabilities", () => {
  const labels = MOBILE_MODULE_GROUPS.flatMap((group) => group.items.map((item) => item.label));

  for (const label of [
    "商品档案",
    "库存查看",
    "采购入库",
    "采购退换",
    "销售出库",
    "销售退换",
    "往来对象",
    "财务收支",
    "经营报表",
    "车辆状态",
    "验车上牌",
    "员工权限",
    "操作审计",
    "AI 助手",
  ]) {
    assert.ok(labels.includes(label), `missing mobile module: ${label}`);
  }
});

test("mobile modules are permission filtered", () => {
  const salesUser = userWith(["sales.manage", "counterparties.manage", "inspection.manage"]);
  const visible = getVisibleMobileModules(salesUser).flatMap((group) =>
    group.items.map((item) => item.label)
  );

  assert.ok(visible.includes("销售出库"));
  assert.ok(visible.includes("销售退换"));
  assert.ok(visible.includes("往来对象"));
  assert.ok(!visible.includes("财务收支"));
  assert.ok(!visible.includes("员工权限"));
});

test("home shortcuts include high-frequency phone actions and respect permissions", () => {
  assert.deepEqual(
    MOBILE_HOME_SHORTCUTS.map((item) => item.label),
    ["拍照入库", "销售出库", "查车架号", "查库存", "收付款"]
  );

  const warehouseUser = userWith(["inventory.manage", "purchase.submit"]);
  const visible = getMobileHomeShortcuts(warehouseUser).map((item) => item.label);

  assert.ok(visible.includes("拍照入库"));
  assert.ok(visible.includes("查库存"));
  assert.ok(!visible.includes("销售出库"));
  assert.ok(!visible.includes("收付款"));
});
