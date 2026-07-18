"use client";

import { Sparkles } from "lucide-react";
import { AssistantPanel } from "@/features/assistant/components/AssistantPanel";

export function MobileAssistantPage() {
  return (
    <div className="flex min-h-[calc(100dvh-132px)] flex-col gap-3">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">AI 助手</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">查询库存、车辆状态、财务和经营概况</div>
        </div>
        <div className="rounded-full bg-[#eef2ff] p-2 text-[#3730a3]">
          <Sparkles size={18} />
        </div>
      </header>
      <section className="min-h-[560px] flex-1 overflow-hidden rounded-xl border border-[#e5e7eb] bg-white">
        <AssistantPanel compact />
      </section>
    </div>
  );
}
