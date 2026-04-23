export type AttachmentUploadPurpose = "stock_in_attachment" | "financial_attachment";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export async function uploadAttachment(
  file: File,
  purpose: AttachmentUploadPurpose
): Promise<{ object_key: string; access_url: string }> {
  const formData = new FormData();
  formData.append("purpose", purpose);
  formData.append("file", file);

  const res = await fetch(`${API_BASE_URL}/api/v1/upload/file`, {
    method: "POST",
    body: formData,
    credentials: "include",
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
