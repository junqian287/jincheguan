"use client";

import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { ArrowUp, Bot, Loader2, Square, UserRound } from "lucide-react";
import { dispatchAssistantMessage } from "@/features/assistant/api/assistant";
import { getAssistantTimeGreeting } from "@/features/assistant/lib/greeting";
import { useAssistantPageContext } from "@/features/assistant/lib/useAssistantPageContext";
import { useAuth } from "@/shared/auth";
import { cn } from "@/shared/lib/utils";

type AssistantMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

type AssistantPanelProps = {
  compact?: boolean;
  onClose?: () => void;
};

export function AssistantPanel({ compact = false, onClose }: AssistantPanelProps) {
  const { user } = useAuth();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const pageContext = useAssistantPageContext(pathname, searchParams);
  const accountName = user?.real_name?.trim() || user?.username?.trim() || "";
  const [messages, setMessages] = useState<AssistantMessage[]>([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | undefined>();
  const [pending, setPending] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  async function submitMessage(event?: FormEvent<HTMLFormElement>, prompt?: string) {
    event?.preventDefault();
    const text = (prompt ?? input).trim();
    if (!text || pending) return;

    const userMessage: AssistantMessage = {
      id: makeMessageId("user"),
      role: "user",
      content: text,
    };
    setMessages((current) => [...current, userMessage]);
    setInput("");
    setPending(true);

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const response = await dispatchAssistantMessage({
        message: text,
        conversation_id: conversationId,
        context: pageContext,
        signal: controller.signal,
      });
      if (response.conversation_id) setConversationId(response.conversation_id);
      setMessages((current) => [
        ...current,
        {
          id: makeMessageId("assistant"),
          role: "assistant",
          content: response.message,
        },
      ]);
    } catch (error) {
      if (isAbortError(error)) return;
      setMessages((current) => [
        ...current,
        {
          id: makeMessageId("assistant"),
          role: "assistant",
          content: error instanceof Error ? error.message : "AI助手暂时无法完成查询，请稍后再试。",
        },
      ]);
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setPending(false);
    }
  }

  function stopRequest() {
    abortRef.current?.abort();
    abortRef.current = null;
    setPending(false);
  }

  return (
    <section className={cn("flex h-full min-h-0 flex-col bg-white", compact ? "w-full" : "min-h-[calc(100vh-64px)]")}>
      <header className="flex min-h-16 shrink-0 items-center justify-between border-b border-[var(--color-hairline)] px-5">
        <div className="min-w-0">
          <h1 className="truncate text-[16px] font-semibold text-[var(--color-ink)]">AI助手</h1>
        </div>
        {onClose ? (
          <button type="button" onClick={onClose} className="btn-ghost h-9 px-3 text-[13px]">
            关闭
          </button>
        ) : null}
      </header>

      <main className="min-h-0 flex-1 overflow-auto px-5 py-4">
        {messages.length === 0 ? (
          <EmptyState accountName={accountName} />
        ) : (
          <div className="space-y-4">
            {messages.map((message) => (
              <MessageBubble key={message.id} message={message} />
            ))}
            {pending ? (
              <div className="flex items-center gap-2 text-[13px] text-[var(--color-ink-muted)]">
                <Loader2 size={15} className="animate-spin" />
                正在查询
              </div>
            ) : null}
          </div>
        )}
      </main>

      <form onSubmit={(event) => void submitMessage(event)} className="shrink-0 border-t border-[var(--color-hairline)] p-4">
        <div className="flex items-end gap-2 rounded-lg border border-[var(--color-hairline-strong)] bg-white p-2 focus-within:border-[var(--color-ink)]">
          <textarea
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="输入问题"
            rows={1}
            className="max-h-32 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-[14px] leading-6 text-[var(--color-ink)] outline-none placeholder:text-[var(--color-ink-subtle)]"
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void submitMessage();
              }
            }}
          />
          <button
            type={pending ? "button" : "submit"}
            onClick={pending ? stopRequest : undefined}
            disabled={!pending && !input.trim()}
            className="btn-primary h-10 w-10 shrink-0 p-0 disabled:cursor-not-allowed disabled:opacity-45"
            aria-label={pending ? "停止查询" : "发送"}
            title={pending ? "停止查询" : "发送"}
          >
            {pending ? <Square size={13} fill="currentColor" strokeWidth={0} /> : <ArrowUp size={21} strokeWidth={2.4} />}
          </button>
        </div>
      </form>
    </section>
  );
}

function EmptyState({ accountName }: { accountName: string }) {
  const greeting = getAssistantTimeGreeting();
  const welcomeText = accountName ? `${accountName}，${greeting}` : greeting;
  const accountInitial = (accountName || greeting).slice(0, 1).toUpperCase();
  return (
    <div className="flex h-full min-h-[360px] items-center justify-center px-1">
      <div className="w-full max-w-[360px] rounded-lg border border-[var(--color-hairline)] bg-[var(--color-surface-muted)] px-4 py-3 shadow-[0_16px_40px_rgba(15,23,42,0.08)]">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[var(--color-ink)] text-[14px] font-semibold text-white shadow-[0_8px_20px_rgba(15,23,42,0.18)]">
            {accountInitial}
          </div>
          <div className="min-w-0 text-[17px] font-semibold leading-6 text-[var(--color-ink)]">{welcomeText}</div>
        </div>
      </div>
    </div>
  );
}

function MessageBubble({ message }: { message: AssistantMessage }) {
  const isUser = message.role === "user";
  return (
    <div className={cn("flex gap-3", isUser ? "justify-end" : "justify-start")}>
      {!isUser ? (
        <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]">
          <Bot size={16} />
        </div>
      ) : null}
      <div
        className={cn(
          "max-w-[82%] whitespace-pre-wrap break-words rounded-lg px-3 py-2 text-[14px] leading-6",
          isUser ? "bg-[var(--color-ink)] text-white" : "bg-[var(--color-surface-muted)] text-[var(--color-ink)]"
        )}
      >
        {message.content}
      </div>
      {isUser ? (
        <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]">
          <UserRound size={16} />
        </div>
      ) : null}
    </div>
  );
}

function makeMessageId(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}
