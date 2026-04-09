"use client";

import { useState } from "react";
import { ArrowUpDown, Settings as SettingsIcon } from "lucide-react";
import { NavigationOrderDialog } from "@/components/layout/NavigationOrderDialog";
import { useNavigationItems, useUpdateNavigationItems } from "@/lib/hooks/useNavigation";
import type { NavigationItem } from "@/types/navigation";

export default function SettingsPage() {
  const [dialogOpen, setDialogOpen] = useState(false);
  const { data: navigationItems = [] } = useNavigationItems();
  const updateNavigationMutation = useUpdateNavigationItems();

  function handleSave(items: NavigationItem[]) {
    updateNavigationMutation.mutate(
      items.map((item, index) => ({ key: item.key, sort_order: index })),
      { onSuccess: () => setDialogOpen(false) }
    );
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex h-14 flex-shrink-0 items-center justify-between border-b border-gray-100 bg-white px-8">
        <h1 className="text-sm font-semibold text-gray-900">设置</h1>
      </header>

      <div className="flex-1 overflow-auto px-8 py-5">
        <section className="max-w-3xl rounded-2xl border border-gray-100 bg-white p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-4">
              <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
                <SettingsIcon size={20} />
              </div>
              <div>
                <h2 className="text-base font-semibold text-gray-900">导航栏顺序</h2>
                <p className="mt-1 text-sm text-gray-500">
                  调整左侧导航栏模块的显示顺序，保存后会立即生效。
                </p>
              </div>
            </div>
            <button
              onClick={() => setDialogOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
            >
              <ArrowUpDown size={15} />
              调整顺序
            </button>
          </div>

          <div className="mt-6 grid gap-3 md:grid-cols-2">
            {navigationItems.map((item, index) => (
              <div
                key={item.key}
                className="rounded-xl border border-gray-200 bg-gray-50/70 px-4 py-3"
              >
                <div className="text-sm font-medium text-gray-900">{item.label}</div>
                <div className="mt-1 text-xs text-gray-400">当前第 {index + 1} 位</div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <NavigationOrderDialog
        open={dialogOpen}
        items={navigationItems}
        isSaving={updateNavigationMutation.isPending}
        onClose={() => setDialogOpen(false)}
        onSave={handleSave}
      />
    </div>
  );
}
