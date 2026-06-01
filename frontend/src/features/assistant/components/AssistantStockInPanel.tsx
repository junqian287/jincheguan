"use client";

import {
  type ChangeEvent,
  type KeyboardEvent,
  type RefObject,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import {
  Bot,
  ExternalLink,
  Loader2,
  Paperclip,
  Plus,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { dispatchAssistantMessage } from "@/features/assistant";
import {
  buildAssistantContextualPrompts,
  type AssistantContextualPrompt,
} from "@/features/assistant/lib/contextualPrompts";
import { useAssistantPageContext } from "@/features/assistant/lib/useAssistantPageContext";
import { type User, UserAvatar, useAuth } from "@/shared/auth";
import { cn } from "@/shared/lib/utils";

type SelectedAttachment = {
  id: string;
  file: File;
  url: string;
};

type ChatAttachment = {
  id: string;
  name: string;
  url: string;
};

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  attachments?: ChatAttachment[];
};

const ASSISTANT_CONVERSATION_STORAGE_KEY = "jincheguan.assistant.conversationId";

interface AssistantStockInPanelProps {
  compact?: boolean;
  onClose?: () => void;
}

function nextId(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function getInitialConversationId() {
  if (typeof window === "undefined") return nextId("conversation");
  const stored = window.localStorage.getItem(ASSISTANT_CONVERSATION_STORAGE_KEY);
  if (stored) return stored;
  const id = nextId("conversation");
  window.localStorage.setItem(ASSISTANT_CONVERSATION_STORAGE_KEY, id);
  return id;
}

export function AssistantStockInPanel({ compact = false, onClose }: AssistantStockInPanelProps) {
  const { user } = useAuth();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const objectUrlsRef = useRef<Set<string>>(new Set());
  const [message, setMessage] = useState("");
  const [attachments, setAttachments] = useState<SelectedAttachment[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState(false);
  const [conversationId, setConversationId] = useState(getInitialConversationId);

  const greetingName = useMemo(() => {
    const name = user?.real_name || user?.username;
    if (!name) return "";
    return name.length > 8 ? "" : `，${name}`;
  }, [user]);

  const hasMessages = messages.length > 0;
  const pageContext = useAssistantPageContext(pathname, searchParams);
  const contextualPrompts = useMemo(
    () => buildAssistantContextualPrompts(pageContext),
    [pageContext]
  );

  useEffect(() => {
    const scrollRoot = scrollRef.current;
    if (!scrollRoot) return;
    scrollRoot.scrollTo({ top: scrollRoot.scrollHeight, behavior: "smooth" });
  }, [messages, pending]);

  useEffect(() => {
    const urls = objectUrlsRef.current;
    return () => {
      urls.forEach((url) => URL.revokeObjectURL(url));
      urls.clear();
    };
  }, []);

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(event.target.files ?? []);
    if (selected.length === 0) return;
    const nextAttachments = selected.map((file) => {
      const url = URL.createObjectURL(file);
      objectUrlsRef.current.add(url);
      return {
        id: nextId("file"),
        file,
        url,
      };
    });
    setAttachments((current) => [...current, ...nextAttachments]);
    event.target.value = "";
  }

  function removeAttachment(id: string) {
    setAttachments((current) => {
      const target = current.find((item) => item.id === id);
      if (target) {
        URL.revokeObjectURL(target.url);
        objectUrlsRef.current.delete(target.url);
      }
      return current.filter((item) => item.id !== id);
    });
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey) return;
    event.preventDefault();
    void submitMessage();
  }

  async function submitMessage() {
    if (pending) return;
    const trimmed = message.trim();
    if (!trimmed && attachments.length === 0) {
      toast.error("请输入消息或上传图片");
      return;
    }

    const prompt = trimmed || "入库";
    const filesForRequest = attachments.map((item) => item.file);
    const chatAttachments = attachments.map((item) => ({
      id: item.id,
      name: item.file.name,
      url: item.url,
    }));

    setMessages((current) => [
      ...current,
      {
        id: nextId("user"),
        role: "user",
        content: prompt,
        attachments: chatAttachments,
      },
    ]);
    setMessage("");
    setAttachments([]);

    await runAssistantMessage(filesForRequest, prompt);
  }

  async function submitSuggestedPrompt(prompt: string) {
    if (pending) return;
    setMessage("");
    setAttachments((current) => {
      current.forEach((item) => {
        URL.revokeObjectURL(item.url);
        objectUrlsRef.current.delete(item.url);
      });
      return [];
    });
    setMessages((current) => [
      ...current,
      {
        id: nextId("user"),
        role: "user",
        content: prompt,
      },
    ]);
    await runAssistantMessage([], prompt);
  }

  async function runAssistantMessage(files: File[], prompt: string) {
    setPending(true);
    try {
      const response = await dispatchAssistantMessage({
        files,
        message: prompt,
        conversation_id: conversationId,
        context: pageContext,
      });
      if (response.conversation_id && response.conversation_id !== conversationId) {
        setConversationId(response.conversation_id);
        window.localStorage.setItem(ASSISTANT_CONVERSATION_STORAGE_KEY, response.conversation_id);
      }
      setMessages((current) => [
        ...current,
        {
          id: nextId("assistant"),
          role: "assistant",
          content: response.message,
        },
      ]);
    } catch (error) {
      const detail = error instanceof Error ? error.message : "AI 助手处理失败";
      toast.error(detail);
      setMessages((current) => [
        ...current,
        {
          id: nextId("assistant"),
          role: "assistant",
          content: detail,
        },
      ]);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={cn("flex h-full min-h-0 flex-col bg-white", compact && "bg-[var(--color-surface)]")}>
      {compact ? <CompactHeader onClose={onClose} /> : null}

      <div ref={scrollRef} className="min-h-0 flex-1 overflow-auto">
        <div
          className={cn(
            "mx-auto flex min-h-full w-full flex-col",
            compact ? "px-4 py-4" : "max-w-5xl px-6 py-10"
          )}
        >
          {!hasMessages ? (
            <EmptyChatState
              compact={compact}
              greetingName={greetingName}
              prompts={contextualPrompts}
              onPromptSelect={(prompt) => void submitSuggestedPrompt(prompt)}
            />
          ) : (
            <ChatThread compact={compact} messages={messages} pending={pending} user={user} />
          )}
        </div>
      </div>

      <ChatComposer
        compact={compact}
        message={message}
        attachments={attachments}
        pending={pending}
        fileInputRef={fileInputRef}
        onMessageChange={setMessage}
        onFileChange={handleFileChange}
        onRemoveAttachment={removeAttachment}
        onSubmit={() => void submitMessage()}
        onKeyDown={handleComposerKeyDown}
      />
    </div>
  );
}

function CompactHeader({ onClose }: { onClose?: () => void }) {
  return (
    <div className="flex h-14 shrink-0 items-center justify-between border-b border-[var(--color-hairline)] px-4">
      <div className="flex min-w-0 items-center gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--color-ink)] text-white">
          <Sparkles size={15} />
        </div>
        <div className="min-w-0">
          <div className="truncate text-[13px] font-semibold text-[var(--color-ink)]">金车管 AI 助手</div>
          <div className="truncate text-[11px] text-[var(--color-ink-subtle)]">门店经营</div>
        </div>
      </div>
      <div className="flex items-center gap-1.5">
        <Link href="/assistant" className="btn-ghost h-8 w-8 p-0" title="展开" aria-label="展开 AI 对话页">
          <ExternalLink size={15} />
        </Link>
        {onClose ? (
          <button type="button" onClick={onClose} className="btn-ghost h-8 w-8 p-0" aria-label="关闭 AI 助理">
            <X size={16} />
          </button>
        ) : null}
      </div>
    </div>
  );
}

function EmptyChatState({
  compact,
  greetingName,
  prompts,
  onPromptSelect,
}: {
  compact: boolean;
  greetingName: string;
  prompts: AssistantContextualPrompt[];
  onPromptSelect: (prompt: string) => void;
}) {
  return (
    <div className={cn("flex flex-1 flex-col items-center justify-center text-center", compact ? "pb-8" : "pb-20")}>
      <div className={cn("mb-5 flex items-center justify-center rounded-full bg-[var(--color-ink)] text-white", compact ? "h-11 w-11" : "h-14 w-14")}>
        <Bot size={compact ? 21 : 26} />
      </div>
      <h1 className={cn("font-display font-medium tracking-tight text-[var(--color-ink)]", compact ? "text-[22px]" : "text-[32px]")}>
        金车管 AI 助手
      </h1>
      <p className={cn("mt-3 text-[var(--color-ink-muted)]", compact ? "text-[12px]" : "text-[14px]")}>
        你好{greetingName}。
      </p>
      {prompts.length > 0 ? (
        <div className={cn("mt-5 flex flex-wrap justify-center gap-2", compact ? "max-w-[280px]" : "max-w-[520px]")}>
          {prompts.map((item) => (
            <button
              key={`${item.label}-${item.prompt}`}
              type="button"
              onClick={() => onPromptSelect(item.prompt)}
              className={cn(
                "rounded-full border border-[var(--color-hairline)] bg-[var(--color-surface)] px-3 py-1.5 font-medium text-[var(--color-ink)] shadow-sm transition hover:border-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]",
                compact ? "text-[12px]" : "text-[13px]"
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function ChatThread({
  compact,
  messages,
  pending,
  user,
}: {
  compact: boolean;
  messages: ChatMessage[];
  pending: boolean;
  user: User | null;
}) {
  return (
    <div className={cn("w-full space-y-5", compact ? "pb-4" : "pb-8")}>
      {messages.map((item) => (
        <ChatMessageRow key={item.id} message={item} compact={compact} user={user} />
      ))}
      {pending ? (
        <div className="flex justify-start">
          <div className="flex max-w-[min(100%,760px)] items-start gap-2.5">
            <AssistantAvatar compact={compact} />
            <div className="inline-flex items-center gap-2 rounded-2xl border border-[var(--color-hairline)] bg-[var(--color-surface)] px-4 py-3 text-[13px] text-[var(--color-ink-muted)]">
              <Loader2 size={15} className="animate-spin" />
              正在处理
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function ChatMessageRow({
  message,
  compact,
  user,
}: {
  message: ChatMessage;
  compact: boolean;
  user: User | null;
}) {
  const isUser = message.role === "user";
  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "flex max-w-[min(100%,760px)] items-start gap-2.5",
          isUser ? "ml-5 flex-row-reverse" : "mr-5"
        )}
      >
        {isUser ? (
          <UserAvatar
            user={user}
            size="sm"
            className={cn("mt-0.5", compact && "h-8 w-8 text-[12px]")}
          />
        ) : (
          <AssistantAvatar compact={compact} />
        )}
        <ChatBubble message={message} compact={compact} />
      </div>
    </div>
  );
}

function AssistantAvatar({ compact }: { compact: boolean }) {
  return (
    <span
      className={cn(
        "mt-0.5 inline-flex shrink-0 items-center justify-center rounded-full bg-[var(--color-ink)] text-white shadow-[inset_0_0_0_1px_rgb(255_255_255_/_0.18)]",
        compact ? "h-8 w-8" : "h-9 w-9"
      )}
      aria-hidden
    >
      <Sparkles size={compact ? 14 : 16} />
    </span>
  );
}

function ChatBubble({ message, compact }: { message: ChatMessage; compact: boolean }) {
  const isUser = message.role === "user";
  return (
    <div
      className={cn(
        "min-w-0 rounded-2xl px-4 py-3 text-[14px] leading-6",
        isUser
          ? "bg-[var(--color-ink)] text-white shadow-[0_14px_34px_rgb(15_23_42_/_0.18)]"
          : "border border-[var(--color-hairline)] bg-[var(--color-surface)] text-[var(--color-ink)]",
        compact && "text-[13px]"
      )}
    >
      {message.attachments?.length ? (
        <div className="mb-3 grid grid-cols-2 gap-2">
          {message.attachments.map((attachment) => (
            <div key={attachment.id} className="overflow-hidden rounded-lg bg-black/5">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={attachment.url} alt={attachment.name} className="h-24 w-full object-cover" />
            </div>
          ))}
        </div>
      ) : null}
      <p className="whitespace-pre-wrap break-words">{message.content}</p>
    </div>
  );
}

function ChatComposer({
  compact,
  message,
  attachments,
  pending,
  fileInputRef,
  onMessageChange,
  onFileChange,
  onRemoveAttachment,
  onSubmit,
  onKeyDown,
}: {
  compact: boolean;
  message: string;
  attachments: SelectedAttachment[];
  pending: boolean;
  fileInputRef: RefObject<HTMLInputElement | null>;
  onMessageChange: (value: string) => void;
  onFileChange: (event: ChangeEvent<HTMLInputElement>) => void;
  onRemoveAttachment: (id: string) => void;
  onSubmit: () => void;
  onKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => void;
}) {
  return (
    <div className={cn("shrink-0", compact ? "border-t border-[var(--color-hairline)] px-3 py-3" : "px-6 pb-7")}>
      <div className={cn("mx-auto overflow-hidden border border-[var(--color-hairline-strong)] bg-white shadow-[0_20px_70px_rgb(15_23_42_/_0.13)]", compact ? "rounded-2xl" : "max-w-3xl rounded-[28px]")}>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/bmp,image/gif,image/tiff"
          multiple
          className="hidden"
          onChange={onFileChange}
        />

        {attachments.length > 0 ? (
          <div className="flex gap-2 overflow-x-auto px-3 pt-3">
            {attachments.map((attachment) => (
              <div key={attachment.id} className="relative h-16 w-16 shrink-0 overflow-hidden rounded-xl border border-[var(--color-hairline)] bg-[var(--color-surface-muted)]">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={attachment.url} alt={attachment.file.name} className="h-full w-full object-cover" />
                <button
                  type="button"
                  onClick={() => onRemoveAttachment(attachment.id)}
                  className="absolute right-1 top-1 flex h-5 w-5 items-center justify-center rounded-full bg-black/65 text-white"
                  aria-label={`移除 ${attachment.file.name}`}
                >
                  <X size={12} />
                </button>
              </div>
            ))}
          </div>
        ) : null}

        <div className="flex items-end gap-2 px-3 py-3">
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="mb-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[var(--color-ink-muted)] transition hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
            aria-label="上传图片"
            title="上传图片"
          >
            <Plus size={21} />
          </button>
          <textarea
            value={message}
            onChange={(event) => onMessageChange(event.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            className={cn("max-h-28 min-h-9 flex-1 resize-none bg-transparent py-2 text-[15px] leading-5 text-[var(--color-ink)] outline-none placeholder:text-[var(--color-ink-subtle)]", compact && "text-[13px]")}
            placeholder="输入业务意图"
          />
          <div className="mb-0.5 flex items-center gap-1">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="hidden h-9 w-9 items-center justify-center rounded-full text-[var(--color-ink-muted)] transition hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)] sm:flex"
              aria-label="添加附件"
              title="添加附件"
            >
              <Paperclip size={17} />
            </button>
            <button
              type="button"
              onClick={onSubmit}
              disabled={pending}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-[var(--color-ink)] text-white shadow-[0_10px_24px_rgb(15_23_42_/_0.20)] transition hover:scale-[1.03] disabled:opacity-60"
              aria-label="发送"
              title="发送"
            >
              {pending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
