"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "next/navigation";
import { ArchiveX, Boxes, CalendarRange, FileDown, FileText, Loader2, Search, Trash2 } from "lucide-react";
import { PurchaseExchangeOrderDialog, type PurchaseExchangeDialogPayload } from "@/features/procurement/purchase-exchange/components";
import { PurchaseOrderDialog, type PurchaseOrderDialogPayload } from "@/features/procurement/purchase-order/components";
import { PurchaseReturnOrderDialog, type PurchaseReturnDialogPayload } from "@/features/procurement/purchase-return/components";
import {
  StockInOrderDialog,
  type DialogPayload as StockInDialogPayload,
  type StockInMeta,
  type StockInOrderDetail,
  useConfirmExistingStockInOrder,
  useConfirmNewStockInOrder,
  useCreateStockInDraft,
  useDeleteStockInDraft,
  useStockInMeta,
  useStockInOrder,
  useStockInStats,
  useUpdateStockInDraft,
} from "@/features/procurement/stock-in";
import {
  exportPurchaseExchangeOrderDetailCsv,
  exportPurchaseOrderDetailCsv,
  exportPurchaseReturnOrderDetailCsv,
  exportStockInOrderDetailCsv,
  printPurchaseExchangeOrder,
  printPurchaseOrder,
  printPurchaseReturnOrder,
  printStockInOrder,
} from "@/features/documents/lib/document-output";
import { usePurchaseDocuments } from "@/features/documents/hooks/useBusinessDocuments";
import type { BusinessDocumentRow, PurchaseDocumentKind } from "@/features/documents/api/business-documents";
import {
  useConfirmExistingPurchaseExchangeOrder,
  useConfirmNewPurchaseExchangeOrder,
  useCreatePurchaseExchangeDraft,
  useDeletePurchaseExchangeDraft,
  usePurchaseExchangeMeta,
  usePurchaseExchangeOrder,
  usePurchaseExchangeStats,
  useUpdatePurchaseExchangeDraft,
} from "@/features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders";
import {
  useConfirmExistingPurchaseOrder,
  useConfirmNewPurchaseOrder,
  useCreatePurchaseOrderDraft,
  useDeletePurchaseOrderDraft,
  useMarkPurchaseOrderInbound,
  usePurchaseOrder,
  usePurchaseOrderMeta,
  usePurchaseOrderStats,
  useUpdatePurchaseOrderDraft,
} from "@/features/procurement/purchase-order/hooks/usePurchaseOrders";
import type { PurchaseOrderMeta } from "@/features/procurement/purchase-order/types/purchase-order";
import {
  useConfirmExistingPurchaseReturnOrder,
  useConfirmNewPurchaseReturnOrder,
  useCreatePurchaseReturnDraft,
  useDeletePurchaseReturnDraft,
  usePurchaseReturnMeta,
  usePurchaseReturnOrder,
  usePurchaseReturnStats,
  useUpdatePurchaseReturnDraft,
} from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { PortalDropdown } from "@/shared/ui";
import { formatPrice } from "@/shared/lib/utils";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

const PAGE_SIZE = 10;
const DOCUMENT_TYPE_OPTIONS: Array<{ value: "all" | PurchaseDocumentKind; label: string }> = [
  { value: "all", label: "全部" },
  { value: "purchase_order", label: "采购下单" },
  { value: "stock_in", label: "采购入库" },
  { value: "purchase_return", label: "采购退货" },
  { value: "purchase_exchange", label: "采购换货" },
];
const DOCUMENT_KIND_SET = new Set(DOCUMENT_TYPE_OPTIONS.map((item) => item.value));

type ActiveDocument = { kind: PurchaseDocumentKind; id: string; mode: "edit" | "view" };
type PendingAction =
  | { type: "delete"; row: BusinessDocumentRow }
  | { type: "inbound"; row: BusinessDocumentRow }
  | null;

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function firstDayOfMonthString() {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10);
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusPill(status: string) {
  if (status === "已入库" || status === "已退货" || status === "已下单" || status === "已完成") return "pill pill-success";
  if (status === "已作废") return "pill pill-danger";
  if (status === "草稿") return "pill pill-warning";
  return "pill";
}

