"use client";

import {
  type ChangeEvent,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import {
  CheckCircle2,
  ExternalLink,
  Loader2,
  Paperclip,
  Plus,
  Save,
  ArrowUp,
  Sparkles,
  Square,
  X,
} from "lucide-react";
import { toast } from "sonner";
import {
  cancelAssistantDraft,
  confirmAssistantDraft,
  dispatchAssistantMessage,
  updateAssistantDraft,
  type AssistantAutoStockInResponse,
  type AssistantConfirmation,
  type AssistantDraftOrder,
  type AssistantDraftActionResponse,
  type AssistantEditableDraft,
  type AssistantStockInPrepareResponse,
} from "@/features/assistant";
import { useConfirmExistingStockInOrder, useStockInMeta } from "@/features/procurement/stock-in";
import { useConfirmExistingStockOutOrder } from "@/features/sales/stock-out";
import { buildWarehouseOptions } from "@/features/inventory/warehouses/lib/warehouse-options";
import {
  getAssistantTimeGreeting,
} from "@/features/assistant/lib/greeting";
import {
  buildStockInDraftFormState,
  buildStockInDraftUpdatePayload,
  isStockInDraftFormDirty,
  stockInDraftTopLevelErrors,
  stockInDraftValidationErrorsForRow,
  type AssistantStockInDraftForm,
} from "@/features/assistant/lib/editableDrafts";
import { useAssistantPageContext } from "@/features/assistant/lib/useAssistantPageContext";
import { type User, UserAvatar, useAuth } from "@/shared/auth";
import { buildUserStorageScope } from "@/shared/lib/auth-scoped-storage";
import { cn } from "@/shared/lib/utils";
import { PortalDropdown, type PortalDropdownOption } from "@/shared/ui";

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
  stockIn?: AssistantStockInPrepareResponse | null;
  stockInAuto?: AssistantAutoStockInResponse | null;
  draftOrder?: AssistantDraftOrder | null;
  editableDraft?: AssistantEditableDraft | null;
  confirmation?: AssistantConfirmation | null;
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
  return nextId("conversation");
}

function getAssistantConversationStorageKey(user: User | null | undefined) {
  return `${ASSISTANT_CONVERSATION_STORAGE_KEY}.${buildUserStorageScope(user)}`;
}

