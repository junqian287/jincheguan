import { buildApiUrl, buildAuthHeaders } from "@/shared/lib/api/client";
import type {
  AssistantDraftActionResponse,
  AssistantDraftUpdatePayload,
  AssistantEditableDraft,
  AssistantKnowledgeArticle,
  AssistantKnowledgeListResponse,
  AssistantKnowledgeUpsertPayload,
  AssistantMainMessageResponse,
  AssistantPageContext,
  AssistantReplayListResponse,
  AssistantStockInPrepareResponse,
} from "@/features/assistant/types/assistant";

const BASE = "/api/v1/assistant";

export async function prepareAssistantStockInFromImages(input: {
  files: File[];
  message?: string;
  supplier_name?: string;
  warehouse_name?: string;
}): Promise<AssistantStockInPrepareResponse> {
  const formData = new FormData();
  input.files.forEach((file) => formData.append("files", file));
  if (input.message?.trim()) formData.append("message", input.message.trim());
  if (input.supplier_name?.trim()) formData.append("supplier_name", input.supplier_name.trim());
  if (input.warehouse_name?.trim()) formData.append("warehouse_name", input.warehouse_name.trim());

  const res = await fetch(buildApiUrl(`${BASE}/stock-in/prepare`), {
    method: "POST",
    body: formData,
    credentials: "include",
    headers: buildAuthHeaders(),
  });

  if (!res.ok) {
    let detail = "AI 助手处理失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as AssistantStockInPrepareResponse;
}

export async function dispatchAssistantMessage(input: {
  files: File[];
  message?: string;
  supplier_name?: string;
  warehouse_name?: string;
  conversation_id?: string;
  context?: AssistantPageContext;
  signal?: AbortSignal;
}): Promise<AssistantMainMessageResponse> {
  const formData = new FormData();
  input.files.forEach((file) => formData.append("files", file));
  if (input.message?.trim()) formData.append("message", input.message.trim());
  if (input.supplier_name?.trim()) formData.append("supplier_name", input.supplier_name.trim());
  if (input.warehouse_name?.trim()) formData.append("warehouse_name", input.warehouse_name.trim());
  if (input.conversation_id?.trim()) formData.append("conversation_id", input.conversation_id.trim());
  if (input.context) formData.append("context", JSON.stringify(input.context));

  const res = await fetch(buildApiUrl(`${BASE}/messages`), {
    method: "POST",
    body: formData,
    credentials: "include",
    headers: buildAuthHeaders(),
    signal: input.signal,
  });

  if (!res.ok) {
    let detail = "AI 助手处理失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as AssistantMainMessageResponse;
}

export async function updateAssistantDraft(
  draftId: string,
  payload: AssistantDraftUpdatePayload
): Promise<AssistantEditableDraft> {
  const res = await fetch(buildApiUrl(`${BASE}/drafts/${encodeURIComponent(draftId)}`), {
    method: "PATCH",
    credentials: "include",
    headers: buildAuthHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    let detail = "AI 草稿保存失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as AssistantEditableDraft;
}

export async function confirmAssistantDraft(input: {
  draftId: string;
  version?: string | null;
}): Promise<AssistantDraftActionResponse> {
  const res = await fetch(buildApiUrl(`${BASE}/drafts/${encodeURIComponent(input.draftId)}/confirm`), {
    method: "POST",
    credentials: "include",
    headers: buildAuthHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ version: input.version ?? null }),
  });

  if (!res.ok) {
    let detail = "AI 草稿确认失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as AssistantDraftActionResponse;
}

export async function cancelAssistantDraft(input: {
  draftId: string;
  version?: string | null;
}): Promise<AssistantEditableDraft> {
  const res = await fetch(buildApiUrl(`${BASE}/drafts/${encodeURIComponent(input.draftId)}/cancel`), {
    method: "POST",
    credentials: "include",
    headers: buildAuthHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ version: input.version ?? null }),
  });

  if (!res.ok) {
    let detail = "AI 草稿取消失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as AssistantEditableDraft;
}

export async function listAssistantRuns(input: {
  conversation_id?: string;
  skip?: number;
  limit?: number;
} = {}): Promise<AssistantReplayListResponse> {
  const params = new URLSearchParams();
  if (input.conversation_id?.trim()) params.set("conversation_id", input.conversation_id.trim());
  if (input.skip !== undefined) params.set("skip", String(input.skip));
  if (input.limit !== undefined) params.set("limit", String(input.limit));
  const query = params.toString();
  const res = await fetch(buildApiUrl(`${BASE}/runs${query ? `?${query}` : ""}`), {
    method: "GET",
    credentials: "include",
    headers: buildAuthHeaders(),
  });

  if (!res.ok) {
    let detail = "AI 回放加载失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as AssistantReplayListResponse;
}

export async function listAssistantKnowledge(): Promise<AssistantKnowledgeListResponse> {
  const res = await fetch(buildApiUrl(`${BASE}/knowledge`), {
    method: "GET",
    credentials: "include",
    headers: buildAuthHeaders(),
  });
  if (!res.ok) {
    let detail = "AI 知识库加载失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }
  return (await res.json()) as AssistantKnowledgeListResponse;
}

export async function upsertAssistantKnowledge(
  payload: AssistantKnowledgeUpsertPayload
): Promise<AssistantKnowledgeArticle> {
  const res = await fetch(buildApiUrl(`${BASE}/knowledge`), {
    method: "POST",
    credentials: "include",
    headers: buildAuthHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = "AI 知识库保存失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }
  return (await res.json()) as AssistantKnowledgeArticle;
}

export async function deleteAssistantKnowledge(key: string): Promise<void> {
  const res = await fetch(buildApiUrl(`${BASE}/knowledge/${encodeURIComponent(key)}`), {
    method: "DELETE",
    credentials: "include",
    headers: buildAuthHeaders(),
  });
  if (!res.ok) {
    let detail = "AI 知识库删除失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // use default detail
    }
    throw new Error(detail);
  }
}
