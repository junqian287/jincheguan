# Mobile App Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Android App shell and mobile-client foundation for 金车管 without shrinking the desktop ERP UI into a phone viewport.

**Architecture:** Add a small Capacitor shell project that loads the Next.js mobile-client route, then add a dedicated `/mobile-app` route inside the existing frontend. The route uses existing auth/session APIs, existing permission helpers, and new mobile-specific navigation/home components; later business modules plug into the same mobile shell.

**Tech Stack:** Capacitor, Android APK, Next.js App Router, React, TypeScript, existing FastAPI APIs, existing auth and permission helpers, node:test static tests, ESLint.

---

## Scope Check

The full mobile-client spec covers multiple business subsystems: app shell, navigation, dashboard, inventory, procurement, sales, finance, reporting, counterparties, inspection, settings, audit, and AI assistant. This plan implements only the foundation:

- Android shell configuration.
- Mobile route `/mobile-app`.
- Mobile app layout and bottom navigation.
- Permission-aware mobile module map.
- Mobile home entry with summaries, shortcuts, and clear placeholders for later module plans.
- Tests that prevent this from becoming a desktop-sidebar shrink.

Follow-up plans should implement business modules in this order:

1. Inventory and product mobile module.
2. Procurement and stock-in mobile module.
3. Sales and return/exchange mobile module.
4. Finance, reporting, counterparties, inspection, settings, audit, and assistant mobile modules.

## File Structure

- Create `mobile-shell/package.json`
  Owns Capacitor CLI dependencies and Android shell commands.

- Create `mobile-shell/capacitor.config.ts`
  Defines app id, app name, development server URL, and Android WebView behavior.

- Create `mobile-shell/README.md`
  Documents development, test, and release runtime URLs.

- Create `frontend/src/app/mobile-app/layout.tsx`
  Server layout for the full mobile client; requires login and redirects to `/login?next=/mobile-app`.

- Create `frontend/src/app/mobile-app/page.tsx`
  Mobile-client landing route that renders the mobile shell and home page.

- Create `frontend/src/features/mobile-app/lib/navigation.ts`
  Defines mobile tabs, grouped modules, shortcuts, and permission requirements.

- Create `frontend/src/features/mobile-app/components/MobileAppShell.tsx`
  Provides mobile-only layout, bottom nav, module sheet, page header, and safe-area spacing.

- Create `frontend/src/features/mobile-app/pages/MobileHomePage.tsx`
  Shows mobile home: summary cards, todo cards, quick actions, module entry cards, and recent-work placeholders.

- Create `frontend/src/features/mobile-app/index.ts`
  Public exports for the mobile app feature.

- Create `frontend/src/features/mobile-app/lib/navigation.test.ts`
  Static and behavioral checks for permission filtering and required module coverage.

- Create `frontend/src/app/mobile-app/mobile-app-static.test.ts`
  Static route checks: `/mobile-app` must not import desktop `AppShell` or `Sidebar`, and must redirect unauthenticated users to `/login?next=/mobile-app`.

- Modify `frontend/package.json` only if a new script is needed for focused mobile tests. Prefer existing `npm run test`.

- Modify `docs/AI_LOG.md` after implementation with concise scope, files, validation, and remaining work.

## Task 1: Add Capacitor Android Shell Skeleton

**Files:**
- Create: `mobile-shell/package.json`
- Create: `mobile-shell/capacitor.config.ts`
- Create: `mobile-shell/README.md`

- [ ] **Step 1: Create shell package file**

Create `mobile-shell/package.json`:

```json
{
  "name": "jincheguan-mobile-shell",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "cap": "cap",
    "sync": "cap sync android",
    "open:android": "cap open android",
    "doctor": "cap doctor"
  },
  "dependencies": {
    "@capacitor/android": "^7.0.0",
    "@capacitor/app": "^7.0.0",
    "@capacitor/camera": "^7.0.0",
    "@capacitor/core": "^7.0.0",
    "@capacitor/network": "^7.0.0",
    "@capacitor/preferences": "^7.0.0",
    "@capacitor/splash-screen": "^7.0.0"
  },
  "devDependencies": {
    "@capacitor/cli": "^7.0.0",
    "typescript": "^5.7.3"
  }
}
```

