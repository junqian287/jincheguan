import type { User } from "@/shared/auth/types/user";
import { hasPermission } from "@/shared/auth/permissions";

export function canCompanyAdminConfirmStockInDirectly(
  user: Pick<User, "is_company_admin" | "permissions"> | null | undefined
): boolean {
  return Boolean(
    user?.is_company_admin &&
      hasPermission(user, "purchase.approve") &&
      hasPermission(user, "cost.view")
  );
}
