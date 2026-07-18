"use client";

import { Search } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  type Vehicle,
  type VehicleUnitLookup,
} from "@/features/catalog/inventory/types/vehicle";
import {
  useVehicleUnitLookup,
  useVehicles,
} from "@/features/catalog/inventory/hooks/useVehicles";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn } from "@/shared/lib/utils";
import { MobileVehicleCard } from "@/features/mobile-app/components/MobileVehicleCard";
import { MobileVehicleDetailSheet } from "@/features/mobile-app/components/MobileVehicleDetailSheet";

type SearchScope = "frame" | "product";

export function MobileSearchPage() {
  const searchParams = useSearchParams();
  const routeScope: SearchScope = searchParams.get("scope") === "frame" ? "frame" : "product";
  const routeQuery = searchParams.get("q") ?? "";
  const { user } = useAuth();
  const [scope, setScope] = useState<SearchScope>(routeScope);
  const [draft, setDraft] = useState(routeQuery);
  const [query, setQuery] = useState(routeQuery.trim());
  const [selectedVehicle, setSelectedVehicle] = useState<Vehicle | null>(null);
  const showCost = hasPermission(user, "cost.view");

  useEffect(() => {
    setScope(routeScope);
    setDraft(routeQuery);
    setQuery(routeQuery.trim());
  }, [routeScope, routeQuery]);

  const normalizedQuery = scope === "frame" ? query.trim().toUpperCase() : query.trim();
  const productFilters = useMemo(
    () => ({
      product_type: "全部",
      search: normalizedQuery,
      limit: 50,
    }),
    [normalizedQuery]
  );
  const frameQuery = useVehicleUnitLookup(
    normalizedQuery,
    scope === "frame" && normalizedQuery.length > 0
  );
  const productQuery = useVehicles(
    productFilters,
    scope === "product" && normalizedQuery.length > 0
  );
  const productResults = productQuery.data?.items ?? [];

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery(scope === "frame" ? draft.trim().toUpperCase() : draft.trim());
  }

  return (
    <div className="space-y-4">
      <section className="space-y-3">
        <div className="px-1">
          <h1 className="text-[20px] font-semibold text-[#111827]">查询</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {scope === "frame" ? "车架号" : "商品库存"}
          </div>
        </div>

        <div className="grid grid-cols-2 rounded-xl border border-[#e5e7eb] bg-white p-1">
          <ScopeButton
            active={scope === "frame"}
            label="查车架号"
            onClick={() => setScope("frame")}
          />
          <ScopeButton
            active={scope === "product"}
            label="查商品"
            onClick={() => setScope("product")}
          />
        </div>

        <form onSubmit={handleSubmit} className="flex gap-2">
          <label className="flex h-11 min-w-0 flex-1 items-center gap-2 rounded-xl border border-[#e5e7eb] bg-white px-3">
            <Search size={17} className="text-[#94a3b8]" />
            <input
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder={scope === "frame" ? "输入车架号" : "输入商品名称、规格"}
              className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#94a3b8]"
            />
          </label>
          <button
            type="submit"
            className="h-11 rounded-xl bg-[#111827] px-4 text-[14px] font-medium text-white"
          >
            查询
          </button>
        </form>
      </section>

      {scope === "frame" ? (
        <FrameSearchResult
          query={normalizedQuery}
          isLoading={frameQuery.isLoading}
          error={frameQuery.error}
          data={frameQuery.data}
        />
      ) : (
        <section className="space-y-3">
          {normalizedQuery.length === 0 ? <ListNotice text="暂无查询内容" /> : null}
          {productQuery.isLoading ? <ListNotice text="正在查询商品..." /> : null}
          {productQuery.error ? (
            <ListNotice text={errorMessage(productQuery.error)} tone="danger" />
          ) : null}
          {normalizedQuery.length > 0 &&
          !productQuery.isLoading &&
          !productQuery.error &&
          productResults.length === 0 ? (
            <ListNotice text="没有匹配的商品" />
          ) : null}
          {productResults.map((vehicle) => (
            <MobileVehicleCard
              key={vehicle.id}
              vehicle={vehicle}
              mode="search"
              onOpen={setSelectedVehicle}
            />
          ))}
        </section>
      )}

      <MobileVehicleDetailSheet
        vehicle={selectedVehicle}
        open={selectedVehicle !== null}
        showCost={showCost}
        onClose={() => setSelectedVehicle(null)}
      />
    </div>
  );
}