- [ ] **Step 2: Create Capacitor config**

Create `mobile-shell/capacitor.config.ts`:

```ts
import type { CapacitorConfig } from "@capacitor/cli";

const defaultServerUrl = "http://localhost:3100";
const serverUrl = process.env.JCG_MOBILE_SERVER_URL || defaultServerUrl;
const allowCleartext = serverUrl.startsWith("http://");

const config: CapacitorConfig = {
  appId: "com.jincheguan.mobile",
  appName: "金车管",
  webDir: "www",
  server: {
    url: `${serverUrl.replace(/\/$/, "")}/mobile-app`,
    cleartext: allowCleartext,
    androidScheme: allowCleartext ? "http" : "https",
  },
  android: {
    allowMixedContent: false,
    captureInput: true,
    webContentsDebuggingEnabled: true,
  },
  plugins: {
    SplashScreen: {
      launchAutoHide: true,
      backgroundColor: "#111827",
      androidSplashResourceName: "splash",
      showSpinner: false,
    },
  },
};

export default config;
```

- [ ] **Step 3: Document shell commands**

Create `mobile-shell/README.md`:

```md
# 金车管移动客户端壳

这个目录只承载 Android App 壳。业务页面仍在 `frontend` 中开发，App 壳加载 `/mobile-app`。

## 开发调试

1. 在 `frontend` 启动开发服务：

   ```bash
   cd ../frontend
   npm run dev
   ```

2. 手机和电脑连接同一个 Wi-Fi。
3. 设置局域网地址并同步 Android：

   ```bash
   cd ../mobile-shell
   npm install
   JCG_MOBILE_SERVER_URL=http://电脑局域网IP:3100 npm run sync
   npm run open:android
   ```

开发包加载 `http://电脑局域网IP:3100/mobile-app`，改前端代码后刷新 WebView 即可看到变化。

## 测试和正式环境

测试包使用测试域名：

```bash
JCG_MOBILE_SERVER_URL=https://test.example.com npm run sync
```

正式包使用正式域名：

```bash
JCG_MOBILE_SERVER_URL=https://正式域名 npm run sync
```

确认类业务操作仍由后端和服务器数据库处理，App 本地不保存正式库存、单据、财务数据。
```

- [ ] **Step 4: Validate shell config syntax**

Run:

```bash
cd mobile-shell && npm install --package-lock-only
cd mobile-shell && npm run cap -- --version
```

Expected: npm creates `mobile-shell/package-lock.json`; Capacitor CLI prints a version. If network install is unavailable, record that only static files were created.

- [ ] **Step 5: Commit shell skeleton**

Stage only these files:

```bash
git add mobile-shell/package.json mobile-shell/package-lock.json mobile-shell/capacitor.config.ts mobile-shell/README.md
git commit -m "feat: add mobile app shell skeleton"
```

## Task 2: Add Mobile App Route and Auth Layout

**Files:**
- Create: `frontend/src/app/mobile-app/layout.tsx`
- Create: `frontend/src/app/mobile-app/page.tsx`
- Create: `frontend/src/app/mobile-app/mobile-app-static.test.ts`

- [ ] **Step 1: Write route static test**

Create `frontend/src/app/mobile-app/mobile-app-static.test.ts`:

```ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const routeDir = dirname(fileURLToPath(import.meta.url));

test("mobile app layout requires login and preserves next route", () => {
  const source = readFileSync(join(routeDir, "layout.tsx"), "utf8");

  assert.match(source, /getServerSessionUser/);
  assert.match(source, /redirect\(`\\$\\{LOGIN_PATH\\}\\?next=\/mobile-app`\)/);
  assert.doesNotMatch(source, /AppShell/);
  assert.doesNotMatch(source, /Sidebar/);
});

