import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const sourceRoot = join(process.cwd(), "src");

const compactBusinessPageFiles = [
  "features/admin/pages/AuditLogsPage.tsx",
  "features/admin/pages/BusinessSettingsPage.tsx",
  "features/admin/pages/SettingsPage.tsx",
  "features/admin/pages/SystemUsersPage.tsx",
  "features/catalog/brands/pages/BrandsPage.tsx",
  "features/catalog/color-groups/pages/ColorGroupsPage.tsx",
  "features/finance/pages/AccountsPage.tsx",
  "features/finance/pages/FinancePage.tsx",
  "features/identity/pages/ProfilePage.tsx",
  "features/inspection/pages/InspectionPage.tsx",
  "features/inventory/stock/pages/StockOverviewPage.tsx",
  "features/inventory/warehouses/components/WarehouseManagementPage.tsx",
  "features/partners/pages/CounterpartiesPage.tsx",
  "features/procurement/documents/pages/PurchaseDocumentsPage.tsx",
  "features/reporting/pages/ProfitPage.tsx",
  "features/sales/documents/pages/SalesDocumentsPage.tsx",
  "features/vehicle-status/pages/VehicleStatusPage.tsx",
  "shared/orders/OrderActionPage.tsx",
] as const;

const largeHeadingPatterns = [
  "text-4xl tracking-tight",
  "text-4xl sm:text-5xl tracking-tight",
  "text-[48px]",
  "text-[30px]",
  "text-[28px] font-medium tracking-tight",
] as const;

test("backend business pages do not reserve a standalone large-title row", () => {
  for (const relativePath of compactBusinessPageFiles) {
    const source = readFileSync(join(sourceRoot, relativePath), "utf8");

    for (const pattern of largeHeadingPatterns) {
      assert.equal(
        source.includes(pattern),
        false,
        `${relativePath} still contains large heading pattern: ${pattern}`
      );
    }
  }
});

test("compact business pages keep primary actions available", () => {
  const expectations: Array<[string, string]> = [
    ["features/admin/pages/BusinessSettingsPage.tsx", "保存设置"],
    ["features/admin/pages/SystemUsersPage.tsx", "新建员工"],
    ["features/catalog/brands/pages/BrandsPage.tsx", "新建品牌"],
    ["features/catalog/color-groups/pages/ColorGroupsPage.tsx", "新建颜色组"],
    ["features/finance/pages/AccountsPage.tsx", "新建账户"],
    ["features/finance/pages/FinancePage.tsx", "新增收支"],
    ["features/inventory/warehouses/components/WarehouseManagementPage.tsx", "新建仓库"],
    ["features/partners/pages/CounterpartiesPage.tsx", "新增往来对象"],
    ["features/procurement/documents/pages/PurchaseDocumentsPage.tsx", "导出当前页"],
    ["features/sales/documents/pages/SalesDocumentsPage.tsx", "导出当前页"],
    ["shared/orders/OrderActionPage.tsx", "{actionLabel}"],
  ];

  for (const [relativePath, actionText] of expectations) {
    const source = readFileSync(join(sourceRoot, relativePath), "utf8");

    assert.equal(source.includes(actionText), true, `${relativePath} lost primary action ${actionText}`);
  }
});
