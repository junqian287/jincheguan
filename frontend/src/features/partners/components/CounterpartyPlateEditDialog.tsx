"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { fetchCounterparties, updateCounterparty } from "@/features/partners/api/counterparties";
import type { CounterpartyPayload } from "@/features/partners/types/counterparty";
import { safeExternalHref } from "@/shared/lib/safe-url";
import { uploadAttachment } from "@/shared/storage/api/upload";

export function CounterpartyPlateEditDialog({
  open,
  customerName,
  onClose,
  onSaved,
}: {
  open: boolean;
  customerName: string;
  onClose: () => void;
  onSaved?: () => void;
}) {
  const queryClient = useQueryClient();
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["counterparty-plate-lookup", customerName],
    queryFn: () => fetchCounterparties({ search: customerName, limit: 20 }),
    enabled: open && Boolean(customerName.trim()),
  });

  const match = data?.items.find(
    (row) => row.name.trim() === customerName.trim() || row.name === customerName
  );

  const [form, setForm] = useState<Partial<CounterpartyPayload>>({});
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !match) return;
    setForm({
      subject_type: match.subject_type,
      name: match.name,
      roles: match.roles,
      contact_name: match.contact_name ?? undefined,
      phone: match.phone ?? undefined,
      address: match.address ?? undefined,
      id_card_number: match.id_card_number ?? undefined,
      id_card_front_key: match.id_card_front_key ?? undefined,
      id_card_front_url: match.id_card_front_url ?? undefined,
      id_card_back_key: match.id_card_back_key ?? undefined,
      id_card_back_url: match.id_card_back_url ?? undefined,
      remark: match.remark ?? undefined,
      status: match.status,
    });
    setFormError(null);
  }, [open, match]);

  async function handleSave() {
    if (!match) return;
    setSaving(true);
    setFormError(null);
    try {
      const payload: Partial<CounterpartyPayload> = {
        phone: form.phone?.trim() || undefined,
        address: form.address?.trim() || undefined,
        id_card_number: form.id_card_number?.trim() || undefined,
        id_card_front_key: form.id_card_front_key,
        id_card_front_url: form.id_card_front_url,
        id_card_back_key: form.id_card_back_key,
        id_card_back_url: form.id_card_back_url,
      };
      await updateCounterparty(match.id, payload);
      await queryClient.invalidateQueries({ queryKey: ["counterparties"] });
      onSaved?.();
      onClose();
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  const idCardFrontHref = safeExternalHref(form.id_card_front_url);
  const idCardBackHref = safeExternalHref(form.id_card_back_url);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div
        className="flex max-h-[90vh] w-full max-w-lg flex-col overflow-hidden card-editorial animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-center justify-between px-6 py-4"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <h3 className="text-[17px] font-medium">完善客户上牌资料</h3>
          <button type="button" onClick={onClose} className="btn-ghost h-8 w-8 p-0 rounded-full" aria-label="关闭">
            <X size={16} />
          </button>
        </div>
        <div className="space-y-4 overflow-auto px-6 py-5 text-[13px]">
          {isLoading ? (
            <div className="flex items-center justify-center py-10" style={{ color: "var(--color-ink-muted)" }}>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              加载中…
            </div>
          ) : isError ? (
            <p style={{ color: "var(--color-danger)" }}>{error instanceof Error ? error.message : "加载失败"}</p>
          ) : !match ? (
            <p style={{ color: "var(--color-ink-muted)" }}>未找到与「{customerName}」完全一致的往来对象，请先在往来对象中建立客户。</p>
          ) : (
            <>
              <Field label="身份证号">
                <input
                  className="input-ink"
                  value={form.id_card_number ?? ""}
                  onChange={(e) => setForm((prev) => ({ ...prev, id_card_number: e.target.value }))}
                  placeholder="18 位身份证号码"
                />
              </Field>
              <Field label="电话">
                <input
                  className="input-ink font-mono"
                  value={form.phone ?? ""}
                  onChange={(e) => setForm((prev) => ({ ...prev, phone: e.target.value }))}
                />
              </Field>
              <Field label="住址">
                <input
                  className="input-ink"
                  value={form.address ?? ""}
                  onChange={(e) => setForm((prev) => ({ ...prev, address: e.target.value }))}
                />
              </Field>
              <Field label="身份证正面">
                <div className="flex flex-wrap items-center gap-2">
                  {idCardFrontHref ? (
                    <a
                      href={idCardFrontHref}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[12px] underline"
                      style={{ color: "var(--color-ink-muted)" }}
                    >
                      查看已上传
                    </a>
                  ) : null}
                  <label className="btn-outline cursor-pointer text-[12px]">
                    上传
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      className="hidden"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        if (!file) return;
                        try {
                          const r = await uploadAttachment(file, "counterparty_attachment");
                          setForm((prev) => ({
                            ...prev,
                            id_card_front_key: r.object_key,
                            id_card_front_url: r.access_url,
                          }));
                        } catch (err) {
                          setFormError(err instanceof Error ? err.message : "上传失败");
                        }
                        e.target.value = "";
                      }}
                    />
                  </label>
                </div>
              </Field>
              <Field label="身份证反面">
                <div className="flex flex-wrap items-center gap-2">
                  {idCardBackHref ? (
                    <a
                      href={idCardBackHref}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[12px] underline"
                      style={{ color: "var(--color-ink-muted)" }}
                    >
                      查看已上传
                    </a>
                  ) : null}
                  <label className="btn-outline cursor-pointer text-[12px]">
                    上传
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      className="hidden"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        if (!file) return;
                        try {
                          const r = await uploadAttachment(file, "counterparty_attachment");
                          setForm((prev) => ({
                            ...prev,
                            id_card_back_key: r.object_key,
                            id_card_back_url: r.access_url,
                          }));
                        } catch (err) {
                          setFormError(err instanceof Error ? err.message : "上传失败");
                        }
                        e.target.value = "";
                      }}
                    />
                  </label>
                </div>
              </Field>
            </>
          )}
          {formError ? (
            <p className="text-[12px]" style={{ color: "var(--color-danger)" }}>
              {formError}
            </p>
          ) : null}
        </div>
        <div className="flex justify-end gap-2 px-6 py-4" style={{ borderTop: "1px solid var(--color-hairline)" }}>
          <button type="button" onClick={onClose} className="btn-outline">
            关闭
          </button>
          <button type="button" onClick={() => void handleSave()} disabled={!match || saving} className="btn-ink">
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            保存
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}