test("mobile app page renders the dedicated mobile client feature", () => {
  const source = readFileSync(join(routeDir, "page.tsx"), "utf8");

  assert.match(source, /MobileAppShell/);
  assert.match(source, /MobileHomePage/);
  assert.doesNotMatch(source, /MobileStockInPage/);
  assert.doesNotMatch(source, /AppShell/);
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts
```

Expected: FAIL because `layout.tsx` and `page.tsx` do not exist.

- [ ] **Step 3: Create mobile route layout**

Create `frontend/src/app/mobile-app/layout.tsx`:

```tsx
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AuthGate, AuthProvider, LOGIN_PATH } from "@/shared/auth";
import { getServerSessionUser } from "@/shared/auth/server";

export const metadata: Metadata = {
  title: "金车管移动客户端",
  description: "金车管手机端经营客户端",
};

export const dynamic = "force-dynamic";

export default async function MobileAppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const currentUser = await getServerSessionUser();
  if (!currentUser) {
    redirect(`${LOGIN_PATH}?next=/mobile-app`);
  }

  return (
    <AuthProvider initialUser={currentUser}>
      <AuthGate>{children}</AuthGate>
    </AuthProvider>
  );
}
```

- [ ] **Step 4: Create mobile route page**

Create `frontend/src/app/mobile-app/page.tsx`:

```tsx
"use client";

import { MobileAppShell, MobileHomePage } from "@/features/mobile-app";

export default function MobileAppRoutePage() {
  return (
    <MobileAppShell>
      <MobileHomePage />
    </MobileAppShell>
  );
}
```

- [ ] **Step 5: Run route test**

Run:

```bash
cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts
```

Expected: FAIL because `@/features/mobile-app` is not created yet, but static source assertions pass once files exist.

## Task 3: Define Mobile Navigation Model

**Files:**
- Create: `frontend/src/features/mobile-app/lib/navigation.ts`
- Create: `frontend/src/features/mobile-app/lib/navigation.test.ts`
- Create: `frontend/src/features/mobile-app/index.ts`

- [ ] **Step 1: Write navigation tests**

Create `frontend/src/features/mobile-app/lib/navigation.test.ts`:

```ts
import assert from "node:assert/strict";
import test from "node:test";
import {
  getMobileHomeShortcuts,
  getVisibleMobileModules,
  MOBILE_HOME_SHORTCUTS,
  MOBILE_MODULE_GROUPS,
  MOBILE_TABS,
} from "./navigation";
import type { User } from "@/shared/auth/types/user";

function userWith(permissions: User["permissions"]): Pick<User, "permissions" | "is_platform_admin"> {
  return { permissions, is_platform_admin: false };
}

test("mobile tabs use the approved five-entry information architecture", () => {
  assert.deepEqual(
    MOBILE_TABS.map((item) => item.label),
    ["首页", "业务", "库存", "报表", "我的"]
  );
});

test("mobile module groups cover the current web ERP capabilities", () => {
  const labels = MOBILE_MODULE_GROUPS.flatMap((group) => group.items.map((item) => item.label));

  for (const label of [
    "商品档案",
    "库存查看",
    "采购入库",
    "采购退换",
    "销售出库",
    "销售退换",
    "往来对象",
    "财务收支",
    "经营报表",
    "车辆状态",
    "验车上牌",
    "员工权限",
    "操作审计",
    "AI 助手",
  ]) {
    assert.ok(labels.includes(label), `missing mobile module: ${label}`);
  }
});

test("mobile modules are permission filtered", () => {
  const salesUser = userWith(["sales.manage", "counterparties.manage", "inspection.manage"]);
  const visible = getVisibleMobileModules(salesUser).flatMap((group) =>
    group.items.map((item) => item.label)
  );

  assert.ok(visible.includes("销售出库"));
  assert.ok(visible.includes("销售退换"));
  assert.ok(visible.includes("往来对象"));
  assert.ok(!visible.includes("财务收支"));
  assert.ok(!visible.includes("员工权限"));
});

