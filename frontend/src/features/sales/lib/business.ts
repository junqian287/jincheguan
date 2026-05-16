"use client";

import type { Counterparty } from "@/features/partners/types/counterparty";

export type SalesBusinessType = "零售" | "批发";

export const SALES_BUSINESS_TYPE_OPTIONS: Array<{ value: SalesBusinessType; label: string }> = [
  { value: "零售", label: "销售" },
  { value: "批发", label: "批发" },
];

export function matchesCounterpartyForBusiness(
  item: Pick<Counterparty, "roles">,
  businessType: SalesBusinessType
): boolean {
  if (businessType === "批发") {
    return item.roles.includes("经销商");
  }
  return (
    item.roles.includes("客户") &&
    !item.roles.includes("供应商") &&
    !item.roles.includes("经销商")
  );
}

export function getCounterpartyLabelForBusiness(businessType: SalesBusinessType): "客户" | "经销商" {
  return businessType === "批发" ? "经销商" : "客户";
}

export function getModuleLabelForBusiness(businessType: SalesBusinessType): "销售" | "批发" {
  return businessType === "批发" ? "批发" : "销售";
}
