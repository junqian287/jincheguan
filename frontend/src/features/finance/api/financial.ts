import { apiClient } from "@/shared/lib/api/client";
import { getPurchaseOrder } from "@/features/procurement/purchase-order/api/purchase-order";
import type { PurchaseOrderDetail } from "@/features/procurement/purchase-order/types/purchase-order";
import { getPurchaseReturnOrder } from "@/features/procurement/purchase-return/api/purchase-return";
import type { PurchaseReturnOrderDetail } from "@/features/procurement/purchase-return/types/purchase-return";
import { getPurchaseExchangeOrder } from "@/features/procurement/purchase-exchange/api/purchase-exchange";
import type { PurchaseExchangeOrderDetail } from "@/features/procurement/purchase-exchange/types/purchase-exchange";
import { getStockInOrder } from "@/features/procurement/stock-in/api/stock-in";
import type { StockInOrderDetail } from "@/features/procurement/stock-in/types/stock-in";
import { getStockOutOrder } from "@/features/sales/stock-out/api/stock-out";
import type { StockOutOrderDetail } from "@/features/sales/stock-out/types/stock-out";
import { getSalesReturnOrder } from "@/features/sales/sales-return/api/sales-return";
import type { SalesReturnOrderDetail } from "@/features/sales/sales-return/types/sales-return";
import { getSalesExchangeOrder } from "@/features/sales/sales-exchange/api/sales-exchange";
import type { SalesExchangeOrderDetail } from "@/features/sales/sales-exchange/types/sales-exchange";
import type {
  FinancialAging,
  FinancialAgingEntryType,
  FinancialStatement,
  FinancialFilters,
  FinancialMeta,
  FinancialRelatedOrderDetail,
  FinancialRelatedOrderOption,
  FinancialPaymentPayload,
  FinancialRecord,
  FinancialRecordListResponse,
  FinancialRecordPayload,
  FinancialStats,
  RelatedOrderType,
} from "@/features/finance/types/financial";

const BASE = "/api/v1/financial-records";

export async function fetchFinancialRecords(
  filters: Partial<FinancialFilters>
): Promise<FinancialRecordListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.entry_type && filters.entry_type !== "全部") params.entry_type = filters.entry_type;
  if (filters.category && filters.category !== "全部") params.category = filters.category;
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.counterparty_name && filters.counterparty_name !== "全部") {
    params.counterparty_name = filters.counterparty_name;
  }
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<FinancialRecordListResponse>(BASE, { params });
  return res.data;
}

