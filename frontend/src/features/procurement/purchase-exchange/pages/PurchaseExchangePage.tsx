"use client";

import { useState } from "react";
import {
  PurchaseExchangeOrderDialog,
  type PurchaseExchangeDialogPayload,
} from "@/features/procurement/purchase-exchange/components";
import {
  useConfirmExistingPurchaseExchangeOrder,
  useConfirmNewPurchaseExchangeOrder,
  useCreatePurchaseExchangeDraft,
  usePurchaseExchangeMeta,
  useUpdatePurchaseExchangeDraft,
} from "@/features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders";
import type { PurchaseExchangeOrderDetail } from "@/features/procurement/purchase-exchange/types/purchase-exchange";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export default function PurchaseExchangePage() {
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<PurchaseExchangeOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = usePurchaseExchangeMeta();
  const createDraftMutation = useCreatePurchaseExchangeDraft();
  const updateDraftMutation = useUpdatePurchaseExchangeDraft();
  const confirmNewMutation = useConfirmNewPurchaseExchangeOrder();
  const confirmExistingMutation = useConfirmExistingPurchaseExchangeOrder();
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

  async function handleSaveDraft(payload: PurchaseExchangeDialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      setDialogSeed(detail);
      return;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setFormState({ mode: "edit", orderId: detail.id });
  }

  async function handleConfirm(payload: PurchaseExchangeDialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      await confirmExistingMutation.mutateAsync({ id: formState.orderId, payload });
      resetForm();
      return;
    }
    await confirmNewMutation.mutateAsync(payload);
    resetForm();
  }

  return (
    <OrderFormPage>
      <PurchaseExchangeOrderDialog
        key={formRevision}
        open
        mode={formState.mode}
        order={formState.mode === "edit" ? dialogSeed : null}
        meta={meta}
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
