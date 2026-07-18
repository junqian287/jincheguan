import { buildApiUrl, buildAuthHeaders } from "@/shared/lib/api/client";
import type {
  AssistantMainMessageResponse,
  AssistantPageContext,
  AssistantReplayListResponse,
} from "@/features/assistant/types/assistant";

const BASE = "/api/v1/assistant";

export async function dispatchAssistantMessage(input: {
  message: string;
  conversation_id?: string;
  context?: AssistantPageContext;
  signal?: AbortSignal;
}): Promise<AssistantMainMessageResponse> {
  const formData = new FormData();
  formData.append("message", input.message.trim());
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
    let detail = "AI助手处理失败";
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
    let detail = "AI运行记录加载失败";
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
