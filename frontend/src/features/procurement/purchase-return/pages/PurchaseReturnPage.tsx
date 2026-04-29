"use client";

import { useState } from "react";
import { PurchaseReturnOrderDialog, type PurchaseReturnDialogPayload } from "@/features/procurement/purchase-return/components";
import {
  useConfirmExistingPurchaseReturnOrder,
  useConfirmNewPurchaseReturnOrder,
  useCreatePurchaseReturnDraft,
  usePurchaseReturnMeta,
  useUpdatePurchaseReturnDraft,
} from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import type { PurchaseReturnOrderDetail } from "@/features/procurement/purchase-return/types/purchase-return";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export default function PurchaseReturnPage() {
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<PurchaseReturnOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = usePurchaseReturnMeta();
  const createDraftMutation = useCreatePurchaseReturnDraft();
  const confirmNewMutation = useConfirmNewPurchaseReturnOrder();
  const updateDraftMutation = useUpdatePurchaseReturnDraft();
  const confirmExistingMutation = useConfirmExistingPurchaseReturnOrder();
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

  async function handleSaveDraft(payload: PurchaseReturnDialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      setDialogSeed(detail);
      return;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setFormState({ mode: "edit", orderId: detail.id });
  }

  async function handleConfirm(payload: PurchaseReturnDialogPayload) {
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
      <PurchaseReturnOrderDialog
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