test("home shortcuts include high-frequency phone actions and respect permissions", () => {
  assert.deepEqual(
    MOBILE_HOME_SHORTCUTS.map((item) => item.label),
    ["拍照入库", "销售出库", "查车架号", "查库存", "收付款"]
  );

  const warehouseUser = userWith(["inventory.manage", "purchase.submit"]);
  const visible = getMobileHomeShortcuts(warehouseUser).map((item) => item.label);

  assert.ok(visible.includes("拍照入库"));
  assert.ok(visible.includes("查库存"));
  assert.ok(!visible.includes("销售出库"));
  assert.ok(!visible.includes("收付款"));
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && node --import tsx --test src/features/mobile-app/lib/navigation.test.ts
```

Expected: FAIL because `navigation.ts` does not exist.

- [ ] **Step 3: Create navigation model**

Create `frontend/src/features/mobile-app/lib/navigation.ts`:

```ts
import {
  BarChart3,
  Boxes,
  Camera,
  ClipboardCheck,
  FileText,
  HandCoins,
  Home,
  ListChecks,
  Package,
  PackageMinus,
  PackagePlus,
  Search,
  Settings,
  Shield,
  Sparkles,
  UserRound,
  Users,
  Wallet,
  Warehouse,
  type LucideIcon,
} from "lucide-react";
import {
  canAccessPath,
  hasAnyPermission,
  hasPermission,
} from "@/shared/auth/permissions";
import type { PermissionCode, User } from "@/shared/auth/types/user";

type MobileUser = Pick<User, "permissions" | "is_platform_admin"> | null | undefined;

export interface MobileNavItem {
  key: string;
  label: string;
  href: string;
  icon: LucideIcon;
  permission?: PermissionCode | PermissionCode[];
}

export interface MobileModuleGroup {
  key: string;
  label: string;
  items: MobileNavItem[];
}

export const MOBILE_TABS: MobileNavItem[] = [
  { key: "home", label: "首页", href: "/mobile-app", icon: Home },
  { key: "business", label: "业务", href: "/mobile-app?tab=business", icon: ClipboardCheck },
  { key: "stock", label: "库存", href: "/mobile-app?tab=stock", icon: Warehouse },
  { key: "reports", label: "报表", href: "/mobile-app?tab=reports", icon: BarChart3 },
  { key: "mine", label: "我的", href: "/mobile-app?tab=mine", icon: UserRound },
];

export const MOBILE_HOME_SHORTCUTS: MobileNavItem[] = [
  { key: "photo-stock-in", label: "拍照入库", href: "/mobile-app/purchase/stock-in", icon: Camera, permission: ["purchase.submit", "purchase.manage"] },
  { key: "stock-out", label: "销售出库", href: "/mobile-app/sales/stock-out", icon: PackageMinus, permission: "sales.manage" },
  { key: "frame-search", label: "查车架号", href: "/mobile-app/search?scope=frame", icon: Search, permission: ["inventory.manage", "sales.manage", "purchase.submit", "purchase.manage"] },
  { key: "stock-search", label: "查库存", href: "/mobile-app/inventory/stock", icon: Boxes, permission: "inventory.manage" },
  { key: "payment", label: "收付款", href: "/mobile-app/finance/records", icon: HandCoins, permission: "finance.manage" },
];

export const MOBILE_MODULE_GROUPS: MobileModuleGroup[] = [
  {
    key: "catalog-stock",
    label: "商品与库存",
    items: [
      { key: "catalog", label: "商品档案", href: "/mobile-app/catalog", icon: Package, permission: "inventory.manage" },
      { key: "stock", label: "库存查看", href: "/mobile-app/inventory/stock", icon: Boxes, permission: "inventory.manage" },
      { key: "warehouses", label: "仓库管理", href: "/mobile-app/settings/warehouses", icon: Warehouse, permission: "warehouses.manage" },
    ],
  },
  {
    key: "purchase",
    label: "采购",
    items: [
      { key: "purchase-order", label: "采购下单", href: "/mobile-app/purchase/orders", icon: FileText, permission: "purchase.manage" },
      { key: "stock-in", label: "采购入库", href: "/mobile-app/purchase/stock-in", icon: PackagePlus, permission: ["purchase.submit", "purchase.approve", "purchase.manage"] },
      { key: "purchase-after-sales", label: "采购退换", href: "/mobile-app/purchase/after-sales", icon: ListChecks, permission: "purchase.manage" },
    ],
  },
  {
    key: "sales",
    label: "销售",
    items: [
      { key: "sales-stock-out", label: "销售出库", href: "/mobile-app/sales/stock-out", icon: PackageMinus, permission: "sales.manage" },
      { key: "sales-after-sales", label: "销售退换", href: "/mobile-app/sales/after-sales", icon: ListChecks, permission: "sales.manage" },
      { key: "wholesale", label: "批发业务", href: "/mobile-app/sales/wholesale", icon: PackageMinus, permission: "sales.manage" },
      { key: "vehicle-status", label: "车辆状态", href: "/mobile-app/vehicle-status", icon: ClipboardCheck, permission: "sales.manage" },
    ],
  },
  {
    key: "finance-reporting",
    label: "财务与报表",
    items: [
      { key: "counterparties", label: "往来对象", href: "/mobile-app/counterparties", icon: Users, permission: "counterparties.manage" },
      { key: "finance", label: "财务收支", href: "/mobile-app/finance/records", icon: Wallet, permission: "finance.manage" },
      { key: "accounts", label: "资金账户", href: "/mobile-app/finance/accounts", icon: Wallet, permission: "accounts.manage" },
      { key: "reports", label: "经营报表", href: "/mobile-app/reports", icon: BarChart3, permission: ["finance.manage", "profit.view"] },
    ],
  },
  {
    key: "operations-settings",
    label: "运营与设置",
    items: [
      { key: "inspection", label: "验车上牌", href: "/mobile-app/inspection", icon: ClipboardCheck, permission: "inspection.manage" },
      { key: "users", label: "员工权限", href: "/mobile-app/settings/users", icon: Shield, permission: "users.manage" },
      { key: "audit", label: "操作审计", href: "/mobile-app/settings/audit", icon: ListChecks, permission: "audit.view" },
      { key: "settings", label: "经营设置", href: "/mobile-app/settings", icon: Settings, permission: "business_settings.manage" },
      { key: "assistant", label: "AI 助手", href: "/mobile-app/assistant", icon: Sparkles },
    ],
  },
];

function canAccessMobileItem(user: MobileUser, item: MobileNavItem) {
  if (!item.permission) {
    return canAccessPath(user, item.href.replace("/mobile-app", "") || "/dashboard");
  }

  const permissions = Array.isArray(item.permission) ? item.permission : [item.permission];
  return hasAnyPermission(user, permissions);
}

export function getVisibleMobileModules(user: MobileUser): MobileModuleGroup[] {
  return MOBILE_MODULE_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => canAccessMobileItem(user, item)),
  })).filter((group) => group.items.length > 0);
}

