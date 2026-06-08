"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowLeft, GitBranch, RefreshCw, Wrench } from "lucide-react";
import { toast } from "sonner";
import { listAssistantRuns } from "@/features/assistant";
import type { AssistantReplayRun } from "@/features/assistant/types/assistant";

export function AssistantRunsPage() {
  const [conversationId, setConversationId] = useState("");
  const [runs, setRuns] = useState<AssistantReplayRun[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  async function loadRuns() {
    setLoading(true);
    try {
      const response = await listAssistantRuns({
        conversation_id: conversationId.trim() || undefined,
        limit: 50,
      });
      setRuns(response.items);
      setTotal(response.total);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "AI 回放加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadRuns();
    // 首次进入页面自动加载；筛选由按钮触发，避免每次输入都打接口。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const emptyText = useMemo(() => {
    if (loading) return "正在加载";
    if (conversationId.trim()) return "这个会话暂时没有可回放记录";
    return "暂时没有 AI 运行记录";
  }, [conversationId, loading]);

  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      <header className="flex h-16 shrink-0 items-center justify-between border-b border-[var(--color-hairline)] px-6">
        <div className="flex min-w-0 items-center gap-3">
          <Link href="/assistant" className="btn-ghost h-9 w-9 p-0" aria-label="返回 AI 助理">
            <ArrowLeft size={17} />
          </Link>
          <div className="min-w-0">
            <h1 className="truncate text-[16px] font-semibold text-[var(--color-ink)]">AI 运行回放</h1>
            <p className="truncate text-[12px] text-[var(--color-ink-subtle)]">
              最近 {total} 条运行记录，按租户和权限隔离
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void loadRuns()}
          disabled={loading}
          className="btn-secondary h-9 gap-2 px-3 text-[13px]"
        >
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
          刷新
        </button>
      </header>

      <main className="min-h-0 flex-1 overflow-auto px-6 py-5">
        <section className="mb-4 flex flex-wrap items-center gap-3">
          <input
            value={conversationId}
            onChange={(event) => setConversationId(event.target.value)}
            placeholder="按 conversation_id 筛选"
            className="h-10 w-[320px] max-w-full rounded-lg border border-[var(--color-hairline-strong)] px-3 text-[13px] outline-none focus:border-[var(--color-ink)]"
          />
          <button type="button" onClick={() => void loadRuns()} className="btn-primary h-10 px-4 text-[13px]">
            查询
          </button>
        </section>

        {runs.length === 0 ? (
          <div className="rounded-xl border border-[var(--color-hairline)] px-5 py-10 text-center text-[14px] text-[var(--color-ink-muted)]">
            {emptyText}
          </div>
        ) : (
          <div className="overflow-hidden rounded-xl border border-[var(--color-hairline)]">
            <table className="w-full min-w-[980px] border-collapse text-left text-[13px]">
              <thead className="bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]">
                <tr>
                  <th className="px-4 py-3 font-medium">时间</th>
                  <th className="px-4 py-3 font-medium">用户</th>
                  <th className="px-4 py-3 font-medium">意图</th>
                  <th className="px-4 py-3 font-medium">工具</th>
                  <th className="px-4 py-3 font-medium">用户消息</th>
                  <th className="px-4 py-3 font-medium">结果</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-hairline)]">
                {runs.map((run) => (
                  <tr key={run.id} className="align-top">
                    <td className="whitespace-nowrap px-4 py-3 text-[var(--color-ink-muted)]">
                      {formatDateTime(run.created_at)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-[var(--color-ink)]">{run.actor_name}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-[var(--color-ink)]">{run.intent ?? "-"}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-[var(--color-ink)]">{run.tool_name ?? "-"}</td>
                    <td className="max-w-[280px] px-4 py-3 text-[var(--color-ink)]">
                      <div className="line-clamp-3 whitespace-pre-wrap">{run.message || "上传图片"}</div>
                      {run.conversation_id ? (
                        <div className="mt-2 text-[11px] text-[var(--color-ink-subtle)]">{run.conversation_id}</div>
                      ) : null}
                    </td>
                    <td className="max-w-[360px] px-4 py-3 text-[var(--color-ink)]">
                      <div className="line-clamp-3 whitespace-pre-wrap">{run.response_summary ?? "-"}</div>
                      <ReplayDetails run={run} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </div>
  );
}

function ReplayDetails({ run }: { run: AssistantReplayRun }) {
  const modelCall = run.model_call || {};
  const hasModelCall =
    Boolean(modelCall.provider) || Boolean(modelCall.model) || typeof modelCall.prompt_chars === "number";

  return (
    <div className="mt-2 space-y-2">
      {hasModelCall ? (
        <div className="flex flex-wrap gap-x-3 gap-y-1 rounded-lg bg-[var(--color-surface-muted)] px-3 py-2 text-[11px] text-[var(--color-ink-muted)]">
          <span>Provider {String(modelCall.provider ?? "-")}</span>
          <span>Model {String(modelCall.model ?? run.model ?? "-")}</span>
          <span>Prompt {String(modelCall.prompt_chars ?? "-")} chars</span>
        </div>
      ) : null}

      {run.graph_trace.length > 0 ? (
        <details>
          <summary className="flex cursor-pointer items-center gap-1.5 text-[12px] text-[var(--color-ink-muted)]">
            <GitBranch size={13} />
            LangGraph 节点 {run.graph_trace.length} 个
          </summary>
          <ol className="mt-2 space-y-1 rounded-lg bg-[var(--color-surface-muted)] p-3 text-[11px] leading-5 text-[var(--color-ink-muted)]">
            {run.graph_trace.map((step, index) => (
              <li key={`${String(step.node ?? "node")}-${index}`}>
                <span className="font-medium text-[var(--color-ink)]">{String(step.node ?? "-")}</span>
                <span> · {String(step.status ?? "-")}</span>
              </li>
            ))}
          </ol>
        </details>
      ) : null}

      {run.tool_result ? (
        <details>
          <summary className="cursor-pointer text-[12px] text-[var(--color-ink-muted)]">工具结果</summary>
          <pre className="mt-2 max-h-44 overflow-auto rounded-lg bg-[var(--color-surface-muted)] p-3 text-[11px] leading-5 text-[var(--color-ink-muted)]">
            {JSON.stringify(run.tool_result, null, 2)}
          </pre>
        </details>
      ) : null}

      {run.tool_calls.length ? (
        <details>
          <summary className="flex cursor-pointer items-center gap-1.5 text-[12px] text-[var(--color-ink-muted)]">
            <Wrench size={13} />
            工具调用 {run.tool_calls.length} 次
          </summary>
          <div className="mt-2 space-y-2">
            {run.tool_calls.map((call) => (
              <div key={call.id} className="rounded-lg bg-[var(--color-surface-muted)] p-3 text-[11px] leading-5 text-[var(--color-ink-muted)]">
                <div className="flex flex-wrap gap-x-3 gap-y-1">
                  <span className="font-medium text-[var(--color-ink)]">{call.tool_name ?? "-"}</span>
                  <span>模块 {call.module ?? "-"}</span>
                  <span>状态 {call.status ?? "-"}</span>
                  <span>风险 {call.risk_level ?? "-"}</span>
                  <span>{call.write ? "写入" : "查询"}</span>
                  <span>确认 {call.confirmation_mode ?? "-"}</span>
                  <span>{call.requires_confirmation ? "需确认" : "无需确认"}</span>
                  <span>{call.normalization_applied ? "已归一化" : "未归一化"}</span>
                </div>
                <div className="mt-1 text-[var(--color-ink-subtle)]">
                  {call.input_schema ?? "-"} → {call.output_schema ?? "-"}
                  {call.service_method ? ` · ${call.service_method}` : ""}
                </div>
                <pre className="mt-2 max-h-36 overflow-auto whitespace-pre-wrap">
                  {JSON.stringify(
                    {
                      raw_arguments: call.raw_arguments,
                      normalized_arguments: call.normalized_arguments,
                      final_arguments: call.final_arguments || call.arguments,
                      result: call.result,
                    },
                    null,
                    2,
                  )}
                </pre>
              </div>
            ))}
          </div>
        </details>
      ) : null}
    </div>
  );
}

function formatDateTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