function documentTypePill(type: string) {
  if (type === "采购下单") return "pill pill-accent";
  if (type === "采购入库") return "pill pill-success";
  if (type === "采购退货") return "pill pill-danger";
  return "pill";
}

type PurchaseDocumentDetailContext = {
  id?: string;
  order_no?: string;
  status?: string;
  supplier_name?: string | null;
  counterparty_name?: string | null;
  warehouse_name?: string | null;
  total_quantity?: number;
  total_amount?: string | number | null;
};

function purchaseDocumentResourceType(kind: PurchaseDocumentKind) {
  if (kind === "purchase_order") return "purchase_order";
  if (kind === "stock_in") return "stock_in_order";
  if (kind === "purchase_return") return "purchase_return_order";
  return "purchase_exchange_order";
}

export default function PurchaseDocumentsPage() {
  const searchParams = useSearchParams();
  const initializedFromUrl = useRef(false);
  const [filters, setFilters] = usePersistentPageState("purchase-documents.filters", {
    kind: "all",
    status: "全部",
    counterparty_name: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = usePersistentPageState("purchase-documents.searchInput", "");
  const [page, setPage] = usePersistentPageState("purchase-documents.page", 0);
  const [activeDocument, setActiveDocument] = useState<ActiveDocument | null>(null);
  const [pendingAction, setPendingAction] = useState<PendingAction>(null);

  useEffect(() => {
    if (initializedFromUrl.current) return;
    initializedFromUrl.current = true;
    const kind = searchParams.get("kind");
    const id = searchParams.get("id");
    const status = searchParams.get("status");
    const hasDocumentKind = kind && kind !== "all" && DOCUMENT_KIND_SET.has(kind as PurchaseDocumentKind);
    if (id && hasDocumentKind) {
      setFilters({
        kind,
        status: status ?? "全部",
        counterparty_name: "全部",
        search: "",
        start_date: "",
        end_date: "",
      });
      setSearchInput("");
      setPage(0);
      setActiveDocument({
        kind: kind as PurchaseDocumentKind,
        id,
        mode: status === "草稿" ? "edit" : "view",
      });
      return;
    }

    const hasUrlFilters = Boolean(kind || status);
    if (hasUrlFilters) {
      setFilters({
        kind: kind && DOCUMENT_KIND_SET.has(kind as "all" | PurchaseDocumentKind) ? kind : "all",
        status: status ?? "全部",
        counterparty_name: "全部",
        search: "",
        start_date: "",
        end_date: "",
      });
      setSearchInput("");
      setPage(0);
    }
  }, [searchParams, setFilters, setPage, setSearchInput]);

  const documentQuery = usePurchaseDocuments({
    ...filters,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const rows = useMemo(() => documentQuery.data?.items ?? [], [documentQuery.data?.items]);
  const total = documentQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const { data: orderStats } = usePurchaseOrderStats();
  const { data: orderMeta } = usePurchaseOrderMeta();
  const { data: stockInStats } = useStockInStats();
  const { data: stockInMeta } = useStockInMeta();
  const { data: returnStats } = usePurchaseReturnStats();
  const { data: returnMeta } = usePurchaseReturnMeta();
  const { data: exchangeStats } = usePurchaseExchangeStats();
  const { data: exchangeMeta } = usePurchaseExchangeMeta();

  const orderDetail = usePurchaseOrder(activeDocument?.kind === "purchase_order" ? activeDocument.id : null);
  const stockInDetail = useStockInOrder(activeDocument?.kind === "stock_in" ? activeDocument.id : null);
  const returnDetail = usePurchaseReturnOrder(activeDocument?.kind === "purchase_return" ? activeDocument.id : null);
  const exchangeDetail = usePurchaseExchangeOrder(activeDocument?.kind === "purchase_exchange" ? activeDocument.id : null);

  const createOrderDraft = useCreatePurchaseOrderDraft();
  const updateOrderDraft = useUpdatePurchaseOrderDraft();
  const confirmNewOrder = useConfirmNewPurchaseOrder();
  const confirmExistingOrder = useConfirmExistingPurchaseOrder();
  const deleteOrderDraft = useDeletePurchaseOrderDraft();
  const markOrderInbound = useMarkPurchaseOrderInbound();

  const createStockInDraft = useCreateStockInDraft();
  const updateStockInDraft = useUpdateStockInDraft();
  const confirmNewStockIn = useConfirmNewStockInOrder();
  const confirmExistingStockIn = useConfirmExistingStockInOrder();
  const deleteStockInDraft = useDeleteStockInDraft();

  const createReturnDraft = useCreatePurchaseReturnDraft();
  const updateReturnDraft = useUpdatePurchaseReturnDraft();
  const confirmNewReturn = useConfirmNewPurchaseReturnOrder();
  const confirmExistingReturn = useConfirmExistingPurchaseReturnOrder();
  const deleteReturnDraft = useDeletePurchaseReturnDraft();

  const createExchangeDraft = useCreatePurchaseExchangeDraft();
  const updateExchangeDraft = useUpdatePurchaseExchangeDraft();
  const confirmNewExchange = useConfirmNewPurchaseExchangeOrder();
  const confirmExistingExchange = useConfirmExistingPurchaseExchangeOrder();
  const deleteExchangeDraft = useDeletePurchaseExchangeDraft();

  const supplierOptions = useMemo(() => {
    return [
      "全部",
      ...new Set([
        ...(orderMeta?.suppliers ?? []),
        ...(stockInMeta?.suppliers ?? []),
        ...(returnMeta?.suppliers ?? []),
        ...(exchangeMeta?.suppliers ?? []),
      ]),
    ];
  }, [exchangeMeta?.suppliers, orderMeta?.suppliers, returnMeta?.suppliers, stockInMeta?.suppliers]);
  const orderDialogMeta = useMemo(
    (): PurchaseOrderMeta => ({
      suppliers: orderMeta?.suppliers ?? [],
      handlers: orderMeta?.handlers ?? [],
      product_options: orderMeta?.product_options ?? [],
    }),
    [orderMeta]
  );
  const stockInDialogMeta = useMemo(
    (): StockInMeta => ({
      suppliers: stockInMeta?.suppliers ?? [],
      handlers: stockInMeta?.handlers ?? [],
      warehouses: stockInMeta?.warehouses ?? [],
      product_options: stockInMeta?.product_options ?? [],
    }),
    [stockInMeta]
  );
  const stats = {
    todayCount:
      (orderStats?.today_order_count ?? 0) +
      (stockInStats?.today_confirmed_count ?? 0) +
      (returnStats?.today_return_count ?? 0) +
      (exchangeStats?.today_exchange_count ?? 0),
    monthQuantity:
      (orderStats?.month_order_quantity ?? 0) +
      (stockInStats?.month_confirmed_quantity ?? 0) +
      (returnStats?.month_return_quantity ?? 0) +
      (exchangeStats?.month_exchange_quantity ?? 0),
    draftCount:
      (orderStats?.draft_count ?? 0) +
      (stockInStats?.draft_count ?? 0) +
      (returnStats?.draft_count ?? 0) +
      (exchangeStats?.draft_count ?? 0),
    monthAmount:
      Number(orderStats?.month_order_amount ?? 0) +
      Number(stockInStats?.month_confirmed_amount ?? 0) +
      Number(returnStats?.month_return_amount ?? 0) +
      Number(exchangeStats?.month_difference_amount ?? 0),
  };
  const activeLoading =
    (activeDocument?.kind === "purchase_order" && orderDetail.isLoading && !orderDetail.data) ||
    (activeDocument?.kind === "stock_in" && stockInDetail.isLoading && !stockInDetail.data) ||
    (activeDocument?.kind === "purchase_return" && returnDetail.isLoading && !returnDetail.data) ||
    (activeDocument?.kind === "purchase_exchange" && exchangeDetail.isLoading && !exchangeDetail.data);

  useEffect(() => {
    const activeRow = activeDocument
      ? rows.find((row) => row.id === activeDocument.id && row.document_kind === activeDocument.kind)
      : undefined;
    const row = pendingAction?.row ?? activeRow;
    const kind = (pendingAction?.row.document_kind ?? activeDocument?.kind) as PurchaseDocumentKind | undefined;
    if (!kind) return undefined;

    const detail = (
      activeDocument?.kind === "purchase_order"
        ? orderDetail.data
        : activeDocument?.kind === "stock_in"
          ? stockInDetail.data
          : activeDocument?.kind === "purchase_return"
            ? returnDetail.data
            : activeDocument?.kind === "purchase_exchange"
              ? exchangeDetail.data
              : null
    ) as PurchaseDocumentDetailContext | null;
    const id = row?.id ?? activeDocument?.id ?? detail?.id;
    if (!id) return undefined;

    const orderNo = row?.order_no ?? detail?.order_no ?? null;
    const counterpartyName = row?.counterparty_name ?? detail?.supplier_name ?? detail?.counterparty_name ?? null;
    return setAssistantPageContextOverride({
      resource_type: purchaseDocumentResourceType(kind),
      resource_id: orderNo ?? id,
      filters: {
        id,
        order_id: id,
        document_id: id,
        order_no: orderNo ?? undefined,
        document_kind: kind,
        document_type: row?.document_type_label,
        status: row?.status ?? detail?.status,
        counterparty_name: counterpartyName ?? undefined,
        supplier_name: counterpartyName ?? undefined,
        warehouse_name: detail?.warehouse_name ?? undefined,
        mode: pendingAction ? pendingAction.type : activeDocument?.mode,
        total_quantity: row?.total_quantity ?? detail?.total_quantity,
        amount: row?.amount ?? detail?.total_amount,
      },
    });
  }, [
    activeDocument,
    exchangeDetail.data,
    orderDetail.data,
    pendingAction,
    returnDetail.data,
    rows,
    stockInDetail.data,
  ]);

  function updateFilters(partial: Partial<typeof filters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  function handleSearch() {
    updateFilters({ search: searchInput.trim() });
  }

  function handleReset() {
    setSearchInput("");
    setFilters({
      kind: "all",
      status: "全部",
      counterparty_name: "全部",
      search: "",
      start_date: firstDayOfMonthString(),
      end_date: todayString(),
    });
    setPage(0);
  }

  function exportCurrentPage() {
    if (rows.length === 0) return;
    const csv = [
      ["单据类型", "单据编号", "供应商", "明细数", "数量", "金额", "状态", "业务时间"].join(","),
      ...rows.map((row) =>
        [
          row.document_type_label,
          row.order_no,
          row.counterparty_name ?? "",
          row.total_items,
          row.total_quantity,
          row.amount,
          row.status,
          formatDateTime(row.business_at),
        ]
          .map((cell) => `"${String(cell).replace(/"/g, '""')}"`)
          .join(",")
      ),
    ].join("\n");
    const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `purchase-documents-page-${page + 1}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  function openRow(row: BusinessDocumentRow) {
    setActiveDocument({
      kind: row.document_kind as PurchaseDocumentKind,
      id: row.id,
      mode: row.status === "草稿" ? "edit" : "view",
    });
  }

  async function handlePendingActionConfirm() {
    if (!pendingAction) return;
    if (pendingAction.type === "inbound") {
      await markOrderInbound.mutateAsync(pendingAction.row.id);
    } else if (pendingAction.row.document_kind === "purchase_order") {
      await deleteOrderDraft.mutateAsync(pendingAction.row.id);
    } else if (pendingAction.row.document_kind === "stock_in") {
      await deleteStockInDraft.mutateAsync(pendingAction.row.id);
    } else if (pendingAction.row.document_kind === "purchase_return") {
      await deleteReturnDraft.mutateAsync(pendingAction.row.id);
    } else {
      await deleteExchangeDraft.mutateAsync(pendingAction.row.id);
    }
    setPendingAction(null);
    await documentQuery.refetch();
  }

  async function refreshAfterDialogAction() {
    await documentQuery.refetch();
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <h1 className="text-4xl tracking-tight">采购单据汇总</h1>
        <button onClick={exportCurrentPage} disabled={rows.length === 0} className="btn-outline disabled:opacity-50">
          <FileDown size={14} />
          导出当前页
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={<FileText size={16} />} label="今日采购单据" value={String(stats.todayCount)} tone="ink" />
            <StatCard icon={<Boxes size={16} />} label="本月采购数量" value={String(stats.monthQuantity)} tone="success" />
            <StatCard icon={<ArchiveX size={16} />} label="当前草稿单" value={String(stats.draftCount)} tone="warning" />
            <StatCard icon={<CalendarRange size={16} />} label="本月采购金额" value={`¥${formatPrice(stats.monthAmount)}`} tone="accent" mono />
          </section>

          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="单据类型">
                <PortalDropdown
                  value={filters.kind}
                  onChange={(value) => updateFilters({ kind: value })}
                  options={DOCUMENT_TYPE_OPTIONS}
                  className="input-ink min-w-[160px]"
                />
              </FilterField>
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "草稿", "已下单", "已入库", "已退货", "已完成"].map((item) => ({ value: item, label: item }))}
                  className="input-ink min-w-[140px]"
                />
              </FilterField>
              <FilterField label="供应商">
                <PortalDropdown
                  value={filters.counterparty_name}
                  onChange={(value) => updateFilters({ counterparty_name: value })}
                  options={supplierOptions.map((item) => ({ value: item, label: item }))}
                  className="input-ink min-w-[180px]"
                />
              </FilterField>
              <FilterField label="开始日期">
                <input
                  type="date"
                  value={filters.start_date}
                  onChange={(e) => updateFilters({ start_date: e.target.value })}
                  className="input-ink font-mono min-w-[160px]"
                />
              </FilterField>
              <FilterField label="结束日期">
                <input
                  type="date"
                  value={filters.end_date}
                  onChange={(e) => updateFilters({ end_date: e.target.value })}
                  className="input-ink font-mono min-w-[160px]"
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-faint)" }}
                  />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder="单号 / 供应商"
                    className="input-ink min-w-[220px] pr-8"
                  />
                </div>
              </FilterField>
              <button onClick={handleSearch} className="btn-ink">
                查询
              </button>
              <button onClick={handleReset} className="btn-outline">
                重置
              </button>
            </div>
          </section>

          <section className="card-flat overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4" style={{ borderBottom: "1px solid var(--color-hairline)" }}>
              <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                共 <span className="font-mono tabular-nums">{total}</span> 条记录
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1120px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>单据类型</TH>
                    <TH>单据编号</TH>
                    <TH>供应商</TH>
                    <TH align="center">明细数</TH>
                    <TH align="center">数量</TH>
                    <TH align="right">金额</TH>
                    <TH align="center">状态</TH>
                    <TH>业务时间</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {documentQuery.isLoading ? (
                    <tr>
                      <td colSpan={9} className="py-20 text-center">
                        <Loader2 size={18} className="mx-auto animate-spin" style={{ color: "var(--color-ink-faint)" }} />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="py-20 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                        暂无匹配采购单据
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr key={`${row.document_kind}-${row.id}`} style={{ borderTop: "1px solid var(--color-hairline)" }}>
                        <TD>
                          <span className={documentTypePill(row.document_type_label)}>{row.document_type_label}</span>
                        </TD>
                        <TD>
                          <span className="font-mono text-[13px]" style={{ color: "var(--color-ink)" }}>
                            {row.order_no}
                          </span>
                        </TD>
                        <TD>{row.counterparty_name ?? "-"}</TD>
                        <TD align="center" mono>
                          {row.total_items}
                        </TD>
                        <TD align="center" mono>
                          {row.total_quantity}
                        </TD>
                        <TD align="right" mono strong>
                          ¥{formatPrice(row.amount)}
                        </TD>
                        <TD align="center">
                          <span className={statusPill(row.status)}>{row.status}</span>
                        </TD>
                        <TD muted mono>
                          {formatDateTime(row.business_at)}
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-1.5">
                            <button onClick={() => openRow(row)} className="btn-ghost text-[12px]">
                              {row.status === "草稿" ? "编辑" : "详情"}
                            </button>
                            {row.document_kind === "purchase_order" && row.status === "已下单" ? (
                              <button
                                onClick={() => setPendingAction({ type: "inbound", row })}
                                className="btn-ghost text-[12px]"
                                style={{ color: "var(--color-accent)" }}
                              >
                                标记入库
                              </button>
                            ) : null}
                            {row.status === "草稿" ? (
                              <button
                                onClick={() => setPendingAction({ type: "delete", row })}
                                className="btn-ghost text-[12px]"
                                style={{ color: "var(--color-danger)" }}
                              >
                                删除
                              </button>
                            ) : null}
                          </div>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {total > 0 ? (
              <div className="flex items-center justify-between px-5 py-3 text-[12px]" style={{ borderTop: "1px solid var(--color-hairline)", color: "var(--color-ink-muted)" }}>
                <span className="font-mono tabular-nums">
                  {page * PAGE_SIZE + 1} - {Math.min((page + 1) * PAGE_SIZE, total)} / {total}
                </span>
                <div className="flex items-center gap-2">
                  <button onClick={() => setPage((prev) => Math.max(0, prev - 1))} disabled={page === 0} className="btn-outline text-[12px] disabled:opacity-40">
                    上一页
                  </button>
                  <span className="font-mono tabular-nums px-2">
                    {page + 1} / {totalPages}
                  </span>
                  <button onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))} disabled={page >= totalPages - 1} className="btn-outline text-[12px] disabled:opacity-40">
                    下一页
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      </div>

      {activeDocument && activeLoading ? <LoadingOverlay label="加载单据详情..." /> : null}

      {activeDocument?.kind === "purchase_order" && !activeLoading ? (
        <PurchaseOrderDialog
          open
          mode={activeDocument.mode}
          order={orderDetail.data ?? null}
          meta={orderDialogMeta}
          busy={createOrderDraft.isPending || updateOrderDraft.isPending || confirmNewOrder.isPending || confirmExistingOrder.isPending}
          onClose={() => setActiveDocument(null)}
          onSaveDraft={async (payload: PurchaseOrderDialogPayload) => {
            await updateOrderDraft.mutateAsync({ id: activeDocument.id, payload });
            await refreshAfterDialogAction();
          }}
          onConfirm={async (payload: PurchaseOrderDialogPayload) => {
            await confirmExistingOrder.mutateAsync({ id: activeDocument.id, payload });
            setActiveDocument(null);
            await refreshAfterDialogAction();
          }}
          onExport={activeDocument.mode === "view" && orderDetail.data ? () => exportPurchaseOrderDetailCsv(orderDetail.data) : undefined}
          onPrint={activeDocument.mode === "view" && orderDetail.data ? () => printPurchaseOrder(orderDetail.data) : undefined}
        />
      ) : null}

      {activeDocument?.kind === "stock_in" && !activeLoading ? (
        <StockInOrderDialog
          open
          mode={activeDocument.mode}
          order={(stockInDetail.data as StockInOrderDetail | undefined) ?? null}
          meta={stockInDialogMeta}
          busy={createStockInDraft.isPending || updateStockInDraft.isPending || confirmNewStockIn.isPending || confirmExistingStockIn.isPending}
          onClose={() => setActiveDocument(null)}
          onSaveDraft={async (payload: StockInDialogPayload) => {
            const detail = await updateStockInDraft.mutateAsync({ id: activeDocument.id, payload });
            await refreshAfterDialogAction();
            return detail;
          }}
          onConfirm={async (payload: StockInDialogPayload) => {
            const detail = await confirmExistingStockIn.mutateAsync({ id: activeDocument.id, payload });
            setActiveDocument(null);
            await refreshAfterDialogAction();
            return detail;
          }}
          onExport={activeDocument.mode === "view" && stockInDetail.data ? () => exportStockInOrderDetailCsv(stockInDetail.data) : undefined}
          onPrint={activeDocument.mode === "view" && stockInDetail.data ? () => printStockInOrder(stockInDetail.data) : undefined}
        />
      ) : null}

      {activeDocument?.kind === "purchase_return" && !activeLoading ? (
        <PurchaseReturnOrderDialog
          open
          mode={activeDocument.mode}
          order={returnDetail.data ?? null}
          meta={returnMeta}
          busy={createReturnDraft.isPending || updateReturnDraft.isPending || confirmNewReturn.isPending || confirmExistingReturn.isPending}
          onClose={() => setActiveDocument(null)}
          onSaveDraft={async (payload: PurchaseReturnDialogPayload) => {
            await updateReturnDraft.mutateAsync({ id: activeDocument.id, payload });
            await refreshAfterDialogAction();
          }}
          onConfirm={async (payload: PurchaseReturnDialogPayload) => {
            await confirmExistingReturn.mutateAsync({ id: activeDocument.id, payload });
            setActiveDocument(null);
            await refreshAfterDialogAction();
          }}
          onExport={activeDocument.mode === "view" && returnDetail.data ? () => exportPurchaseReturnOrderDetailCsv(returnDetail.data) : undefined}
          onPrint={activeDocument.mode === "view" && returnDetail.data ? () => printPurchaseReturnOrder(returnDetail.data) : undefined}
        />
      ) : null}

      {activeDocument?.kind === "purchase_exchange" && !activeLoading ? (
        <PurchaseExchangeOrderDialog
          open
          mode={activeDocument.mode}
          order={exchangeDetail.data ?? null}
          meta={exchangeMeta}
          busy={createExchangeDraft.isPending || updateExchangeDraft.isPending || confirmNewExchange.isPending || confirmExistingExchange.isPending}
          onClose={() => setActiveDocument(null)}
          onSaveDraft={async (payload: PurchaseExchangeDialogPayload) => {
            await updateExchangeDraft.mutateAsync({ id: activeDocument.id, payload });
            await refreshAfterDialogAction();
          }}
          onConfirm={async (payload: PurchaseExchangeDialogPayload) => {
            await confirmExistingExchange.mutateAsync({ id: activeDocument.id, payload });
            setActiveDocument(null);
            await refreshAfterDialogAction();
          }}
          onExport={activeDocument.mode === "view" && exchangeDetail.data ? () => exportPurchaseExchangeOrderDetailCsv(exchangeDetail.data) : undefined}
          onPrint={activeDocument.mode === "view" && exchangeDetail.data ? () => printPurchaseExchangeOrder(exchangeDetail.data) : undefined}
        />
      ) : null}

      {pendingAction ? (
        <ConfirmDialog
          action={pendingAction}
          busy={
            deleteOrderDraft.isPending ||
            deleteStockInDraft.isPending ||
            deleteReturnDraft.isPending ||
            deleteExchangeDraft.isPending ||
            markOrderInbound.isPending
          }
          onCancel={() => setPendingAction(null)}
          onConfirm={() => void handlePendingActionConfirm()}
        />
      ) : null}
    </div>
  );
}

function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="label-caps">{label}</label>
      {children}
    </div>
  );
}

function TH({ children, align = "left" }: { children: ReactNode; align?: "left" | "right" | "center" }) {
  return (
    <th
      className="label-caps px-4 py-3"
      style={{
        textAlign: align,
        color: "var(--color-ink-muted)",
        fontWeight: 500,
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      {children}
    </th>
  );
}

function TD({
  children,
  align = "left",
  mono,
  muted,
  strong,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  mono?: boolean;
  muted?: boolean;
  strong?: boolean;
}) {
  return (
    <td
      className={`px-4 py-4 ${mono ? "font-mono tabular-nums" : ""}`}
      style={{
        textAlign: align,
        color: muted ? "var(--color-ink-muted)" : "var(--color-ink)",
        fontWeight: strong ? 500 : 400,
      }}
    >
      {children}
    </td>
  );
}

function StatCard({
  icon,
  label,
  value,
  tone,
  mono,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  tone: "ink" | "success" | "warning" | "accent";
  mono?: boolean;
}) {
  const colorVar =
    tone === "success"
      ? "var(--color-success)"
      : tone === "warning"
        ? "var(--color-warning)"
        : tone === "accent"
          ? "var(--color-accent)"
          : "var(--color-ink)";
  return (
    <div className="card-flat p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="label-caps">{label}</p>
          <p className={`mt-2 text-[28px] tracking-tight ${mono ? "font-mono tabular-nums" : "font-display"}`} style={{ color: "var(--color-ink)" }}>
            {value}
          </p>
        </div>
        <div className="flex h-9 w-9 items-center justify-center" style={{ borderRadius: "var(--radius-md)", backgroundColor: "var(--color-ink-wash)", color: colorVar }}>
          {icon}
        </div>
      </div>
    </div>
  );
}

function LoadingOverlay({ label }: { label: string }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ backgroundColor: "rgba(10,10,10,0.3)" }}>
      <div className="card-editorial px-6 py-5">
        <div className="flex items-center gap-3 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
          <Loader2 size={15} className="animate-spin" />
          {label}
        </div>
      </div>
    </div>
  );
}

function ConfirmDialog({
  action,
  busy,
  onCancel,
  onConfirm,
}: {
  action: Exclude<PendingAction, null>;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const isDelete = action.type === "delete";
  return (
    <div className="fixed inset-0 z-[60] overflow-y-auto px-4 py-6 animate-fade-in">
      <div className="absolute inset-0" style={{ backgroundColor: "rgba(10,10,10,0.45)" }} onClick={onCancel} />
      <div className="relative flex min-h-full items-center justify-center">
        <div className="card-editorial relative w-full max-w-md p-8 animate-fade-in-up" style={{ borderRadius: "var(--radius-2xl)" }}>
          <div className="mx-auto mb-4 flex h-10 w-10 items-center justify-center" style={{ borderRadius: "var(--radius-md)", backgroundColor: isDelete ? "var(--color-danger-wash)" : "var(--color-ink-wash)", color: isDelete ? "var(--color-danger)" : "var(--color-ink)" }}>
            <Trash2 size={16} />
          </div>
          <h3 className="text-center font-display text-[22px] tracking-tight" style={{ color: "var(--color-ink)" }}>
            {isDelete ? "删除草稿单？" : "标记采购单已入库？"}
          </h3>
          <div className="mt-4 px-4 py-3 text-[13px]" style={{ borderRadius: "var(--radius-lg)", backgroundColor: "var(--color-surface-muted)", color: "var(--color-ink-muted)", border: "1px solid var(--color-hairline)" }}>
            单号：
            <span className="font-mono" style={{ color: "var(--color-ink)" }}>
              {action.row.order_no}
            </span>
          </div>
          <div className="mt-6 flex gap-2.5">
            <button onClick={onCancel} className="btn-outline flex-1">
              取消
            </button>
            <button
              onClick={onConfirm}
              disabled={busy}
              className="btn-ink flex-1 disabled:opacity-60"
              style={isDelete ? { backgroundColor: "var(--color-danger)", borderColor: "var(--color-danger)" } : undefined}
            >
              {busy ? "处理中..." : "确认"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
