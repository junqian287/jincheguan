import test from "node:test";
import assert from "node:assert/strict";
import { canCompanyAdminConfirmStockInDirectly } from "./permissions";

test("company admin with approval and cost permissions confirms stock-in directly", () => {
  assert.equal(
    canCompanyAdminConfirmStockInDirectly({
      is_company_admin: true,
      permissions: ["purchase.approve", "cost.view"],
    }),
    true
  );
});

test("non-admin approver still uses the approval flow", () => {
  assert.equal(
    canCompanyAdminConfirmStockInDirectly({
      is_company_admin: false,
      permissions: ["purchase.approve", "cost.view"],
    }),
    false
  );
});

test("direct confirmation requires both approval and cost permissions", () => {
  assert.equal(
    canCompanyAdminConfirmStockInDirectly({
      is_company_admin: true,
      permissions: ["purchase.approve"],
    }),
    false
  );
});