function loadOrCreateConversationId(storageKey: string) {
  if (typeof window === "undefined") return nextId("conversation");
  const stored = window.localStorage.getItem(storageKey);
  if (stored) return stored;
  const id = nextId("conversation");
  window.localStorage.setItem(storageKey, id);
  return id;
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

export function AssistantStockInPanel({ compact = false, onClose }: AssistantStockInPanelProps) {
  const { user } = useAuth();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const objectUrlsRef = useRef<Set<string>>(new Set());
  const assistantRequestAbortRef = useRef<AbortController | null>(null);
  const confirmExistingStockIn = useConfirmExistingStockInOrder();
  const confirmExistingStockOut = useConfirmExistingStockOutOrder();
  const [message, setMessage] = useState("");
  const [attachments, setAttachments] = useState<SelectedAttachment[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState(false);
  const [confirmingStockInOrderId, setConfirmingStockInOrderId] = useState<string | null>(null);
  const [confirmingStockOutOrderId, setConfirmingStockOutOrderId] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState(getInitialConversationId);
  const conversationStorageKey = useMemo(() => getAssistantConversationStorageKey(user), [user]);

  useEffect(() => {
    setConversationId(loadOrCreateConversationId(conversationStorageKey));
    setMessages([]);
    setAttachments([]);
  }, [conversationStorageKey]);

  const assistantDisplayName = useMemo(() => {
    const name = user?.real_name || user?.username;
    if (!name) return "";
    return name.trim();
  }, [user]);

  const hasMessages = messages.length > 0;
  const pageContext = useAssistantPageContext(pathname, searchParams);

  useEffect(() => {
    const scrollRoot = scrollRef.current;
    if (!scrollRoot) return;
    scrollRoot.scrollTo({ top: scrollRoot.scrollHeight, behavior: "smooth" });
  }, [messages, pending]);

  useEffect(() => {
    const urls = objectUrlsRef.current;
    return () => {
      assistantRequestAbortRef.current?.abort();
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

    const requestPrompt = trimmed || "入库";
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
        content: trimmed,
        attachments: chatAttachments,
      },
    ]);
    setMessage("");
    setAttachments([]);

    await runAssistantMessage(filesForRequest, requestPrompt);
  }

  async function runAssistantMessage(files: File[], prompt: string) {
    const abortController = new AbortController();
    assistantRequestAbortRef.current = abortController;
    setPending(true);
    try {
      const response = await dispatchAssistantMessage({
        files,
        message: prompt,
        conversation_id: conversationId,
        context: pageContext,
        signal: abortController.signal,
      });
      if (response.conversation_id && response.conversation_id !== conversationId) {
        setConversationId(response.conversation_id);
        window.localStorage.setItem(conversationStorageKey, response.conversation_id);
      }
      setMessages((current) => [
        ...current,
        {
          id: nextId("assistant"),
          role: "assistant",
          content: response.message,
          stockIn: response.stock_in,
          stockInAuto: response.stock_in_auto,
          draftOrder: response.draft_order,
          editableDraft: response.editable_draft,
          confirmation: response.confirmation,
        },
      ]);
    } catch (error) {
      if (isAbortError(error)) {
        return;
      }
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
      if (assistantRequestAbortRef.current === abortController) {
        assistantRequestAbortRef.current = null;
        setPending(false);
      }
    }
  }

  function stopAssistantMessage() {
    assistantRequestAbortRef.current?.abort();
  }

  function appendAssistantDraftResult(result: AssistantDraftActionResponse) {
    setMessages((current) => [
      ...current,
      {
        id: nextId("assistant"),
        role: "assistant",
        content: result.message,
        stockInAuto: result.stock_in_auto as AssistantAutoStockInResponse | null,
        editableDraft: result.draft,
      },
    ]);
  }

  async function confirmStockInDraft(orderId: string, orderNo: string | null) {
    if (pending || confirmingStockInOrderId) return;
    setConfirmingStockInOrderId(orderId);
    try {
      const detail = await confirmExistingStockIn.mutateAsync({ id: orderId });
      const finalOrderNo = detail.order_no || orderNo || "这张入库草稿";
      setMessages((current) => [
        ...current,
        {
          id: nextId("assistant"),
          role: "assistant",
          content: `已确认入库 ${finalOrderNo}。库存和车架号台账已更新。`,
        },
      ]);
    } catch (error) {
      const detail = error instanceof Error ? error.message : "确认入库失败";
      setMessages((current) => [
        ...current,
        {
          id: nextId("assistant"),
          role: "assistant",
          content: `确认入库失败：${detail}\n草稿已保留，可以打开入库页修改后再提交。`,
        },
      ]);
    } finally {
      setConfirmingStockInOrderId(null);
    }
  }

  async function confirmStockOutDraft(orderId: string, orderNo: string | null) {
    if (pending || confirmingStockOutOrderId) return;
    setConfirmingStockOutOrderId(orderId);
    try {
      const detail = await confirmExistingStockOut.mutateAsync({ id: orderId });
      const finalOrderNo = detail.order_no || orderNo || "这张出库草稿";
      setMessages((current) => [
        ...current,
        {
          id: nextId("assistant"),
          role: "assistant",
          content: `已确认出库 ${finalOrderNo}。库存、车辆状态和收款/应收记录已更新。`,
        },
      ]);
    } catch (error) {
      const detail = error instanceof Error ? error.message : "确认出库失败";
      setMessages((current) => [
        ...current,
        {
          id: nextId("assistant"),
          role: "assistant",
          content: `确认出库失败：${detail}\n草稿已保留，可以打开出库页修改后再提交。`,
        },
      ]);
    } finally {
      setConfirmingStockOutOrderId(null);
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
              assistantDisplayName={assistantDisplayName}
            />
          ) : (
            <ChatThread
              compact={compact}
              messages={messages}
              pending={pending}
              user={user}
              confirmingStockInOrderId={confirmingStockInOrderId}
              onConfirmStockInDraft={(orderId, orderNo) => void confirmStockInDraft(orderId, orderNo)}
              confirmingStockOutOrderId={confirmingStockOutOrderId}
              onConfirmStockOutDraft={(orderId, orderNo) => void confirmStockOutDraft(orderId, orderNo)}
              onAssistantDraftConfirmed={appendAssistantDraftResult}
            />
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
        onStop={stopAssistantMessage}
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
  assistantDisplayName,
}: {
  compact: boolean;
  assistantDisplayName: string;
}) {
  const greeting = getAssistantTimeGreeting();
  const greetingText = assistantDisplayName ? `${greeting}，${assistantDisplayName}` : greeting;

  return (
    <div className={cn("flex flex-1 items-center justify-center text-center", compact ? "pb-8" : "pb-20")}>
      <p className={cn("font-medium text-[var(--color-ink)]", compact ? "text-[18px]" : "text-[28px]")}>
        {greetingText}
      </p>
    </div>
  );
}

function ChatThread({
  compact,
  messages,
  pending,
  user,
  confirmingStockInOrderId,
  onConfirmStockInDraft,
  confirmingStockOutOrderId,
  onConfirmStockOutDraft,
  onAssistantDraftConfirmed,
}: {
  compact: boolean;
  messages: ChatMessage[];
  pending: boolean;
  user: User | null;
  confirmingStockInOrderId: string | null;
  onConfirmStockInDraft: (orderId: string, orderNo: string | null) => void;
  confirmingStockOutOrderId: string | null;
  onConfirmStockOutDraft: (orderId: string, orderNo: string | null) => void;
  onAssistantDraftConfirmed: (result: AssistantDraftActionResponse) => void;
}) {
  return (
    <div className={cn("w-full space-y-5", compact ? "pb-4" : "pb-8")}>
      {messages.map((item) => (
        <ChatMessageRow
          key={item.id}
          message={item}
          compact={compact}
          user={user}
          actionDisabled={pending}
          confirmingStockInOrderId={confirmingStockInOrderId}
          onConfirmStockInDraft={onConfirmStockInDraft}
          confirmingStockOutOrderId={confirmingStockOutOrderId}
          onConfirmStockOutDraft={onConfirmStockOutDraft}
          onAssistantDraftConfirmed={onAssistantDraftConfirmed}
        />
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
  actionDisabled,
  confirmingStockInOrderId,
  onConfirmStockInDraft,
  confirmingStockOutOrderId,
  onConfirmStockOutDraft,
  onAssistantDraftConfirmed,
}: {
  message: ChatMessage;
  compact: boolean;
  user: User | null;
  actionDisabled: boolean;
  confirmingStockInOrderId: string | null;
  onConfirmStockInDraft: (orderId: string, orderNo: string | null) => void;
  confirmingStockOutOrderId: string | null;
  onConfirmStockOutDraft: (orderId: string, orderNo: string | null) => void;
  onAssistantDraftConfirmed: (result: AssistantDraftActionResponse) => void;
}) {
  const isUser = message.role === "user";
  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "flex items-start gap-2.5",
          isUser
            ? "ml-5 max-w-[min(100%,760px)] flex-row-reverse"
            : "mr-5 w-full max-w-[min(100%,960px)]"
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
        <ChatBubble
          message={message}
          compact={compact}
          actionDisabled={actionDisabled}
          confirmingStockInOrderId={confirmingStockInOrderId}
          onConfirmStockInDraft={onConfirmStockInDraft}
          confirmingStockOutOrderId={confirmingStockOutOrderId}
          onConfirmStockOutDraft={onConfirmStockOutDraft}
          onAssistantDraftConfirmed={onAssistantDraftConfirmed}
        />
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

function ChatBubble({
  message,
  compact,
  actionDisabled,
  confirmingStockInOrderId,
  onConfirmStockInDraft,
  confirmingStockOutOrderId,
  onConfirmStockOutDraft,
  onAssistantDraftConfirmed,
}: {
  message: ChatMessage;
  compact: boolean;
  actionDisabled: boolean;
  confirmingStockInOrderId: string | null;
  onConfirmStockInDraft: (orderId: string, orderNo: string | null) => void;
  confirmingStockOutOrderId: string | null;
  onConfirmStockOutDraft: (orderId: string, orderNo: string | null) => void;
  onAssistantDraftConfirmed: (result: AssistantDraftActionResponse) => void;
}) {
  const isUser = message.role === "user";
  return (
    <div
      className={cn(
        "min-w-0 rounded-2xl px-4 py-3 text-[14px] leading-6",
        isUser
          ? "bg-[var(--color-ink)] text-white shadow-[0_14px_34px_rgb(15_23_42_/_0.18)]"
          : "border border-[var(--color-hairline)] bg-[var(--color-surface)] text-[var(--color-ink)]",
        !isUser && "w-full",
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
      {message.content.trim() ? <p className="whitespace-pre-wrap break-words">{message.content}</p> : null}
      {!isUser && (message.stockIn || message.stockInAuto) ? (
        <StockInResultPanel
          stockIn={message.stockIn ?? null}
          stockInAuto={message.stockInAuto ?? null}
          editableDraft={message.editableDraft ?? null}
          actionDisabled={actionDisabled}
          confirmingStockInOrderId={confirmingStockInOrderId}
          onConfirmStockInDraft={onConfirmStockInDraft}
          onAssistantDraftConfirmed={onAssistantDraftConfirmed}
        />
      ) : null}
      {!isUser && message.draftOrder ? (
        <DraftOrderResultPanel
          draftOrder={message.draftOrder}
          actionDisabled={actionDisabled}
          confirmingStockOutOrderId={confirmingStockOutOrderId}
          onConfirmStockOutDraft={onConfirmStockOutDraft}
        />
      ) : null}
      {!isUser && message.confirmation && message.confirmation.type !== "stock_in_auto" ? (
        <ConfirmationResultPanel confirmation={message.confirmation} />
      ) : null}
    </div>
  );
}

function ConfirmationResultPanel({ confirmation }: { confirmation: AssistantConfirmation }) {
  return (
    <div className="mt-3 rounded-lg border border-[var(--color-hairline)] bg-[var(--color-surface-muted)] px-3 py-2 text-[12px] text-[var(--color-ink-muted)]">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-[var(--color-ink)]">{confirmation.title}</span>
        {confirmation.risk_level ? <span>风险 {confirmation.risk_level}</span> : null}
        {confirmation.confirm_action ? <span>动作 {confirmation.confirm_action}</span> : null}
      </div>
      {confirmation.summary ? <p className="mt-1 whitespace-pre-wrap break-words">{confirmation.summary}</p> : null}
      {confirmation.edit_url ? (
        <Link href={confirmation.edit_url} className="mt-2 inline-flex items-center gap-1 text-[var(--color-brand)]">
          <ExternalLink size={14} />
          编辑草稿
        </Link>
      ) : null}
    </div>
  );
}

function StockInResultPanel({
  stockIn,
  stockInAuto,
  editableDraft,
  actionDisabled,
  confirmingStockInOrderId,
  onConfirmStockInDraft,
  onAssistantDraftConfirmed,
}: {
  stockIn: AssistantStockInPrepareResponse | null;
  stockInAuto: AssistantAutoStockInResponse | null;
  editableDraft: AssistantEditableDraft | null;
  actionDisabled: boolean;
  confirmingStockInOrderId: string | null;
  onConfirmStockInDraft: (orderId: string, orderNo: string | null) => void;
  onAssistantDraftConfirmed: (result: AssistantDraftActionResponse) => void;
}) {
  const rows = stockIn?.rows ?? [];
  const draftOrderId = stockInAuto?.order_id ?? null;
  const canConfirmDraft = stockInAuto?.status === "draft_created" && Boolean(draftOrderId);
  const editHref = draftOrderId ? `/stock-in?order_id=${encodeURIComponent(draftOrderId)}` : "/stock-in";
  const isConfirming = draftOrderId !== null && confirmingStockInOrderId === draftOrderId;
  const hasEditableDraft = editableDraft?.action_type === "stock_in_auto" && editableDraft.status !== "draft_created";

  return (
    <div className="mt-3 border-t border-[var(--color-hairline)] pt-3">
      {stockInAuto?.order_no ? (
        <div className="text-[12px] text-[var(--color-ink-muted)]">单号 {stockInAuto.order_no}</div>
      ) : null}

      {rows.length > 0 && !hasEditableDraft ? (
        <div className="mt-3 max-h-72 overflow-auto rounded-lg border border-[var(--color-hairline)]">
          <table className="min-w-[560px] text-left text-[12px]">
            <thead className="sticky top-0 bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]">
              <tr>
                <th className="px-3 py-2 font-medium">车辆</th>
                <th className="px-3 py-2 font-medium">车型</th>
                <th className="px-3 py-2 font-medium">颜色</th>
                <th className="px-3 py-2 font-medium">车架号</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={`${row.frame_number ?? index}`} className="border-t border-[var(--color-hairline)]">
                  <td className="px-3 py-2 text-[var(--color-ink-muted)]">车辆 {index + 1}</td>
                  <td className="px-3 py-2">{row.system_model_name || row.model_name || "未识别"}</td>
                  <td className="px-3 py-2">{row.system_color || row.color || "未识别"}</td>
                  <td className="px-3 py-2 font-mono">{row.frame_number || row.raw_frame_number || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {stockInAuto?.issues.length && !hasEditableDraft ? (
        <div className="mt-3 space-y-1 text-[12px] text-[var(--color-danger)]">
          {stockInAuto.issues.map((issue, index) => (
            <div key={`${issue.frame_number ?? index}`} className="break-words">
              车辆 {index + 1}：{issue.reason}
            </div>
          ))}
        </div>
      ) : null}

      {hasEditableDraft ? (
        <EditableStockInDraftCard
          initialDraft={editableDraft}
          actionDisabled={actionDisabled}
          onConfirmed={onAssistantDraftConfirmed}
        />
      ) : null}

      {canConfirmDraft ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={actionDisabled || isConfirming}
            onClick={() => draftOrderId && onConfirmStockInDraft(draftOrderId, stockInAuto.order_no)}
            className="btn-primary h-8 px-3 text-[12px]"
          >
            {isConfirming ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
            确认入库
          </button>
          <Link href={editHref} className="btn-secondary h-8 px-3 text-[12px]">
            <ExternalLink size={14} />
            编辑草稿
          </Link>
        </div>
      ) : null}
    </div>
  );
}

function EditableStockInDraftCard({
  initialDraft,
  actionDisabled,
  onConfirmed,
}: {
  initialDraft: AssistantEditableDraft;
  actionDisabled: boolean;
  onConfirmed: (result: AssistantDraftActionResponse) => void;
}) {
  const [draft, setDraft] = useState(initialDraft);
  const [form, setForm] = useState<AssistantStockInDraftForm>(() => buildStockInDraftFormState(initialDraft));
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [showAllRows, setShowAllRows] = useState(false);
  const stockInMeta = useStockInMeta();

  useEffect(() => {
    setDraft(initialDraft);
    setForm(buildStockInDraftFormState(initialDraft));
    setShowAllRows(false);
  }, [initialDraft]);

  const hasErrors = draft.validation_errors.length > 0;
  const hasBlockingRowErrors = draft.validation_errors.some((error) => error.field === "rows");
  const isCancelled = draft.status === "cancelled";
  const controlsDisabled = actionDisabled || saving || confirming || cancelling || isCancelled;
  const isDirty = useMemo(() => isStockInDraftFormDirty(draft, form), [draft, form]);
  const topLevelErrors = useMemo(() => stockInDraftTopLevelErrors(draft), [draft]);
  const allRowIndexes = useMemo(() => form.rows.map((_, index) => index), [form.rows]);
  const rowErrorIndexes = useMemo(
    () =>
      new Set(
        draft.validation_errors
          .map((error) => error.row_index)
          .filter((index): index is number => typeof index === "number")
      ),
    [draft.validation_errors]
  );
  const primaryRowIndexes = useMemo(() => {
    const rowsWithErrors = allRowIndexes.filter((index) => rowErrorIndexes.has(index));
    return rowsWithErrors.length > 0 ? rowsWithErrors : allRowIndexes;
  }, [allRowIndexes, rowErrorIndexes]);
  const visibleRowIndexes = showAllRows ? allRowIndexes : primaryRowIndexes.slice(0, 8);
  const hiddenRowCount = showAllRows ? 0 : Math.max(allRowIndexes.length - visibleRowIndexes.length, 0);
  const confirmDisabled = controlsDisabled || hasBlockingRowErrors || (!isDirty && hasErrors);
  const confirmButtonText = hasBlockingRowErrors ? "补全信息后入库" : hasErrors ? "补全后入库" : "确认入库";
  const supplierOptions = useMemo(
    () => buildNameOptions(stockInMeta.data?.suppliers, form.supplier_name, "当前供应商"),
    [form.supplier_name, stockInMeta.data?.suppliers]
  );
  const warehouseOptions = useMemo(
    () => buildWarehouseOptions(stockInMeta.data?.warehouses, form.warehouse_name),
    [form.warehouse_name, stockInMeta.data?.warehouses]
  );

  function updateTopLevel(field: "supplier_name" | "warehouse_name", value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  function updateRow<K extends keyof AssistantStockInDraftForm["rows"][number]>(
    index: number,
    field: K,
    value: AssistantStockInDraftForm["rows"][number][K]
  ) {
    setForm((current) => ({
      ...current,
      rows: current.rows.map((row, rowIndex) => (rowIndex === index ? { ...row, [field]: value } : row)),
    }));
  }

  async function saveDraft() {
    if (controlsDisabled) return;
    setSaving(true);
    try {
      const updated = await updateAssistantDraft(
        draft.draft_id,
        buildStockInDraftUpdatePayload(draft, form)
      );
      setDraft(updated);
      setForm(buildStockInDraftFormState(updated));
      toast.success(updated.validation_errors.length > 0 ? "草稿已保存，请继续修正" : "草稿已更新");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "AI 草稿保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function confirmDraft() {
    if (confirmDisabled) return;
    setConfirming(true);
    try {
      let draftToConfirm = draft;
      if (isDirty) {
        const updated = await updateAssistantDraft(
          draft.draft_id,
          buildStockInDraftUpdatePayload(draft, form)
        );
        setDraft(updated);
        setForm(buildStockInDraftFormState(updated));
        draftToConfirm = updated;
        if (updated.validation_errors.length > 0) {
          toast.error("请先修正草稿中的问题");
          return;
        }
      }
      const result = await confirmAssistantDraft({ draftId: draftToConfirm.draft_id, version: draftToConfirm.version });
      if (result.draft) {
        setDraft(result.draft);
        setForm(buildStockInDraftFormState(result.draft));
      }
      onConfirmed(result);
      toast.success("已按草稿创建入库单");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "AI 草稿确认失败");
    } finally {
      setConfirming(false);
    }
  }

  async function cancelDraft() {
    if (controlsDisabled) return;
    setCancelling(true);
    try {
      const updated = await cancelAssistantDraft({ draftId: draft.draft_id, version: draft.version });
      setDraft(updated);
      setForm(buildStockInDraftFormState(updated));
      toast.success("AI 草稿已取消");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "AI 草稿取消失败");
    } finally {
      setCancelling(false);
    }
  }

  return (
    <div className="mt-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-[13px] font-semibold text-[var(--color-ink)]">入库确认</div>
      </div>

      <div className="grid gap-2 xl:grid-cols-2">
        <div className="grid min-w-0 gap-1 text-[12px] text-[var(--color-ink-muted)]">
          供应商
          <PortalDropdown
            value={form.supplier_name}
            onChange={(value) => updateTopLevel("supplier_name", value)}
            options={supplierOptions}
            disabled={controlsDisabled}
            loading={stockInMeta.isLoading}
            placeholder="选择供应商"
            className="h-9 w-full min-w-0 rounded-md border border-[var(--color-hairline)] bg-white px-2 text-[13px] text-[var(--color-ink)] outline-none focus:border-[var(--color-brand)]"
            picker={{
              title: "选择供应商",
              searchPlaceholder: "搜索供应商",
              emptyText: "暂无可选供应商",
              loadingText: "供应商加载中...",
              columns: [
                {
                  key: "supplier",
                  header: "供应商",
                  render: (option) => (
                    <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                  ),
                },
              ],
            }}
          />
        </div>
        <div className="grid min-w-0 gap-1 text-[12px] text-[var(--color-ink-muted)]">
          仓库
          <PortalDropdown
            value={form.warehouse_name}
            onChange={(value) => updateTopLevel("warehouse_name", value)}
            options={warehouseOptions}
            disabled={controlsDisabled}
            loading={stockInMeta.isLoading}
            placeholder="选择仓库"
            className="h-9 w-full min-w-0 rounded-md border border-[var(--color-hairline)] bg-white px-2 text-[13px] text-[var(--color-ink)] outline-none focus:border-[var(--color-brand)]"
            picker={{
              title: "选择仓库",
              searchPlaceholder: "搜索仓库",
              emptyText: "暂无可选仓库",
              loadingText: "仓库加载中...",
              columns: [
                {
                  key: "warehouse",
                  header: "仓库名称",
                  render: (option) => (
                    <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                  ),
                },
              ],
            }}
          />
        </div>
      </div>

      {topLevelErrors.length > 0 ? (
        <div className="space-y-1 text-[12px] text-[var(--color-danger)]">
          {topLevelErrors.map((error, index) => (
            <div key={`${error}-${index}`}>{error}</div>
          ))}
        </div>
      ) : null}

      {visibleRowIndexes.length > 0 ? (
        <div className="text-[12px] text-[var(--color-ink-muted)]">
          共 {form.rows.length} 辆{rowErrorIndexes.size > 0 ? `，${rowErrorIndexes.size} 辆待补` : "，可确认"}
        </div>
      ) : null}

      {visibleRowIndexes.length > 0 ? (
        <div className="max-h-[420px] overflow-auto border-y border-[var(--color-hairline)]">
          <div className="grid min-w-[760px] grid-cols-[44px_minmax(220px,1.4fr)_minmax(190px,1fr)_minmax(120px,0.7fr)_96px] gap-2 border-b border-[var(--color-hairline)] bg-white px-3 py-2 text-[12px] text-[var(--color-ink-muted)]">
            <div>序号</div>
            <div>车型 / 颜色</div>
            <div>车架号</div>
            <div>进价</div>
            <div>状态</div>
          </div>
          {visibleRowIndexes.map((rowIndex) => {
            const row = form.rows[rowIndex];
            const rowErrors = stockInDraftValidationErrorsForRow(draft, rowIndex);
            return (
              <StockInDraftReviewRow
                key={`${row.frame_number || rowIndex}`}
                row={row}
                rowIndex={rowIndex}
                errors={rowErrors}
                controlsDisabled={controlsDisabled}
                onChange={updateRow}
              />
            );
          })}
        </div>
      ) : (
        <div className="border-y border-dashed border-[var(--color-hairline)] px-3 py-4 text-[12px] text-[var(--color-ink-muted)]">
          暂无车辆。
        </div>
      )}

      {hiddenRowCount > 0 ? (
        <button
          type="button"
          onClick={() => setShowAllRows(true)}
          className="text-[12px] text-[var(--color-brand)]"
        >
          显示其余 {hiddenRowCount} 辆
        </button>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={controlsDisabled} onClick={() => void cancelDraft()} className="btn-secondary h-8 px-3 text-[12px]">
          {cancelling ? <Loader2 size={14} className="animate-spin" /> : <X size={14} />}
          取消
        </button>
        {isDirty ? (
          <button type="button" disabled={controlsDisabled} onClick={() => void saveDraft()} className="btn-secondary h-8 px-3 text-[12px]">
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
            保存草稿
          </button>
        ) : null}
        <button type="button" disabled={confirmDisabled} onClick={() => void confirmDraft()} className="btn-primary h-8 px-3 text-[12px]">
          {confirming ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
          {confirmButtonText}
        </button>
      </div>
    </div>
  );
}

function StockInDraftReviewRow({
  row,
  rowIndex,
  errors,
  controlsDisabled,
  onChange,
}: {
  row: AssistantStockInDraftForm["rows"][number];
  rowIndex: number;
  errors: Array<{ field: string; message: string }>;
  controlsDisabled: boolean;
  onChange: <K extends keyof AssistantStockInDraftForm["rows"][number]>(
    index: number,
    field: K,
    value: AssistantStockInDraftForm["rows"][number][K]
  ) => void;
}) {
  const issueLabels = draftIssueLabels(errors);
  const matchedLabel = [row.matched_model_name, row.matched_color].filter(Boolean).join(" / ");
  const ocrLabel = [row.ocr_model_name, row.ocr_color].filter(Boolean).join(" / ");
  const displayLabel = matchedLabel || ocrLabel || "车型待确认";
  const hasSkuMatch = Boolean(row.sku_id);
  const hasIssue = errors.length > 0;
  const candidateOptions = row.candidates.map((candidate) => ({
    value: candidate.vehicle_id,
    label: [
      `${candidate.brand} ${candidate.model_name}`,
      candidate.colors.filter(Boolean).join(" / "),
    ].filter(Boolean).join(" · "),
    searchText: `${candidate.brand} ${candidate.model_name} ${candidate.colors.join(" ")}`,
  }));
  return (
    <div className="border-b border-[var(--color-hairline)] last:border-b-0">
      <div className="grid min-w-[760px] grid-cols-[44px_minmax(220px,1.4fr)_minmax(190px,1fr)_minmax(120px,0.7fr)_96px] items-center gap-2 px-3 py-2">
        <div className="text-[12px] font-medium text-[var(--color-ink)]">{rowIndex + 1}</div>
        <div className="min-w-0">
          <div className="truncate text-[13px] text-[var(--color-ink)]">{displayLabel}</div>
          {hasIssue ? (
            <div className="mt-0.5 truncate text-[12px] text-[var(--color-danger)]">
              {issueLabels.join("、")}
            </div>
          ) : null}
        </div>
        <DraftInput value={row.frame_number} disabled={controlsDisabled} monospace onChange={(value) => onChange(rowIndex, "frame_number", value)} />
        {hasSkuMatch ? (
          <DraftInput value={row.unit_cost} disabled={controlsDisabled} inputMode="decimal" onChange={(value) => onChange(rowIndex, "unit_cost", value)} />
        ) : (
          <span className="text-[12px] text-[var(--color-ink-muted)]">-</span>
        )}
        <div className={cn("text-[12px]", hasIssue ? "text-[var(--color-danger)]" : "text-[var(--color-ink-muted)]")}>
          {hasIssue ? "待补" : "正常"}
        </div>
      </div>

      {hasIssue ? (
        <div className="min-w-[760px] border-t border-[var(--color-hairline)] bg-[var(--color-surface-muted)] px-3 py-3">
          <div>
            {row.status === "color_not_found" ? (
              <div className="grid gap-2 md:grid-cols-[minmax(180px,1fr)_auto] md:items-end">
                <DraftField label="颜色">
                  <DraftInput value={row.corrected_color} disabled={controlsDisabled} onChange={(value) => onChange(rowIndex, "corrected_color", value)} />
                </DraftField>
                <label className="inline-flex h-8 items-center gap-2 text-[12px] text-[var(--color-ink)]">
                  <input
                    type="checkbox"
                    checked={row.add_missing_color}
                    disabled={controlsDisabled}
                    onChange={(event) => onChange(rowIndex, "add_missing_color", event.target.checked)}
                  />
                  确认时新增这个颜色
                </label>
              </div>
            ) : null}

            {row.status === "vehicle_ambiguous" && candidateOptions.length > 0 ? (
              <div className="mt-3 grid gap-1 text-[12px] text-[var(--color-ink-muted)]">
                选择车型
                <PortalDropdown
                  value={row.selected_vehicle_id}
                  onChange={(value) => onChange(rowIndex, "selected_vehicle_id", value)}
                  options={candidateOptions}
                  disabled={controlsDisabled}
                  placeholder="选择系统车型"
                  className="h-9 rounded-md border border-[var(--color-hairline)] bg-white px-2 text-[13px] text-[var(--color-ink)] outline-none focus:border-[var(--color-brand)]"
                  picker={{
                    title: "选择系统车型",
                    searchPlaceholder: "搜索车型",
                    emptyText: "暂无候选车型",
                    columns: [
                      {
                        key: "vehicle",
                        header: "车型",
                        render: (option) => (
                          <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                        ),
                      },
                    ],
                  }}
                />
              </div>
            ) : null}

            {row.status === "vehicle_not_found" ? (
              <div className="mt-3 text-[12px] text-[var(--color-ink-muted)]">
                系统中没有这个车型，请先在商品资料维护车型后再入库。
              </div>
            ) : null}

            {row.status === "duplicate_frame" ? (
              <div className="mt-3 text-[12px] text-[var(--color-danger)]">
                车架号已存在，不能重复入库。
              </div>
            ) : null}

            {row.status === "invalid_frame" || row.status === "extraction_failed" ? (
              <div className="mt-3 text-[12px] text-[var(--color-ink-muted)]">
                请根据图片手动修正车架号。
              </div>
            ) : null}

            {errors.length > 0 ? (
              <div className="mt-3 text-[12px] text-[var(--color-danger)]">
                {errors.map((error) => error.message).join("；")}
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function DraftField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="grid gap-1 text-[12px] text-[var(--color-ink-muted)]">
      {label}
      {children}
    </label>
  );
}

function draftIssueLabels(errors: Array<{ field: string; message: string }>) {
  const labels = new Set<string>();
  for (const error of errors) {
    if (error.field === "unit_cost") {
      labels.add("请填进价");
    } else if (error.field === "frame_number") {
      labels.add("检查车架号");
    } else if (error.field === "rows") {
      labels.add(error.message || "待补信息");
    } else {
      labels.add(error.message);
    }
  }
  return Array.from(labels);
}

function buildNameOptions(
  names: string[] | undefined,
  currentValue: string,
  currentLabel: string
): PortalDropdownOption[] {
  const normalizedCurrent = currentValue.trim();
  const seen = new Set<string>();
  const options: PortalDropdownOption[] = [];
  for (const name of names ?? []) {
    const normalizedName = name.trim();
    if (!normalizedName || seen.has(normalizedName)) continue;
    seen.add(normalizedName);
    options.push({ value: normalizedName, label: normalizedName });
  }
  if (normalizedCurrent && !seen.has(normalizedCurrent)) {
    options.push({
      value: normalizedCurrent,
      label: `${normalizedCurrent}（${currentLabel}）`,
    });
  }
  return options;
}

function DraftInput({
  value,
  disabled,
  monospace = false,
  inputMode,
  onChange,
}: {
  value: string;
  disabled: boolean;
  monospace?: boolean;
  inputMode?: "decimal";
  onChange: (value: string) => void;
}) {
  return (
    <input
      value={value}
      inputMode={inputMode}
      onChange={(event) => onChange(event.target.value)}
      disabled={disabled}
      className={cn(
        "h-8 w-full min-w-24 rounded-md border border-[var(--color-hairline)] px-2 text-[12px] text-[var(--color-ink)] outline-none focus:border-[var(--color-brand)] disabled:bg-[var(--color-surface-muted)]",
        monospace && "font-mono"
      )}
    />
  );
}

function DraftOrderResultPanel({
  draftOrder,
  actionDisabled,
  confirmingStockOutOrderId,
  onConfirmStockOutDraft,
}: {
  draftOrder: AssistantDraftOrder;
  actionDisabled: boolean;
  confirmingStockOutOrderId: string | null;
  onConfirmStockOutDraft: (orderId: string, orderNo: string | null) => void;
}) {
  const isStockOutDraft = draftOrder.draft_type === "stock_out";
  const isConfirming = confirmingStockOutOrderId === draftOrder.order_id;
  const canConfirm = isStockOutDraft && draftOrder.confirmable;

  return (
    <div className="mt-3 border-t border-[var(--color-hairline)] pt-3">
      <div className="flex flex-wrap items-center gap-2 text-[12px] text-[var(--color-ink-muted)]">
        <span className="rounded-full bg-[var(--color-surface-muted)] px-2 py-1 font-medium text-[var(--color-ink)]">
          {draftOrder.operation === "created" ? "草稿已创建" : "草稿已更新"}
        </span>
        <span>单号 {draftOrder.order_no}</span>
        {draftOrder.business_type ? <span>类型 {draftOrder.business_type}</span> : null}
        <span>数量 {draftOrder.total_quantity}</span>
        <span>金额 {draftOrder.total_amount}</span>
      </div>

      <div className="mt-3 grid gap-1 text-[12px] text-[var(--color-ink-muted)] sm:grid-cols-2">
        <div>客户：{draftOrder.customer_name || "未填写"}</div>
        <div>仓库：{draftOrder.warehouse_name || "未填写"}</div>
      </div>

      {draftOrder.items.length > 0 ? (
        <div className="mt-3 max-h-72 overflow-auto rounded-lg border border-[var(--color-hairline)]">
          <table className="min-w-[620px] text-left text-[12px]">
            <thead className="sticky top-0 bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]">
              <tr>
                <th className="px-3 py-2 font-medium">车型</th>
                <th className="px-3 py-2 font-medium">颜色</th>
                <th className="px-3 py-2 font-medium">数量</th>
                <th className="px-3 py-2 font-medium">售价</th>
                <th className="px-3 py-2 font-medium">车架号</th>
                <th className="px-3 py-2 font-medium">小计</th>
              </tr>
            </thead>
            <tbody>
              {draftOrder.items.map((item, index) => (
                <tr key={item.id ?? `${item.vehicle_name}-${index}`} className="border-t border-[var(--color-hairline)]">
                  <td className="px-3 py-2">{[item.brand, item.vehicle_name].filter(Boolean).join(" ")}</td>
                  <td className="px-3 py-2">{item.color || "-"}</td>
                  <td className="px-3 py-2">{item.quantity}</td>
                  <td className="px-3 py-2">{item.unit_price || "-"}</td>
                  <td className="px-3 py-2 font-mono">
                    {item.frame_numbers.length > 0 ? item.frame_numbers.join("、") : "-"}
                  </td>
                  <td className="px-3 py-2">{item.line_total || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <div className="mt-3 flex flex-wrap gap-2">
        {canConfirm ? (
          <button
            type="button"
            disabled={actionDisabled || isConfirming}
            onClick={() => onConfirmStockOutDraft(draftOrder.order_id, draftOrder.order_no)}
            className="btn-primary h-8 px-3 text-[12px]"
          >
            {isConfirming ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
            确认出库
          </button>
        ) : null}
        <Link href={draftOrder.edit_path} className="btn-secondary h-8 px-3 text-[12px]">
          <ExternalLink size={14} />
          编辑草稿
        </Link>
      </div>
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
  onStop,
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
  onStop: () => void;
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
              onClick={pending ? onStop : onSubmit}
              className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--color-ink)] text-white shadow-[0_10px_24px_rgb(15_23_42_/_0.20)] transition hover:scale-[1.03]"
              aria-label={pending ? "停止生成" : "发送"}
              title={pending ? "停止生成" : "发送"}
            >
              {pending ? (
                <Square size={13} fill="currentColor" strokeWidth={0} />
              ) : (
                <ArrowUp size={21} strokeWidth={2.4} />
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