export function getMobileHomeShortcuts(user: MobileUser): MobileNavItem[] {
  return MOBILE_HOME_SHORTCUTS.filter((item) => canAccessMobileItem(user, item));
}

export function getMobilePermissionLabels(user: MobileUser): string[] {
  if (!user) return [];

  const labels: string[] = [];
  if (hasPermission(user, "inventory.manage")) labels.push("商品库存");
  if (hasAnyPermission(user, ["purchase.submit", "purchase.approve", "purchase.manage"])) labels.push("采购入库");
  if (hasPermission(user, "sales.manage")) labels.push("销售出库");
  if (hasAnyPermission(user, ["finance.manage", "accounts.manage"])) labels.push("财务");
  if (hasPermission(user, "users.manage")) labels.push("员工管理");
  return labels;
}
```

- [ ] **Step 4: Create feature export**

Create `frontend/src/features/mobile-app/index.ts`:

```ts
export { MobileAppShell } from "./components/MobileAppShell";
export { MobileHomePage } from "./pages/MobileHomePage";
```

- [ ] **Step 5: Run navigation test**

Run:

```bash
cd frontend && node --import tsx --test src/features/mobile-app/lib/navigation.test.ts
```

Expected: PASS.

- [ ] **Step 6: Commit navigation model**

```bash
git add frontend/src/features/mobile-app/lib/navigation.ts frontend/src/features/mobile-app/lib/navigation.test.ts frontend/src/features/mobile-app/index.ts
git commit -m "feat: add mobile app navigation model"
```

## Task 4: Build Mobile Shell and Home Page

**Files:**
- Create: `frontend/src/features/mobile-app/components/MobileAppShell.tsx`
- Create: `frontend/src/features/mobile-app/pages/MobileHomePage.tsx`
- Test: `frontend/src/app/mobile-app/mobile-app-static.test.ts`
- Test: `frontend/src/features/mobile-app/lib/navigation.test.ts`

- [ ] **Step 1: Create shell component**

Create `frontend/src/features/mobile-app/components/MobileAppShell.tsx`:

```tsx
"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Menu, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useAuth } from "@/shared/auth";
import { cn } from "@/shared/lib/utils";
import {
  getVisibleMobileModules,
  MOBILE_TABS,
} from "@/features/mobile-app/lib/navigation";