export async function fetchFinancialStats(): Promise<FinancialStats> {
  const res = await apiClient.get<FinancialStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchFinancialMeta(): Promise<FinancialMeta> {
  const res = await apiClient.get<FinancialMeta>(`${BASE}/meta`);
  return res.data;
}

export async function fetchFinancialRelatedOrderOptions(
  relatedOrderType: string,
  search?: string,
  limit = 50
): Promise<FinancialRelatedOrderOption[]> {
  const params: Record<string, string | number> = { related_order_type: relatedOrderType, limit };
  if (search?.trim()) params.search = search.trim();
  const res = await apiClient.get<FinancialRelatedOrderOption[]>(`${BASE}/related-order-options`, {
    params,
  });
  return res.data;
}

export async function fetchFinancialRelatedOrderDetail(
  relatedOrderType: RelatedOrderType,
  relatedOrderId: string
): Promise<FinancialRelatedOrderDetail> {
  if (relatedOrderType === "采购下单") {
    return mapPurchaseOrderDetail(await getPurchaseOrder(relatedOrderId));
  }
  if (relatedOrderType === "入库单") {
    return mapStockInOrderDetail(await getStockInOrder(relatedOrderId));
  }
  if (relatedOrderType === "出库单") {
    return mapStockOutOrderDetail(await getStockOutOrder(relatedOrderId));
  }
  if (relatedOrderType === "采购退货") {
    return mapPurchaseReturnOrderDetail(await getPurchaseReturnOrder(relatedOrderId));
  }
  if (relatedOrderType === "采购换货") {
    return mapPurchaseExchangeOrderDetail(await getPurchaseExchangeOrder(relatedOrderId));
  }
  if (relatedOrderType === "销售退货") {
    return mapSalesReturnOrderDetail(await getSalesReturnOrder(relatedOrderId));
  }
  if (relatedOrderType === "销售换货") {
    return mapSalesExchangeOrderDetail(await getSalesExchangeOrder(relatedOrderId));
  }
  throw new Error("该记录没有可查看的关联单据");
}

export async function fetchFinancialStatement(params: {
  counterparty_name: string;
  start_date?: string;
  end_date?: string;
}): Promise<FinancialStatement> {
  const res = await apiClient.get<FinancialStatement>(`${BASE}/statement`, {
    params,
  });
  return res.data;
}

export async function fetchFinancialAging(params: {
  entry_type?: FinancialAgingEntryType;
  counterparty_name?: string;
  as_of_date?: string;
}): Promise<FinancialAging> {
  const res = await apiClient.get<FinancialAging>(`${BASE}/aging`, {
    params,
  });
  return res.data;
}

export async function createFinancialRecord(payload: FinancialRecordPayload): Promise<FinancialRecord> {
  const res = await apiClient.post<FinancialRecord>(BASE, payload);
  return res.data;
}

export async function updateFinancialRecord(
  id: string,
  payload: FinancialRecordPayload
): Promise<FinancialRecord> {
  const res = await apiClient.put<FinancialRecord>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function payFinancialRecord(
  id: string,
  payload: FinancialPaymentPayload
): Promise<FinancialRecord> {
  const res = await apiClient.post<FinancialRecord>(`${BASE}/${id}/pay`, payload);
  return res.data;
}

export async function deleteFinancialRecord(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

function mapPurchaseOrderDetail(order: PurchaseOrderDetail): FinancialRelatedOrderDetail {
  return {
    id: order.id,
    related_order_type: "采购下单",
    order_no: order.order_no,
    status: order.status,
    occurred_at: order.ordered_at,
    counterparty_label: "供应商",
    counterparty_name: order.supplier_name,
    handler_name: order.handler_name,
    warehouse_name: null,
    account_name: null,
    outbound_type: null,
    total_vehicle_types: order.total_vehicle_types,
    total_quantity: order.total_quantity,
    total_amount: order.total_amount,
    remark: order.remark,
    attachment_count: 0,
    items: order.items.map((item) => ({
      id: item.id,
      vehicle_name: item.vehicle_name,
      brand: item.brand,
      vehicle_category: item.vehicle_category,
      vehicle_type: item.vehicle_type,
      battery_spec: item.battery_spec,
      sku_color: item.sku_color,
      quantity: item.quantity,
      unit_amount: item.unit_cost,
      unit_amount_label: "进价",
      line_total: item.line_total,
      frame_numbers: [],
      remark: item.remark,
    })),
  };
}

function mapStockInOrderDetail(order: StockInOrderDetail): FinancialRelatedOrderDetail {
  return {
    id: order.id,
    related_order_type: "入库单",
    order_no: order.order_no,
    status: order.status,
    occurred_at: order.inbound_at,
    counterparty_label: "供应商",
    counterparty_name: order.supplier_name,
    handler_name: order.handler_name,
    warehouse_name: order.warehouse_name,
    account_name: null,
    outbound_type: null,
    total_vehicle_types: order.total_vehicle_types,
    total_quantity: order.total_quantity,
    total_amount: order.total_amount,
    remark: null,
    attachment_count: 0,
    items: order.items.map((item) => ({
      id: item.id,
      vehicle_name: item.vehicle_name,
      brand: item.brand,
      vehicle_category: item.vehicle_category,
      vehicle_type: item.vehicle_type,
      battery_spec: item.battery_spec,
      sku_color: item.sku_color,
      quantity: item.quantity,
      unit_amount: item.unit_cost,
      unit_amount_label: "进价",
      line_total: item.line_total,
      frame_numbers: item.frame_numbers,
      remark: null,
    })),
  };
}

function mapStockOutOrderDetail(order: StockOutOrderDetail): FinancialRelatedOrderDetail {
  return {
    id: order.id,
    related_order_type: "出库单",
    order_no: order.order_no,
    status: order.status,
    occurred_at: order.outbound_at,
    counterparty_label: "客户",
    counterparty_name: order.customer_name,
    handler_name: order.handler_name,
    warehouse_name: order.warehouse_name,
    account_name: order.account_name,
    outbound_type: order.outbound_type,
    total_vehicle_types: order.total_vehicle_types,
    total_quantity: order.total_quantity,
    total_amount: order.total_amount,
    remark: order.remark,
    attachment_count: 0,
    items: order.items.map((item) => ({
      id: item.id,
      vehicle_name: item.vehicle_name,
      brand: item.brand,
      vehicle_category: item.vehicle_category,
      vehicle_type: item.vehicle_type,
      battery_spec: item.battery_spec,
      sku_color: item.sku_color,
      quantity: item.quantity,
      unit_amount: item.unit_price,
      unit_amount_label: "售价",
      line_total: item.line_total,
      frame_numbers: item.frame_numbers,
      remark: item.remark,
    })),
  };
}

function mapPurchaseReturnOrderDetail(order: PurchaseReturnOrderDetail): FinancialRelatedOrderDetail {
  return {
    id: order.id,
    related_order_type: "采购退货",
    order_no: order.order_no,
    status: order.status,
    occurred_at: order.return_at,
    counterparty_label: "供应商",
    counterparty_name: order.supplier_name,
    handler_name: order.handler_name,
    warehouse_name: order.warehouse_name,
    account_name: null,
    outbound_type: null,
    total_vehicle_types: order.total_vehicle_types,
    total_quantity: order.total_quantity,
    total_amount: order.total_amount,
    remark: order.remark,
    attachment_count: 0,
    items: order.items.map((item) => ({
      id: item.id,
      vehicle_name: item.vehicle_name,
      brand: item.brand,
      vehicle_category: item.vehicle_category,
      vehicle_type: item.vehicle_type,
      battery_spec: item.battery_spec,
      sku_color: item.sku_color,
      quantity: item.quantity,
      unit_amount: item.unit_cost,
      unit_amount_label: "进价",
      line_total: item.line_total,
      frame_numbers: item.frame_numbers,
      remark: item.remark,
    })),
  };
}

function mapPurchaseExchangeOrderDetail(order: PurchaseExchangeOrderDetail): FinancialRelatedOrderDetail {
  return {
    id: order.id,
    related_order_type: "采购换货",
    order_no: order.order_no,
    status: order.status,
    occurred_at: order.exchange_at,
    counterparty_label: "供应商",
    counterparty_name: order.supplier_name,
    handler_name: order.handler_name,
    warehouse_name: order.warehouse_name,
    account_name: null,
    outbound_type: null,
    total_vehicle_types: order.total_items,
    total_quantity: order.total_quantity,
    total_amount: absoluteMoney(order.total_difference_amount),
    remark: order.remark,
    attachment_count: 0,
    items: order.items.map((item) => ({
      id: item.id,
      vehicle_name: `${item.from_vehicle_name} -> ${item.to_vehicle_name}`,
      brand: "",
      vehicle_category: "换货",
      vehicle_type: null,
      battery_spec: null,
      sku_color: `${item.from_sku_color ?? "-"} -> ${item.to_sku_color ?? "-"}`,
      quantity: item.quantity,
      unit_amount: item.difference_amount,
      unit_amount_label: "补退差额",
      line_total: item.difference_amount,
      frame_numbers: [],
      remark: item.remark,
    })),
  };
}

function mapSalesReturnOrderDetail(order: SalesReturnOrderDetail): FinancialRelatedOrderDetail {
  return {
    id: order.id,
    related_order_type: "销售退货",
    order_no: order.order_no,
    status: order.status,
    occurred_at: order.return_at,
    counterparty_label: "客户",
    counterparty_name: order.customer_name,
    handler_name: order.handler_name,
    warehouse_name: order.warehouse_name,
    account_name: null,
    outbound_type: order.business_type,
    total_vehicle_types: order.total_vehicle_types,
    total_quantity: order.total_quantity,
    total_amount: order.total_amount,
    remark: order.remark,
    attachment_count: 0,
    items: order.items.map((item) => ({
      id: item.id,
      vehicle_name: item.vehicle_name,
      brand: item.brand,
      vehicle_category: item.vehicle_category,
      vehicle_type: item.vehicle_type,
      battery_spec: item.battery_spec,
      sku_color: item.sku_color,
      quantity: item.quantity,
      unit_amount: item.unit_price,
      unit_amount_label: "售价",
      line_total: item.line_total,
      frame_numbers: item.frame_numbers,
      remark: item.remark,
    })),
  };
}

function mapSalesExchangeOrderDetail(order: SalesExchangeOrderDetail): FinancialRelatedOrderDetail {
  return {
    id: order.id,
    related_order_type: "销售换货",
    order_no: order.order_no,
    status: order.status,
    occurred_at: order.exchange_at,
    counterparty_label: "客户",
    counterparty_name: order.customer_name,
    handler_name: order.handler_name,
    warehouse_name: order.warehouse_name,
    account_name: null,
    outbound_type: order.business_type,
    total_vehicle_types: order.total_items,
    total_quantity: order.total_quantity,
    total_amount: absoluteMoney(order.total_difference_amount),
    remark: order.remark,
    attachment_count: 0,
    items: order.items.map((item) => ({
      id: item.id,
      vehicle_name: `${item.from_vehicle_name} -> ${item.to_vehicle_name}`,
      brand: "",
      vehicle_category: "换货",
      vehicle_type: null,
      battery_spec: null,
      sku_color: `${item.from_sku_color ?? "-"} -> ${item.to_sku_color ?? "-"}`,
      quantity: item.quantity,
      unit_amount: item.difference_amount,
      unit_amount_label: "补退差额",
      line_total: item.difference_amount,
      frame_numbers: [...item.frame_numbers, ...item.to_frame_numbers],
      remark: item.remark,
    })),
  };
}

function absoluteMoney(value: string): string {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return Math.abs(amount).toFixed(2);
}
