"use client";

import Link from "next/link";
import { AssistantStockInPanel } from "@/features/assistant/components/AssistantStockInPanel";

export function AssistantPage() {
  return (
    <div className="relative h-full min-h-0">
      <div className="absolute right-6 top-4 z-10">
        <div className="flex items-center gap-2">
          <Link href="/assistant/knowledge" className="btn-secondary h-9 px-3 text-[13px]">
            知识库
          </Link>
          <Link href="/assistant/runs" className="btn-secondary h-9 px-3 text-[13px]">
            运行回放
          </Link>
        </div>
      </div>
      <AssistantStockInPanel />
    </div>
  );
}