export function MobileAppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { user } = useAuth();
  const [moduleSheetOpen, setModuleSheetOpen] = useState(false);
  const visibleModules = useMemo(() => getVisibleMobileModules(user), [user]);
  const activeTab = searchParams.get("tab") || "home";

  return (
    <div className="min-h-dvh bg-[#f6f7f9] text-[#111827]">
      <header className="sticky top-0 z-30 border-b border-[#e5e7eb] bg-white/95 px-4 pb-3 pt-[calc(env(safe-area-inset-top)+12px)] backdrop-blur">
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[12px] text-[#6b7280]">金车管移动客户端</div>
            <div className="truncate text-[17px] font-semibold">{user?.company_name || "门店经营"}</div>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/mobile-app/search"
              className="grid h-10 w-10 place-items-center rounded-full border border-[#d1d5db] bg-white"
              aria-label="搜索"
            >
              <Search size={18} />
            </Link>
            <button
              type="button"
              className="grid h-10 w-10 place-items-center rounded-full border border-[#d1d5db] bg-white"
              aria-label="打开业务模块"
              onClick={() => setModuleSheetOpen(true)}
            >
              <Menu size={18} />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto min-h-[calc(100dvh-140px)] w-full max-w-[720px] px-4 pb-28 pt-4">
        {children}
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-[#e5e7eb] bg-white pb-[calc(env(safe-area-inset-bottom)+6px)] pt-1">
        <div className="mx-auto grid max-w-[720px] grid-cols-5 px-2">
          {MOBILE_TABS.map((item) => {
            const Icon = item.icon;
            const selected =
              item.key === "home"
                ? pathname === "/mobile-app" && activeTab === "home"
                : activeTab === item.key;
            return (
              <Link
                key={item.key}
                href={item.href}
                className={cn(
                  "flex min-h-[54px] flex-col items-center justify-center gap-1 rounded-md text-[11px]",
                  selected ? "text-[#111827]" : "text-[#6b7280]"
                )}
              >
                <Icon size={20} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>

      {moduleSheetOpen ? (
        <div className="fixed inset-0 z-40 bg-black/30" onClick={() => setModuleSheetOpen(false)}>
          <div
            className="absolute inset-x-0 bottom-0 max-h-[78dvh] overflow-y-auto rounded-t-2xl bg-white p-4 pb-[calc(env(safe-area-inset-bottom)+20px)]"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-3 h-1 w-10 rounded-full bg-[#d1d5db] mx-auto" />
            <h2 className="mb-4 text-[17px] font-semibold">业务模块</h2>
            <div className="space-y-5">
              {visibleModules.map((group) => (
                <section key={group.key}>
                  <div className="mb-2 text-[12px] font-medium text-[#6b7280]">{group.label}</div>
                  <div className="grid grid-cols-3 gap-2">
                    {group.items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <Link
                          key={item.key}
                          href={item.href}
                          onClick={() => setModuleSheetOpen(false)}
                          className="flex min-h-[76px] flex-col items-center justify-center gap-2 rounded-lg border border-[#e5e7eb] bg-[#f9fafb] text-center text-[12px] font-medium"
                        >
                          <Icon size={20} />
                          <span>{item.label}</span>
                        </Link>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
```

- [ ] **Step 2: Create home page**

Create `frontend/src/features/mobile-app/pages/MobileHomePage.tsx`:

```tsx
"use client";

import Link from "next/link";
import { AlertCircle, ArrowRight } from "lucide-react";
import { useMemo } from "react";
import { useAuth } from "@/shared/auth";
import {
  getMobileHomeShortcuts,
  getMobilePermissionLabels,
  getVisibleMobileModules,
} from "@/features/mobile-app/lib/navigation";

export function MobileHomePage() {
  const { user } = useAuth();
  const shortcuts = useMemo(() => getMobileHomeShortcuts(user), [user]);
  const modules = useMemo(() => getVisibleMobileModules(user), [user]);
  const permissionLabels = useMemo(() => getMobilePermissionLabels(user), [user]);

  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="text-[12px] text-[#6b7280]">今日经营</div>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <Metric label="营业额" value="同步中" />
          <Metric label="出库" value="同步中" />
          <Metric label="库存预警" value="同步中" />
          <Metric label="待审核" value="同步中" />
        </div>
      </section>

      <section className="rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[16px] font-semibold">快捷操作</h2>
          <span className="text-[12px] text-[#6b7280]">按权限显示</span>
        </div>
        <div className="grid grid-cols-5 gap-2">
          {shortcuts.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.key}
                href={item.href}
                className="flex min-h-[68px] flex-col items-center justify-center gap-1 rounded-lg bg-[#f3f4f6] text-center text-[11px] font-medium"
              >
                <Icon size={19} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </section>

      <section className="rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="mb-3 flex items-center gap-2">
          <AlertCircle size={17} />
          <h2 className="text-[16px] font-semibold">待办</h2>
        </div>
        <div className="space-y-2">
          <TodoRow label="待审核入库" href="/mobile-app/purchase/stock-in?status=pending" />
          <TodoRow label="待收款 / 待付款" href="/mobile-app/finance/records?status=open" />
          <TodoRow label="待处理验车上牌" href="/mobile-app/inspection?status=pending" />
        </div>
      </section>

      <section className="rounded-xl border border-[#e5e7eb] bg-white p-4">
        <h2 className="text-[16px] font-semibold">我的业务权限</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {(permissionLabels.length > 0 ? permissionLabels : ["基础访问"]).map((label) => (
            <span key={label} className="rounded-full bg-[#f3f4f6] px-3 py-1 text-[12px]">
              {label}
            </span>
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="px-1 text-[16px] font-semibold">全部模块</h2>
        {modules.map((group) => (
          <div key={group.key} className="rounded-xl border border-[#e5e7eb] bg-white p-4">
            <div className="mb-3 text-[13px] font-medium text-[#6b7280]">{group.label}</div>
            <div className="grid grid-cols-2 gap-2">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="flex items-center gap-2 rounded-lg border border-[#e5e7eb] px-3 py-3 text-[13px] font-medium"
                  >
                    <Icon size={17} />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f9fafb] p-3">
      <div className="text-[12px] text-[#6b7280]">{label}</div>
      <div className="mt-1 text-[17px] font-semibold">{value}</div>
    </div>
  );
}

function TodoRow({ label, href }: { label: string; href: string }) {
  return (
    <Link href={href} className="flex items-center justify-between rounded-lg bg-[#f9fafb] px-3 py-3 text-[13px]">
      <span>{label}</span>
      <ArrowRight size={16} />
    </Link>
  );
}
```

- [ ] **Step 3: Run route and navigation tests**

Run:

```bash
cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/features/mobile-app/lib/navigation.test.ts
```

Expected: PASS.

- [ ] **Step 4: Run lint for changed frontend files**

Run:

```bash
cd frontend && npx eslint src/app/mobile-app src/features/mobile-app
```

Expected: PASS.

- [ ] **Step 5: Commit mobile route shell**

```bash
git add frontend/src/app/mobile-app frontend/src/features/mobile-app
git commit -m "feat: add mobile app foundation route"
```

## Task 5: Add Documentation and Validation Notes

**Files:**
- Modify: `docs/AI_LOG.md`
- Test: `docs/superpowers/specs/2026-07-05-mobile-app-full-client-design.md`
- Test: `docs/superpowers/plans/2026-07-05-mobile-app-foundation.md`

- [ ] **Step 1: Append AI log entry**

Append to `docs/AI_LOG.md`:

```md
## 2026-07-05 HH:MM +08:00

- 范围：移动客户端基础工程第一阶段
- 做了什么：新增 Capacitor Android App 壳配置和 `/mobile-app` 手机端专用入口，建立底部导航、权限过滤模块清单、首页骨架和静态测试，避免直接复用电脑端侧边栏缩小版。
- 关键文件：`mobile-shell/capacitor.config.ts`、`frontend/src/app/mobile-app/page.tsx`、`frontend/src/features/mobile-app/lib/navigation.ts`、`frontend/src/features/mobile-app/components/MobileAppShell.tsx`
- 验证：运行移动端路由/导航静态测试、前端 lint 和 `git diff --check`。
- 遗留：本阶段只完成 App 壳和移动端基础框架；商品、库存、采购、销售、财务等业务模块按后续计划接入。
```

- [ ] **Step 2: Run plan placeholder scan**

Run:

```bash
rg -n "TB[D]|TO[D]O|待[定]|不确[定]" docs/superpowers/specs/2026-07-05-mobile-app-full-client-design.md docs/superpowers/plans/2026-07-05-mobile-app-foundation.md
```

Expected: no matches in the spec or plan. If it matches the literal command text in the plan, confirm it is inside this validation command only.

- [ ] **Step 3: Run diff check**

Run:

```bash
git diff --check -- mobile-shell frontend/src/app/mobile-app frontend/src/features/mobile-app docs/AI_LOG.md docs/superpowers/specs/2026-07-05-mobile-app-full-client-design.md docs/superpowers/plans/2026-07-05-mobile-app-foundation.md
```

Expected: no whitespace errors.

- [ ] **Step 4: Final commit for docs if not already committed**

Because the workspace may contain unrelated dirty files, stage only files from this plan:

```bash
git add docs/superpowers/specs/2026-07-05-mobile-app-full-client-design.md docs/superpowers/plans/2026-07-05-mobile-app-foundation.md
git add -p docs/AI_LOG.md
git commit -m "docs: plan mobile app foundation"
```

If `docs/AI_LOG.md` already contains unrelated unstaged changes that cannot be safely isolated, do not stage it; report that the AI log was appended but not committed to avoid mixing unrelated work.

## Self-Review

- Spec coverage: this plan covers the app shell, mobile route, dedicated mobile layout, mobile navigation, mobile home, permission filtering, development URLs, and initial validation. It intentionally defers the detailed business modules to follow-up plans because the full spec spans multiple subsystems.
- Placeholder scan: the plan contains no unresolved implementation placeholders. The `HH:MM` timestamp template in the AI log step must be replaced with the actual current time during execution.
- Type consistency: `MobileNavItem`, `MobileModuleGroup`, `getVisibleMobileModules`, `getMobileHomeShortcuts`, and `getMobilePermissionLabels` are defined in Task 3 and consumed in Task 4 with matching names.
