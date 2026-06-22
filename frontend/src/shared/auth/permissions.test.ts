import test from "node:test";
import assert from "node:assert/strict";

import { canAccessPath, getRequiredPermissionForPath } from "./permissions";
import type { User } from "./types/user";

function userWithPermissions(permissions: User["permissions"]): Pick<User, "permissions" | "is_platform_admin"> {
  return { permissions, is_platform_admin: false };
}

test("permission rules cover finance dashboard and assistant admin pages", () => {
  assert.equal(getRequiredPermissionForPath("/dashboard"), "finance.manage");
  assert.equal(getRequiredPermissionForPath("/assistant/runs"), "audit.view");
  assert.equal(getRequiredPermissionForPath("/assistant/knowledge"), "business_settings.manage");
});

test("users cannot enter pages whose backend APIs require missing permissions", () => {
  assert.equal(canAccessPath(userWithPermissions(["sales.manage"]), "/dashboard"), false);
  assert.equal(canAccessPath(userWithPermissions(["business_settings.manage"]), "/assistant/runs"), false);
  assert.equal(canAccessPath(userWithPermissions(["audit.view"]), "/assistant/knowledge"), false);

  assert.equal(canAccessPath(userWithPermissions(["finance.manage"]), "/dashboard"), true);
  assert.equal(canAccessPath(userWithPermissions(["audit.view"]), "/assistant/runs"), true);
  assert.equal(
    canAccessPath(userWithPermissions(["business_settings.manage"]), "/assistant/knowledge"),
    true
  );
});
