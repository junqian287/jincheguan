import { buildApiUrl, buildAuthHeaders } from "@/shared/lib/api/client";

export type AttachmentUploadPurpose =
  | "profile_avatar"
  | "financial_attachment"
  | "counterparty_attachment";

export async function uploadAttachment(
  file: File,
  purpose: AttachmentUploadPurpose
): Promise<{ object_key: string; access_url: string }> {
  const formData = new FormData();
  formData.append("purpose", purpose);
  formData.append("file", file);

  const res = await fetch(buildApiUrl("/api/v1/upload/file"), {
    method: "POST",
    body: formData,
    credentials: "include",
    headers: buildAuthHeaders(),
  });

  if (!res.ok) {
    let detail = "附件上传失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore parse failure and use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as { object_key: string; access_url: string };
}

export function uploadAvatar(file: File): Promise<{ object_key: string; access_url: string }> {
  return uploadAttachment(file, "profile_avatar");
}
