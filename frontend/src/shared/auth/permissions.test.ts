import test from "node:test";
import assert from "node:assert/strict";

import { canAccessNavKey, canAccessPath, getRequiredPermissionForPath } from "./permissions";
import type { User } from "./types/user";

function userWithPermissions(permissions: User["permissions"]): Pick<User, "permissions" | "is_platform_admin"> {
  return { permissions, is_platform_admin: false };
}

test("permission rules cover finance dashboard and assistant run pages", () => {
  assert.equal(getRequiredPermissionForPath("/dashboard"), "finance.manage");
  assert.equal(getRequiredPermissionForPath("/profit"), "profit.view");
  assert.equal(getRequiredPermissionForPath("/assistant/runs"), "audit.view");
});

test("users cannot enter pages whose backend APIs require missing permissions", () => {
  assert.equal(canAccessPath(userWithPermissions(["sales.manage"]), "/dashboard"), false);
  assert.equal(canAccessPath(userWithPermissions(["business_settings.manage"]), "/assistant/runs"), false);

  assert.equal(canAccessPath(userWithPermissions(["finance.manage"]), "/dashboard"), true);
  assert.equal(canAccessPath(userWithPermissions(["finance.manage"]), "/profit"), false);
  assert.equal(canAccessPath(userWithPermissions(["profit.view"]), "/profit"), true);
  assert.equal(canAccessPath(userWithPermissions(["purchase.submit"]), "/stock-in"), true);
  assert.equal(canAccessPath(userWithPermissions(["purchase.submit"]), "/purchase-documents"), true);
  assert.equal(canAccessPath(userWithPermissions(["purchase.approve"]), "/stock-in"), true);
  assert.equal(canAccessPath(userWithPermissions(["sales.manage"]), "/stock-in"), false);
  assert.equal(canAccessPath(userWithPermissions(["audit.view"]), "/assistant/runs"), true);
});

test("finance navigation is visible for any accessible finance child", () => {
  assert.equal(canAccessNavKey(userWithPermissions(["finance.manage"]), "finance"), true);
  assert.equal(canAccessNavKey(userWithPermissions(["accounts.manage"]), "finance"), true);
  assert.equal(canAccessNavKey(userWithPermissions(["profit.view"]), "finance"), true);
  assert.equal(canAccessNavKey(userWithPermissions(["sales.manage"]), "finance"), false);
});
