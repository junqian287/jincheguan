"use client";

import { useEffect, useMemo, useState } from "react";
import type { User } from "@/shared/auth/types/user";
import { buildUserStorageScope, scopedStorageKey } from "@/shared/lib/auth-scoped-storage";

const PAGE_TABS_STORAGE_PREFIX = "jincheguan.pageTabs.v1";

const DETAIL_QUERY_KEYS = [
  "id",
  "order_id",
  "product_id",
  "vehicle_id",
  "customer_id",
  "counterparty_id",
  "document_id",
  "task_id",
  "frame_number",
] as const;

const ROUTE_TITLES: Array<{ path: string; title: string }> = [
  { path: "/dashboard", title: "经营总览" },
  { path: "/assistant/runs", title: "AI 执行记录" },
  { path: "/assistant", title: "AI 助手" },
  { path: "/inventory/vehicles", title: "车型" },
  { path: "/inventory/accessories", title: "配件商品" },
  { path: "/inventory/batteries", title: "电瓶商品" },
  { path: "/inventory", title: "商品" },
  { path: "/reference/brands", title: "品牌管理" },
  { path: "/reference/color-groups", title: "颜色管理" },
  { path: "/counterparties", title: "往来对象" },
  { path: "/stock/warehouses", title: "存货仓库" },
  { path: "/stock", title: "库存查看" },
  { path: "/purchase-order", title: "采购下单" },
  { path: "/stock-in", title: "采购入库" },
  { path: "/purchase-return", title: "采购退货" },
  { path: "/purchase-exchange", title: "采购换货" },
  { path: "/purchase-documents", title: "采购单据" },
  { path: "/stock-out", title: "销售出库" },
  { path: "/sales-return", title: "销售退货" },
  { path: "/sales-exchange", title: "销售换货" },
  { path: "/sales-documents", title: "销售单据" },
  { path: "/wholesale-out", title: "批发出库" },
  { path: "/wholesale-return", title: "批发退货" },
  { path: "/wholesale-exchange", title: "批发换货" },
  { path: "/wholesale-documents", title: "批发单据" },
  { path: "/vehicle-status", title: "车辆状态" },
  { path: "/profit", title: "利润" },
  { path: "/inspection", title: "验车" },
  { path: "/finance", title: "经营收支" },
  { path: "/accounts", title: "资金账户" },
  { path: "/system-users", title: "系统账号" },
  { path: "/audit-logs", title: "操作审计" },
  { path: "/platform/companies", title: "公司管理" },
  { path: "/platform/audit", title: "平台审计" },
  { path: "/platform/settings", title: "平台设置" },
  { path: "/platform", title: "平台" },
  { path: "/profile", title: "个人中心" },
];

export interface PageTab {
  key: string;
  href: string;
  pathname: string;
  title: string;
  pinned?: boolean;
}

export interface PageTabsState {
  tabs: PageTab[];
  activeKey: string;
}

export interface ClosePageTabResult {
  tabs: PageTab[];
  activeHref: string;
}

function normalizeSearch(search: string) {
  const trimmed = search.startsWith("?") ? search.slice(1) : search;
  return new URLSearchParams(trimmed).toString();
}

function buildHref(pathname: string, search: string) {
  const normalizedSearch = normalizeSearch(search);
  return normalizedSearch ? `${pathname}?${normalizedSearch}` : pathname;
}

function getRouteTitle(pathname: string) {
  const matched = ROUTE_TITLES
    .sort((a, b) => b.path.length - a.path.length)
    .find(({ path }) => pathname === path || pathname.startsWith(`${path}/`));
  if (matched) return matched.title;

  const fallback = pathname.split("/").filter(Boolean).at(-1);
  return fallback ? decodeURIComponent(fallback) : "经营总览";
}

function getDetailIdentifier(search: string) {
  const params = new URLSearchParams(normalizeSearch(search));
  for (const key of DETAIL_QUERY_KEYS) {
    const value = params.get(key)?.trim();
    if (value) return value;
  }
  return null;
}

function formatDetailIdentifier(value: string) {
  return value.length > 12 ? value.slice(0, 8) : value;
}

