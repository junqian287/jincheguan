"use client";

import { useMemo, useState } from "react";
import {
  StockInOrderDialog,
  type DialogPayload,
  type StockInMeta,
  type StockInOrderDetail,
  useConfirmExistingStockInOrder,
  useConfirmNewStockInOrder,
  useCreateStockInDraft,
  useStockInMeta,
  useUpdateStockInDraft,
} from "@/features/procurement/stock-in";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export default function StockInPage() {
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<StockInOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = useStockInMeta();
  const createDraftMutation = useCreateStockInDraft();
  const updateDraftMutation = useUpdateStockInDraft();
  const confirmNewMutation = useConfirmNewStockInOrder();
  const confirmExistingMutation = useConfirmExistingStockInOrder();

  const dialogMeta = useMemo(
    (): StockInMeta => ({
      suppliers: meta?.suppliers ?? [],
      handlers: meta?.handlers ?? [],
      warehouses: meta?.warehouses ?? [],
      product_options: meta?.product_options ?? [],
    }),
    [meta]
  );
  const dialogBusy =
    createDraftMutation.isPending ||
    updateDraftMutation.isPending ||
    confirmNewMutation.isPending ||
    confirmExistingMutation.isPending;

  function resetForm() {
    setDialogSeed(null);
    setFormState({ mode: "create", orderId: null });
    setFormRevision((current) => current + 1);
  }

  async function handleSaveDraft(payload: DialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      setDialogSeed(detail);
      return detail;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setFormState({ mode: "edit", orderId: detail.id });
    return detail;
  }

  async function handleConfirm(payload: DialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await confirmExistingMutation.mutateAsync({ id: formState.orderId, payload });
      resetForm();
      return detail;
    }
    const detail = await confirmNewMutation.mutateAsync(payload);
    resetForm();
    return detail;
  }

  return (
    <OrderFormPage>
      <StockInOrderDialog
        key={formRevision}
        open
        mode={formState.mode}
        order={formState.mode === "edit" ? dialogSeed : null}
        meta={dialogMeta}
        busy={dialogBusy}
        presentation="page"
        onReset={resetForm}
        onClose={resetForm}
        onSaveDraft={handleSaveDraft}
        onConfirm={handleConfirm}
      />
    </OrderFormPage>
  );
}