function ScopeButton({
  active,
  label,
  onClick,
}: {
  active: boolean;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "h-9 rounded-lg text-[13px] font-medium",
        active ? "bg-[#111827] text-white" : "text-[#475569]"
      )}
    >
      {label}
    </button>
  );
}

function FrameSearchResult({
  query,
  isLoading,
  error,
  data,
}: {
  query: string;
  isLoading: boolean;
  error: unknown;
  data: VehicleUnitLookup | undefined;
}) {
  if (!query) return <ListNotice text="暂无查询内容" />;
  if (isLoading) return <ListNotice text="正在查询车架号..." />;
  if (error) return <ListNotice text={errorMessage(error)} tone="danger" />;
  if (!data) return <ListNotice text="没有匹配的车架号" />;

  return (
    <section className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="font-mono text-[13px] text-[#64748b]">{data.frame_number}</div>
          <h2 className="mt-1 text-[18px] font-semibold text-[#111827]">
            {data.brand} {data.vehicle_name}
          </h2>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {[data.vehicle_category, data.vehicle_type, data.battery_spec]
              .filter(Boolean)
              .join(" · ") || "未配置规格"}
          </div>
        </div>
        <span className={cn("shrink-0 rounded-full px-2.5 py-1 text-[12px] font-medium", statusStyle(data.status))}>
          {statusLabel(data.status)}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2">
        <ResultMetric label="颜色" value={data.sku_color || "标准款"} />
        <ResultMetric label="仓库" value={data.warehouse_name || "未记录"} />
        <ResultMetric label="供应商" value={data.supplier_name || "未记录"} />
        <ResultMetric label="经手人" value={data.handler_name || "未记录"} />
        <ResultMetric label="入库单" value={data.source_order_no || data.order_no} mono />
        <ResultMetric label="入库时间" value={formatDateTime(data.inbound_at)} />
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <StatusPill label={`验车：${inspectionLabel(data.inspection_status)}`} />
        <StatusPill label={`上牌：${plateLabel(data.plate_status)}`} />
        {data.plate_number ? <StatusPill label={`牌号：${data.plate_number}`} /> : null}
      </div>

      {data.status !== "in_stock" ? (
        <div className="mt-4 rounded-xl bg-[#f8fafc] p-3 text-[13px] text-[#475569]">
          <div>出库对象：{data.customer_name || "未记录"}</div>
          <div className="mt-1">出库单：{data.outbound_order_no || "未记录"}</div>
          <div className="mt-1">出库时间：{formatDateTime(data.outbound_at)}</div>
        </div>
      ) : null}
    </section>
  );
}

function ResultMetric({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="rounded-lg bg-[#f8fafc] p-3">
      <div className="text-[12px] text-[#64748b]">{label}</div>
      <div className={cn("mt-1 truncate text-[13px] font-medium text-[#111827]", mono && "font-mono")}>
        {value}
      </div>
    </div>
  );
}

function StatusPill({ label }: { label: string }) {
  return (
    <span className="rounded-full border border-[#e5e7eb] bg-[#f8fafc] px-3 py-1 text-[12px] text-[#475569]">
      {label}
    </span>
  );
}

function ListNotice({
  text,
  tone = "muted",
}: {
  text: string;
  tone?: "muted" | "danger";
}) {
  return (
    <div
      className={cn(
        "rounded-xl border px-4 py-6 text-center text-[13px]",
        tone === "danger"
          ? "border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]"
          : "border-dashed border-[#cbd5e1] bg-white text-[#64748b]"
      )}
    >
      {text}
    </div>
  );
}

function statusLabel(status: string) {
  if (status === "in_stock") return "在库";
  if (status === "out_stock") return "已出库";
  if (status === "voided") return "已作废";
  return status;
}

function statusStyle(status: string) {
  if (status === "in_stock") return "bg-[#dcfce7] text-[#166534]";
  if (status === "out_stock") return "bg-[#e0f2fe] text-[#075985]";
  if (status === "voided") return "bg-[#fee2e2] text-[#991b1b]";
  return "bg-[#f1f5f9] text-[#475569]";
}

function inspectionLabel(status: string) {
  if (status === "pending") return "待验";
  if (status === "scheduled") return "已预约";
  if (status === "passed") return "通过";
  if (status === "failed") return "未通过";
  return "无";
}

function plateLabel(status: string) {
  if (status === "pending") return "待处理";
  if (status === "numbered") return "已选号";
  if (status === "plated") return "已上牌";
  if (status === "shipped") return "已寄出";
  return "无";
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "未记录";
  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "查询失败";
}