function isPageTab(value: unknown): value is PageTab {
  if (!value || typeof value !== "object") return false;
  const tab = value as Partial<PageTab>;
  return (
    typeof tab.key === "string" &&
    typeof tab.href === "string" &&
    typeof tab.pathname === "string" &&
    typeof tab.title === "string"
  );
}

export function buildPageTabFromRoute(pathname: string, search: string): PageTab {
  const href = buildHref(pathname, search);
  const detailIdentifier = getDetailIdentifier(search);
  const baseTitle = getRouteTitle(pathname);
  const title = detailIdentifier
    ? `${baseTitle}详情 ${formatDetailIdentifier(detailIdentifier)}`
    : baseTitle;

  return {
    key: detailIdentifier ? href : pathname,
    href,
    pathname,
    title,
    pinned: pathname === "/dashboard",
  };
}

export function addOrActivatePageTab(tabs: PageTab[], nextTab: PageTab): PageTabsState {
  const existingIndex = tabs.findIndex((tab) => tab.key === nextTab.key);
  if (existingIndex >= 0) {
    const nextTabs = [...tabs];
    nextTabs[existingIndex] = {
      ...nextTabs[existingIndex],
      ...nextTab,
      pinned: nextTabs[existingIndex].pinned || nextTab.pinned,
    };
    return { tabs: nextTabs, activeKey: nextTab.key };
  }

  return { tabs: [...tabs, nextTab], activeKey: nextTab.key };
}

export function closePageTab(tabs: PageTab[], key: string, activeKey: string): ClosePageTabResult {
  const closingIndex = tabs.findIndex((tab) => tab.key === key);
  const closingTab = tabs[closingIndex];
  const activeTab = tabs.find((tab) => tab.key === activeKey) ?? tabs[0];

  if (closingIndex < 0 || closingTab?.pinned) {
    return { tabs, activeHref: activeTab?.href ?? "/dashboard" };
  }

  const nextTabs = tabs.filter((tab) => tab.key !== key);
  if (key !== activeKey) {
    return { tabs: nextTabs, activeHref: activeTab?.href ?? "/dashboard" };
  }

  const nextActiveIndex = Math.max(0, Math.min(closingIndex - 1, nextTabs.length - 1));
  const nextActiveTab = nextTabs[nextActiveIndex] ?? buildPageTabFromRoute("/dashboard", "");
  return { tabs: nextTabs.length > 0 ? nextTabs : [nextActiveTab], activeHref: nextActiveTab.href };
}

function readStoredTabs(storageKey: string) {
  if (typeof window === "undefined") return [];

  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isPageTab);
  } catch {
    return [];
  }
}

function normalizeStoredTabs(tabs: PageTab[]) {
  const normalized: PageTab[] = [];
  for (const tab of tabs) {
    if (normalized.some((item) => item.key === tab.key)) continue;
    normalized.push({
      ...tab,
      pinned: tab.pathname === "/dashboard" || tab.pinned,
    });
  }
  return normalized;
}

export function usePageTabs(currentTab: PageTab, user: Pick<User, "company_id" | "id"> | null | undefined) {
  const storageScope = buildUserStorageScope(user);
  const storageKey = useMemo(
    () => scopedStorageKey(PAGE_TABS_STORAGE_PREFIX, "openTabs", storageScope),
    [storageScope]
  );
  const [tabs, setTabs] = useState<PageTab[]>(() => [currentTab]);
  const [loadedStorageKey, setLoadedStorageKey] = useState<string | null>(null);

  useEffect(() => {
    const storedTabs = normalizeStoredTabs(readStoredTabs(storageKey));
    setTabs(addOrActivatePageTab(storedTabs, currentTab).tabs);
    setLoadedStorageKey(storageKey);
  }, [currentTab, storageKey]);

  useEffect(() => {
    if (loadedStorageKey !== storageKey) return;
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(tabs));
    } catch {
      // Page tabs are a navigation convenience; storage failures should not break the app.
    }
  }, [loadedStorageKey, storageKey, tabs]);

  return { tabs, setTabs };
}
