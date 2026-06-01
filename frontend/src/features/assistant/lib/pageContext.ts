import type { AssistantPageContext } from "@/features/assistant/types/assistant";

export type AssistantPageContextOverride = Partial<AssistantPageContext>;

export type SearchParamsLike = {
  forEach(callback: (value: string, key: string) => void): void;
  toString(): string;
};

type ContextListener = () => void;

let activeOverride: AssistantPageContextOverride | null = null;
let activeOverrideToken = 0;
const contextListeners = new Set<ContextListener>();

function notifyContextListeners() {
  contextListeners.forEach((listener) => listener());
}

export function setAssistantPageContextOverride(override: AssistantPageContextOverride | null) {
  const token = ++activeOverrideToken;
  activeOverride = override;
  notifyContextListeners();

  return () => {
    if (activeOverrideToken !== token) return;
    activeOverride = null;
    notifyContextListeners();
  };
}

export function getAssistantPageContextOverride() {
  return activeOverride;
}

export function subscribeAssistantPageContextOverride(listener: ContextListener) {
  contextListeners.add(listener);
  return () => contextListeners.delete(listener);
}

export function buildAssistantPageContext(
  pathname: string,
  searchParams: SearchParamsLike
): AssistantPageContext {
  const filters: Record<string, unknown> = {};
  searchParams.forEach((value, key) => {
    if (filters[key] === undefined) {
      filters[key] = value;
      return;
    }
    const current = filters[key];
    filters[key] = Array.isArray(current) ? [...current, value] : [current, value];
  });

  return {
    current_path: searchParams.toString() ? `${pathname}?${searchParams.toString()}` : pathname,
    page_title: typeof document === "undefined" ? null : document.title,
    resource_type: inferResourceType(pathname),
    resource_id: inferResourceId(pathname, filters),
    filters,
  };
}

export function mergeAssistantPageContext(
  base: AssistantPageContext,
  override: AssistantPageContextOverride | null
): AssistantPageContext {
  if (!override) return base;

  return {
    current_path: override.current_path === undefined ? base.current_path : override.current_path,
    page_title: override.page_title === undefined ? base.page_title : override.page_title,
    resource_type: override.resource_type === undefined ? base.resource_type : override.resource_type,
    resource_id: override.resource_id === undefined ? base.resource_id : override.resource_id,
    filters: {
      ...(base.filters ?? {}),
      ...(override.filters ?? {}),
    },
  };
}

export function inferResourceId(pathname: string, filters: Record<string, unknown>): string | null {
  const fromPath = pathname
    .split("/")
    .map((item) => item.trim())
    .find(isLikelyResourceIdentifier);
  if (fromPath) return fromPath;

  for (const key of [
    "resource_id",
    "resourceId",
    "id",
    "order_id",
    "orderId",
    "order_no",
    "orderNo",
    "document_id",
    "documentId",
    "document_no",
    "documentNo",
    "record_id",
    "recordId",
    "record_no",
    "recordNo",
    "financial_record_no",
    "financialRecordNo",
    "financial_record_id",
    "financialRecordId",
    "product_id",
    "productId",
    "vehicle_id",
    "vehicleId",
    "counterparty_id",
    "counterpartyId",
    "account_id",
    "accountId",
    "warehouse_id",
    "warehouseId",
    "color_group_id",
    "colorGroupId",
    "user_id",
    "userId",
    "company_id",
    "companyId",
    "platform_company_id",
    "platformCompanyId",
    "audit_log_id",
    "auditLogId",
    "log_id",
    "logId",
    "knowledge_key",
    "knowledgeKey",
    "article_key",
    "articleKey",
    "related_order_id",
    "relatedOrderId",
  ]) {
    const value = filters[key];
    if (typeof value === "string" && isLikelyResourceIdentifier(value)) {
      return value.trim();
    }
  }

  for (const key of ["knowledge_key", "knowledgeKey", "article_key", "articleKey"]) {
    const value = filters[key];
    if (typeof value === "string" && isLikelyKnowledgeIdentifier(value)) {
      return value.trim();
    }
  }
  return null;
}

export function isLikelyResourceIdentifier(value: string) {
  const text = value.trim();
  if (!text || text.length > 80) return false;
  return (
    /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(text) ||
    /^(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW|JY)\d{6,}$/i.test(text) ||
    /^(?=.*\d)[A-Z0-9]{10,30}$/i.test(text)
  );
}

export function isLikelyKnowledgeIdentifier(value: string) {
  const text = value.trim();
  if (!text || text.length > 80) return false;
  return /^[a-zA-Z0-9_\-\u4e00-\u9fff]+$/.test(text);
}

export function inferResourceType(pathname: string): string | null {
  if (pathname.startsWith("/reference/color-groups")) return "color_group";
  if (pathname.startsWith("/stock/warehouses") || pathname.startsWith("/settings/warehouses")) {
    return "warehouse";
  }
  if (pathname.startsWith("/settings/business")) return "business_settings";
  if (pathname.startsWith("/system-users")) return "admin_user";
  if (pathname.startsWith("/platform/companies")) return "platform_company";
  if (pathname.startsWith("/audit-logs") || pathname.startsWith("/platform/audit")) return "audit_log";
  if (pathname.startsWith("/assistant/knowledge")) return "knowledge_article";
  if (pathname.startsWith("/settings/profile") || pathname.startsWith("/profile")) return "profile";
  if (pathname.startsWith("/stock-in")) return "stock_in_order";
  if (pathname.startsWith("/stock-out")) return "stock_out_order";
  if (pathname.startsWith("/purchase")) return "purchase_document";
  if (pathname.startsWith("/sales") || pathname.startsWith("/wholesale")) return "sales_document";
  if (pathname.startsWith("/inventory")) return "product";
  if (pathname.startsWith("/stock")) return "inventory";
  if (pathname.startsWith("/finance")) return "financial_record";
  if (pathname.startsWith("/accounts")) return "account";
  if (pathname.startsWith("/counterparties")) return "counterparty";
  if (pathname.startsWith("/vehicle-status")) return "vehicle_unit";
  if (pathname.startsWith("/inspection")) return "inspection";
  if (pathname.startsWith("/dashboard")) return "dashboard";
  if (pathname.startsWith("/assistant")) return "assistant";
  return null;
}
