"use client";

import type { PurchaseExchangeOrderDetail } from "@/features/procurement/purchase-exchange/types/purchase-exchange";
import type { PurchaseOrderDetail } from "@/features/procurement/purchase-order/types/purchase-order";
import type { PurchaseReturnOrderDetail } from "@/features/procurement/purchase-return/types/purchase-return";
import type { SalesExchangeOrderDetail } from "@/features/sales/sales-exchange/types/sales-exchange";
import type { SalesReturnOrderDetail } from "@/features/sales/sales-return/types/sales-return";
import type { StockInOrderDetail } from "@/features/procurement/stock-in/types/stock-in";
import type { StockOutOrderDetail } from "@/features/sales/stock-out/types/stock-out";
import { getProductVariantLabel } from "@/features/procurement/lib/product-presentation";
import { downloadCsvFile } from "@/shared/lib/csv";
import { formatPrice } from "@/shared/lib/utils";

function formatDateTime(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function printStructuredDocument({
  title,
  subtitleLines,
  metrics,
  columns,
  rows,
  notes = [],
  numericColumns = [],
}: {
  title: string;
  subtitleLines: string[];
  metrics: Array<{ label: string; value: string }>;
  columns: string[];
  rows: string[][];
  notes?: string[];
  numericColumns?: number[];
}) {
  const popup = window.open("", "_blank", "noopener,noreferrer,width=1200,height=820");
  if (!popup) return;

  const headerHtml = subtitleLines
    .filter(Boolean)
    .map((line) => `<div>${escapeHtml(line)}</div>`)
    .join("");
  const metricHtml = metrics
    .map(
      (metric) => `
        <div class="metric">
          <div class="metric-label">${escapeHtml(metric.label)}</div>
          <div class="metric-value">${escapeHtml(metric.value)}</div>
        </div>
      `
    )
    .join("");
  const rowHtml = rows
    .map(
      (row) => `
        <tr>
          ${row
            .map((cell, index) => {
              const className = numericColumns.includes(index) ? "num" : "";
              return `<td class="${className}">${escapeHtml(cell)}</td>`;
            })
            .join("")}
        </tr>
      `
    )
    .join("");
  const notesHtml = notes.length
    ? `<div class="notes">${notes.map((item) => `<div>${escapeHtml(item)}</div>`).join("")}</div>`
    : "";

  popup.document.write(`
    <html>
      <head>
        <meta charset="utf-8" />
        <title>${escapeHtml(title)}</title>
        <style>
          body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #111827; padding: 32px; }
          h1 { margin: 0 0 10px; font-size: 24px; }
          .meta { color: #4b5563; font-size: 13px; line-height: 1.7; margin-bottom: 20px; }
          .metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 20px; }
          .metric { border: 1px solid #e5e7eb; border-radius: 14px; padding: 14px; }
          .metric-label { color: #6b7280; font-size: 12px; }
          .metric-value { margin-top: 8px; font-size: 18px; font-weight: 600; }
          table { width: 100%; border-collapse: collapse; font-size: 12px; }
          th, td { border: 1px solid #e5e7eb; padding: 10px 8px; text-align: left; vertical-align: top; }
          th { background: #f9fafb; color: #6b7280; }
          .num { text-align: right; }
          .notes { margin-top: 18px; border: 1px solid #e5e7eb; border-radius: 14px; padding: 14px; font-size: 12px; color: #4b5563; line-height: 1.8; }
        </style>
      </head>
      <body>
        <h1>${escapeHtml(title)}</h1>
        <div class="meta">${headerHtml}</div>
        <div class="metrics">${metricHtml}</div>
        <table>
          <thead>
            <tr>${columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr>
          </thead>
          <tbody>${rowHtml}</tbody>
        </table>
        ${notesHtml}
      </body>
    </html>
  `);
  popup.document.close();
  popup.focus();
  popup.print();
}

export function exportPurchaseOrderDetailCsv(order: PurchaseOrderDetail) {
  downloadCsvFile(`purchase-order-${order.order_no}.csv`, [
    ["采购下单明细"],
    ["单号", order.order_no],
    ["状态", order.status],
    ["下单日期", formatDateTime(order.ordered_at)],
    ["供应商", order.supplier_name ?? ""],
    ["经办人", order.handler_name ?? ""],
    ["总数量", order.total_quantity],
    ["总金额", order.total_amount],
    ["备注", order.remark ?? ""],
    [],
    ["商品类型", "商品", "规格/款式", "数量", "单价", "小计", "备注"],
    ...order.items.map((item) => [
      item.product_type,
      item.vehicle_name,
      getProductVariantLabel(item),
      item.quantity,
      item.unit_cost,
      item.line_total,
      item.remark ?? "",
    ]),
  ]);
}

export function printPurchaseOrder(order: PurchaseOrderDetail) {
  printStructuredDocument({
    title: `采购下单 ${order.order_no}`,
    subtitleLines: [
      `状态：${order.status}`,
      `下单时间：${formatDateTime(order.ordered_at)}`,
      `打印时间：${formatDateTime(new Date().toISOString())}`,
    ],
    metrics: [
      { label: "供应商", value: order.supplier_name ?? "—" },
      { label: "经办人", value: order.handler_name ?? "—" },
      { label: "商品种类", value: String(order.total_vehicle_types) },
      { label: "总数量", value: String(order.total_quantity) },
      { label: "总金额", value: `¥${formatPrice(order.total_amount)}` },
      { label: "已入库时间", value: formatDateTime(order.inbound_at) },
    ],
    columns: ["商品类型", "商品", "规格/款式", "数量", "单价", "小计", "备注"],
    rows: order.items.map((item) => [
      item.product_type,
      item.vehicle_name,
      getProductVariantLabel(item),
      String(item.quantity),
      `¥${formatPrice(item.unit_cost)}`,
      `¥${formatPrice(item.line_total)}`,
      item.remark ?? "",
    ]),
    notes: order.remark ? [`备注：${order.remark}`] : [],
    numericColumns: [3, 4, 5],
  });
}

export function exportStockInOrderDetailCsv(order: StockInOrderDetail) {
  const showAmount = order.total_amount != null;
  downloadCsvFile(`stock-in-${order.order_no}.csv`, [
    ["入库单明细"],
    ["单号", order.order_no],
    ["状态", order.status],
    ["入库日期", formatDateTime(order.inbound_at)],
    ["供应商", order.supplier_name ?? ""],
    ["仓库", order.warehouse_name],
    ["经办人", order.handler_name ?? ""],
    ["总数量", order.total_quantity],
    ...(showAmount ? ([["总金额", order.total_amount]] as Array<Array<string | number | null>>) : []),
    [],
    showAmount
      ? ["商品类型", "商品", "规格/款式", "数量", "单价", "小计", "追踪信息"]
      : ["商品类型", "商品", "规格/款式", "数量", "追踪信息"],
    ...order.items.map((item) => [
      item.product_type,
      item.vehicle_name,
      getProductVariantLabel(item),
      item.quantity,
      ...(showAmount ? [item.unit_cost, item.line_total] : []),
      item.requires_frame_tracking ? item.frame_numbers.join("、") : "按数量管理",
    ]),
  ]);
}

export function printStockInOrder(order: StockInOrderDetail) {
  const showAmount = order.total_amount != null;
  printStructuredDocument({
    title: `入库单 ${order.order_no}`,
    subtitleLines: [
      `状态：${order.status}`,
      `入库时间：${formatDateTime(order.inbound_at)}`,
      `打印时间：${formatDateTime(new Date().toISOString())}`,
    ],
    metrics: [
      { label: "供应商", value: order.supplier_name ?? "—" },
      { label: "仓库", value: order.warehouse_name },
      { label: "经办人", value: order.handler_name ?? "—" },
      { label: "商品种类", value: String(order.total_vehicle_types) },
      { label: "总数量", value: String(order.total_quantity) },
      ...(showAmount ? [{ label: "总金额", value: `¥${formatPrice(order.total_amount)}` }] : []),
    ],
    columns: showAmount
      ? ["商品类型", "商品", "规格/款式", "数量", "单价", "小计", "追踪信息"]
      : ["商品类型", "商品", "规格/款式", "数量", "追踪信息"],
    rows: order.items.map((item) => [
      item.product_type,
      item.vehicle_name,
      getProductVariantLabel(item),
      String(item.quantity),
      ...(showAmount ? [`¥${formatPrice(item.unit_cost)}`, `¥${formatPrice(item.line_total)}`] : []),
      item.requires_frame_tracking ? item.frame_numbers.join("、") || "—" : "按数量管理",
    ]),
    notes: [],
    numericColumns: showAmount ? [3, 4, 5] : [3],
  });
}

export function exportStockOutOrderDetailCsv(order: StockOutOrderDetail) {
  downloadCsvFile(`stock-out-${order.order_no}.csv`, [
    ["出库单明细"],
    ["单号", order.order_no],
    ["状态", order.status],
    ["特殊状态", order.special_status],
    ["出库类型", order.outbound_type],
    ["出库日期", formatDateTime(order.outbound_at)],
    ["客户", order.customer_name ?? ""],
    ["仓库", order.warehouse_name],
    ["收款账户", order.account_name ?? ""],
    ["经办人", order.handler_name ?? ""],
    ["总数量", order.total_quantity],
    ["总金额", order.total_amount],
    ["备注", order.remark ?? ""],
    [],
    ["车型", "颜色", "数量", "单价", "小计", "车架号", "备注"],
    ...order.items.map((item) => [
      item.vehicle_name,
      item.sku_color ?? "",
      item.quantity,
      item.unit_price,
      item.line_total,
      item.frame_numbers.join("、"),
      item.remark ?? "",
    ]),
  ]);
}

export function printStockOutOrder(order: StockOutOrderDetail) {
  printStructuredDocument({
    title: `出库单 ${order.order_no}`,
    subtitleLines: [
      `状态：${order.status} / ${order.special_status}`,
      `出库时间：${formatDateTime(order.outbound_at)}`,
      `打印时间：${formatDateTime(new Date().toISOString())}`,
    ],
    metrics: [
      { label: "出库类型", value: order.outbound_type },
      { label: "客户", value: order.customer_name ?? "—" },
      { label: "仓库", value: order.warehouse_name },
      { label: "收款账户", value: order.account_name ?? "—" },
      { label: "经办人", value: order.handler_name ?? "—" },
      { label: "总数量", value: String(order.total_quantity) },
      { label: "总金额", value: `¥${formatPrice(order.total_amount)}` },
      { label: "特殊状态", value: order.special_status },
    ],
    columns: ["车型", "颜色", "数量", "单价", "小计", "车架号", "备注"],
    rows: order.items.map((item) => [
      item.vehicle_name,
      item.sku_color ?? "—",
      String(item.quantity),
      `¥${formatPrice(item.unit_price)}`,
      `¥${formatPrice(item.line_total)}`,
      item.frame_numbers.join("、") || "—",
      item.remark ?? "",
    ]),
    notes: order.remark ? [`备注：${order.remark}`] : [],
    numericColumns: [2, 3, 4],
  });
}

export function exportPurchaseReturnOrderDetailCsv(order: PurchaseReturnOrderDetail) {
  downloadCsvFile(`purchase-return-${order.order_no}.csv`, [
    ["采购退货单明细"],
    ["单号", order.order_no],
    ["状态", order.status],
    ["退货日期", formatDateTime(order.return_at)],
    ["供应商", order.supplier_name ?? ""],
    ["仓库", order.warehouse_name],
    ["经办人", order.handler_name ?? ""],
    ["总数量", order.total_quantity],
    ["总金额", order.total_amount],
    ["备注", order.remark ?? ""],
    [],
    ["车型", "颜色", "数量", "单价", "小计", "车架号", "备注"],
    ...order.items.map((item) => [
      item.vehicle_name,
      item.sku_color ?? "",
      item.quantity,
      item.unit_cost,
      item.line_total,
      item.frame_numbers.join("、"),
      item.remark ?? "",
    ]),
  ]);
}

export function printPurchaseReturnOrder(order: PurchaseReturnOrderDetail) {
  printStructuredDocument({
    title: `采购退货单 ${order.order_no}`,
    subtitleLines: [
      `状态：${order.status}`,
      `退货时间：${formatDateTime(order.return_at)}`,
      `打印时间：${formatDateTime(new Date().toISOString())}`,
    ],
    metrics: [
      { label: "供应商", value: order.supplier_name ?? "—" },
      { label: "仓库", value: order.warehouse_name },
      { label: "经办人", value: order.handler_name ?? "—" },
      { label: "商品种类", value: String(order.total_vehicle_types) },
      { label: "总数量", value: String(order.total_quantity) },
      { label: "总金额", value: `¥${formatPrice(order.total_amount)}` },
    ],
    columns: ["车型", "颜色", "数量", "单价", "小计", "车架号", "备注"],
    rows: order.items.map((item) => [
      item.vehicle_name,
      item.sku_color ?? "—",
      String(item.quantity),
      `¥${formatPrice(item.unit_cost)}`,
      `¥${formatPrice(item.line_total)}`,
      item.frame_numbers.join("、") || "—",
      item.remark ?? "",
    ]),
    notes: order.remark ? [`备注：${order.remark}`] : [],
    numericColumns: [2, 3, 4],
  });
}

export function exportPurchaseExchangeOrderDetailCsv(order: PurchaseExchangeOrderDetail) {
  downloadCsvFile(`purchase-exchange-${order.order_no}.csv`, [
    ["采购换货单明细"],
    ["单号", order.order_no],
    ["状态", order.status],
    ["换货日期", formatDateTime(order.exchange_at)],
    ["供应商", order.supplier_name ?? ""],
    ["仓库", order.warehouse_name],
    ["经办人", order.handler_name ?? ""],
    ["换货条目", order.total_items],
    ["总数量", order.total_quantity],
    ["补差金额", order.total_difference_amount],
    ["备注", order.remark ?? ""],
    [],
    ["换出车型", "换出颜色", "换入车型", "换入颜色", "数量", "补差", "备注"],
    ...order.items.map((item) => [
      item.from_vehicle_name,
      item.from_sku_color ?? "",
      item.to_vehicle_name,
      item.to_sku_color ?? "",
      item.quantity,
      item.difference_amount,
      item.remark ?? "",
    ]),
  ]);
}

export function printPurchaseExchangeOrder(order: PurchaseExchangeOrderDetail) {
  printStructuredDocument({
    title: `采购换货单 ${order.order_no}`,
    subtitleLines: [
      `状态：${order.status}`,
      `换货时间：${formatDateTime(order.exchange_at)}`,
      `打印时间：${formatDateTime(new Date().toISOString())}`,
    ],
    metrics: [
      { label: "供应商", value: order.supplier_name ?? "—" },
      { label: "仓库", value: order.warehouse_name },
      { label: "经办人", value: order.handler_name ?? "—" },
      { label: "换货条目", value: String(order.total_items) },
      { label: "总数量", value: String(order.total_quantity) },
      { label: "补差金额", value: `¥${formatPrice(order.total_difference_amount)}` },
    ],
    columns: ["换出车型", "换出颜色", "换入车型", "换入颜色", "数量", "补差", "备注"],
    rows: order.items.map((item) => [
      item.from_vehicle_name,
      item.from_sku_color ?? "—",
      item.to_vehicle_name,
      item.to_sku_color ?? "—",
      String(item.quantity),
      `¥${formatPrice(item.difference_amount)}`,
      item.remark ?? "",
    ]),
    notes: order.remark ? [`备注：${order.remark}`] : [],
    numericColumns: [4, 5],
  });
}

export function exportSalesReturnOrderDetailCsv(
  order: SalesReturnOrderDetail,
  moduleLabel = "销售",
  filenamePrefix = "sales-return"
) {
  downloadCsvFile(`${filenamePrefix}-${order.order_no}.csv`, [
    [`${moduleLabel}退货单明细`],
    ["单号", order.order_no],
    ["状态", order.status],
    ["退货日期", formatDateTime(order.return_at)],
    ["原出库单", order.source_stock_out_order_no ?? ""],
    ["客户", order.customer_name ?? ""],
    ["仓库", order.warehouse_name],
    ["经办人", order.handler_name ?? ""],
    ["总数量", order.total_quantity],
    ["总金额", order.total_amount],
    ["备注", order.remark ?? ""],
    [],
    ["车型", "颜色", "数量", "单价", "小计", "车架号", "备注"],
    ...order.items.map((item) => [
      item.vehicle_name,
      item.sku_color ?? "",
      item.quantity,
      item.unit_price,
      item.line_total,
      item.frame_numbers.join("、"),
      item.remark ?? "",
    ]),
  ]);
}

export function printSalesReturnOrder(order: SalesReturnOrderDetail, moduleLabel = "销售") {
  printStructuredDocument({
    title: `${moduleLabel}退货单 ${order.order_no}`,
    subtitleLines: [
      `状态：${order.status}`,
      `退货时间：${formatDateTime(order.return_at)}`,
      `打印时间：${formatDateTime(new Date().toISOString())}`,
    ],
    metrics: [
      { label: "客户", value: order.customer_name ?? "—" },
      { label: "原出库单", value: order.source_stock_out_order_no ?? "—" },
      { label: "仓库", value: order.warehouse_name },
      { label: "经办人", value: order.handler_name ?? "—" },
      { label: "商品种类", value: String(order.total_vehicle_types) },
      { label: "总数量", value: String(order.total_quantity) },
      { label: "总金额", value: `¥${formatPrice(order.total_amount)}` },
    ],
    columns: ["车型", "颜色", "数量", "单价", "小计", "车架号", "备注"],
    rows: order.items.map((item) => [
      item.vehicle_name,
      item.sku_color ?? "—",
      String(item.quantity),
      `¥${formatPrice(item.unit_price)}`,
      `¥${formatPrice(item.line_total)}`,
      item.frame_numbers.join("、") || "—",
      item.remark ?? "",
    ]),
    notes: order.remark ? [`备注：${order.remark}`] : [],
    numericColumns: [2, 3, 4],
  });
}

export function exportSalesExchangeOrderDetailCsv(
  order: SalesExchangeOrderDetail,
  moduleLabel = "销售",
  filenamePrefix = "sales-exchange"
) {
  downloadCsvFile(`${filenamePrefix}-${order.order_no}.csv`, [
    [`${moduleLabel}换货单明细`],
    ["单号", order.order_no],
    ["状态", order.status],
    ["换货日期", formatDateTime(order.exchange_at)],
    ["原出库单", order.source_stock_out_order_no ?? ""],
    ["客户", order.customer_name ?? ""],
    ["仓库", order.warehouse_name],
    ["经办人", order.handler_name ?? ""],
    ["换货条目", order.total_items],
    ["总数量", order.total_quantity],
    ["补差金额", order.total_difference_amount],
    ["备注", order.remark ?? ""],
    [],
    ["换出车型", "换出颜色", "换出车架号", "换入车型", "换入颜色", "换入车架号", "数量", "补差", "备注"],
    ...order.items.map((item) => [
      item.from_vehicle_name,
      item.from_sku_color ?? "",
      item.frame_numbers.join("、"),
      item.to_vehicle_name,
      item.to_sku_color ?? "",
      item.to_frame_numbers.join("、"),
      item.quantity,
      item.difference_amount,
      item.remark ?? "",
    ]),
  ]);
}

export function printSalesExchangeOrder(order: SalesExchangeOrderDetail, moduleLabel = "销售") {
  printStructuredDocument({
    title: `${moduleLabel}换货单 ${order.order_no}`,
    subtitleLines: [
      `状态：${order.status}`,
      `换货时间：${formatDateTime(order.exchange_at)}`,
      `打印时间：${formatDateTime(new Date().toISOString())}`,
    ],
    metrics: [
      { label: "客户", value: order.customer_name ?? "—" },
      { label: "原出库单", value: order.source_stock_out_order_no ?? "—" },
      { label: "仓库", value: order.warehouse_name },
      { label: "经办人", value: order.handler_name ?? "—" },
      { label: "换货条目", value: String(order.total_items) },
      { label: "总数量", value: String(order.total_quantity) },
      { label: "补差金额", value: `¥${formatPrice(order.total_difference_amount)}` },
    ],
    columns: ["换出车型", "换出颜色", "换出车架号", "换入车型", "换入颜色", "换入车架号", "数量", "补差", "备注"],
    rows: order.items.map((item) => [
      item.from_vehicle_name,
      item.from_sku_color ?? "—",
      item.frame_numbers.join("、") || "—",
      item.to_vehicle_name,
      item.to_sku_color ?? "—",
      item.to_frame_numbers.join("、") || "—",
      String(item.quantity),
      `¥${formatPrice(item.difference_amount)}`,
      item.remark ?? "",
    ]),
    notes: order.remark ? [`备注：${order.remark}`] : [],
    numericColumns: [6, 7],
  });
}
