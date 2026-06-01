import type { AssistantPageContext } from "@/features/assistant/types/assistant";

export interface AssistantContextualPrompt {
  label: string;
  prompt: string;
}

const FORM_RESOURCE_TYPES = new Set([
  "purchase_order_form",
  "stock_in_form",
  "purchase_return_form",
  "purchase_exchange_form",
  "stock_out_form",
  "sales_return_form",
  "sales_exchange_form",
]);

const DRAFT_LABEL_BY_RESOURCE_TYPE: Record<string, string> = {
  purchase_order: "采购草稿",
  stock_in_order: "入库草稿",
  purchase_return_order: "采购退货草稿",
  purchase_exchange_order: "采购换货草稿",
  stock_out_order: "销售出库草稿",
  sales_return_order: "销售退货草稿",
  sales_exchange_order: "销售换货草稿",
};

const DEFAULT_ASSISTANT_PROMPTS: AssistantContextualPrompt[] = [
  { label: "经营概览", prompt: "今天经营情况" },
  { label: "查库存", prompt: "现在库存里面有多少辆车" },
  { label: "查客户", prompt: "帮我查一下张三" },
  { label: "开单", prompt: "帮客户开一单" },
];

export function buildAssistantContextualPrompts(
  context: AssistantPageContext | null | undefined
): AssistantContextualPrompt[] {
  if (!context) return DEFAULT_ASSISTANT_PROMPTS;

  const resourceType = String(context.resource_type || "");
  const filters = context.filters ?? {};
  const prompts: AssistantContextualPrompt[] = [];

  if (!resourceType || resourceType === "assistant") {
    return DEFAULT_ASSISTANT_PROMPTS;
  }

  if (FORM_RESOURCE_TYPES.has(resourceType) || hasFormItems(filters)) {
    prompts.push({ label: "存草稿", prompt: "这单先存草稿" });
    return prompts;
  }

  const draftLabel = DRAFT_LABEL_BY_RESOURCE_TYPE[resourceType];
  const orderNo = firstText(filters.order_no, filters.document_no, context.resource_id);
  const status = firstText(filters.status);
  if (draftLabel && orderNo) {
    if (status?.includes("草稿")) {
      prompts.push({ label: "确认草稿", prompt: `确认这张${draftLabel}` });
      prompts.push({ label: "删除草稿", prompt: "删掉这张草稿" });
    } else {
      prompts.push({ label: "查单据", prompt: "这张单怎么样" });
    }
    return prompts;
  }

  if (resourceType === "product") {
    const productName = firstText(filters.product_name, filters.model_name, filters.vehicle_name);
    prompts.push({
      label: "查库存",
      prompt: productName ? `${productName} 库存多少` : "这款车库存多少",
    });
    prompts.push({ label: "可卖车架号", prompt: "这款车有哪些车架号能卖" });
    prompts.push({ label: "开单", prompt: productName ? `帮客户开一单 ${productName}` : "帮客户开一单这款车" });
    return prompts;
  }

  if (resourceType === "vehicle_unit") {
    const frameNumber = firstFrameNumber(filters.frame_number, filters.frame_numbers, context.resource_id);
    prompts.push({
      label: "查手续",
      prompt: frameNumber ? `车架号 ${frameNumber} 手续办到哪` : "这辆车手续办到哪",
    });
    prompts.push({ label: "调拨", prompt: frameNumber ? `调拨车架号 ${frameNumber}` : "调拨这辆车" });
    return prompts;
  }

  if (resourceType === "counterparty") {
    const name = firstText(filters.counterparty_name, filters.customer_name, filters.supplier_name, filters.name);
    prompts.push({
      label: "查资料",
      prompt: name ? `${name}是谁？` : "这个客户联系方式",
    });
    prompts.push({ label: "往来账", prompt: "这个客户往来账" });
    return prompts;
  }

  if (resourceType === "financial_record") {
    const recordNo = firstText(filters.record_no, filters.financial_record_no, context.resource_id);
    prompts.push({
      label: "查流水",
      prompt: recordNo ? `查流水 ${recordNo}` : "这笔流水详情",
    });
    return prompts;
  }

  if (resourceType === "account") {
    const accountName = firstText(filters.account_name, filters.account, filters.name);
    prompts.push({
      label: "查余额",
      prompt: accountName ? `${accountName} 余额多少` : "这个账户余额多少",
    });
    prompts.push({
      label: "查流水",
      prompt: accountName ? `${accountName} 流水` : "这个账户流水",
    });
    return prompts;
  }

  if (resourceType === "warehouse") {
    const warehouseName = firstText(filters.warehouse_name, filters.name);
    prompts.push({
      label: "查仓库",
      prompt: warehouseName ? `${warehouseName} 仓库资料` : "这个仓库资料",
    });
    prompts.push({ label: "停用仓库", prompt: warehouseName ? `把${warehouseName}停用` : "把这个仓库停用" });
    return prompts;
  }

  if (resourceType === "color_group") {
    const groupName = firstText(filters.color_group_name, filters.color_group, filters.name);
    prompts.push({
      label: "查颜色",
      prompt: groupName ? `${groupName} 有哪些颜色` : "这个颜色组有哪些颜色",
    });
    prompts.push({ label: "加颜色", prompt: groupName ? `给${groupName}加一个颜色` : "给这个颜色组加一个颜色" });
    return prompts;
  }

  if (resourceType === "admin_user") {
    const account = firstText(filters.username, filters.admin_user, filters.real_name);
    prompts.push({
      label: "查权限",
      prompt: account ? `${account} 有哪些权限` : "这个账号有哪些权限",
    });
    prompts.push({ label: "查角色", prompt: account ? `${account} 是什么角色` : "这个账号是什么角色" });
    return prompts;
  }

  if (resourceType === "platform_company") {
    const companyName = firstText(filters.company_name, filters.company, filters.name);
    prompts.push({
      label: "查公司",
      prompt: companyName ? `${companyName} 开通状态` : "这家公司开通状态",
    });
    prompts.push({
      label: "重置密码",
      prompt: companyName ? `重置${companyName}管理员密码` : "重置这家公司管理员密码",
    });
    return prompts;
  }

  if (resourceType === "audit_log") {
    const resourceName = firstText(filters.resource_no, filters.resource_name, filters.summary);
    prompts.push({
      label: "查操作",
      prompt: resourceName ? `谁操作过 ${resourceName}` : "这条审计日志详情",
    });
    return prompts;
  }

  if (resourceType === "business_settings") {
    prompts.push({ label: "查参数", prompt: "当前经营参数" });
    prompts.push({ label: "库存预警", prompt: "库存预警值是多少" });
    return prompts;
  }

  if (resourceType === "profile") {
    prompts.push({ label: "我的资料", prompt: "我的账号信息" });
    prompts.push({ label: "修改密码", prompt: "修改我的登录密码" });
    return prompts;
  }

  if (resourceType === "knowledge_article") {
    const title = firstText(filters.title, filters.knowledge_key, filters.article_key, context.resource_id);
    prompts.push({
      label: "查知识",
      prompt: title ? `${title} 这条知识是什么` : "知识库里有哪些规则",
    });
    prompts.push({ label: "记知识", prompt: "记一条知识" });
    return prompts;
  }

  if (resourceType === "inspection_task") {
    const taskNo = firstText(filters.task_no, filters.task_id, context.resource_id);
    prompts.push({
      label: "查验车",
      prompt: taskNo ? `验车任务 ${taskNo} 进度` : "这个验车任务进度",
    });
    return prompts;
  }

  if (resourceType === "inspection") {
    prompts.push({ label: "待验车", prompt: "哪些车待验车" });
    prompts.push({ label: "验车任务", prompt: "有哪些验车任务" });
    return prompts;
  }

  if (resourceType === "inventory") {
    prompts.push({ label: "库存总览", prompt: "现在库存里面有多少辆车" });
    prompts.push({ label: "库存风险", prompt: "库存风险有哪些" });
    return prompts;
  }

  if (resourceType === "purchase_document") {
    prompts.push({ label: "采购单据", prompt: "这个月采购单据有哪些" });
    prompts.push({ label: "待处理", prompt: "采购有哪些待处理事项" });
    return prompts;
  }

  if (resourceType === "sales_document") {
    prompts.push({ label: "销售单据", prompt: "这个月销售单据有哪些" });
    prompts.push({ label: "销售统计", prompt: "这个月销售额多少" });
    return prompts;
  }

  if (resourceType === "dashboard") {
    prompts.push({ label: "经营概览", prompt: "今天经营情况" });
    prompts.push({ label: "库存风险", prompt: "库存风险有哪些" });
    return prompts;
  }

  return prompts.length > 0 ? prompts : DEFAULT_ASSISTANT_PROMPTS;
}

function hasFormItems(filters: Record<string, unknown>) {
  return Object.keys(filters).some((key) => key.endsWith("_form_items"));
}

function firstText(...values: unknown[]) {
  for (const value of values) {
    if (typeof value !== "string") continue;
    const trimmed = value.trim();
    if (trimmed && trimmed !== "全部") return trimmed;
  }
  return null;
}

function firstFrameNumber(...values: unknown[]) {
  for (const value of values) {
    if (typeof value === "string") {
      const frameNumber = extractFrameNumber(value);
      if (frameNumber) return frameNumber;
      continue;
    }
    if (Array.isArray(value)) {
      for (const item of value) {
        const frameNumber = extractFrameNumber(String(item));
        if (frameNumber) return frameNumber;
      }
    }
  }
  return null;
}

function extractFrameNumber(value: string) {
  const match = value.trim().toUpperCase().match(/[A-Z0-9]{10,30}/);
  return match?.[0] ?? null;
}
