"use client";

import { useMemo, useState } from "react";
import { PurchaseOrderDialog, type PurchaseOrderDialogPayload } from "@/features/procurement/purchase-order/components";
import {
  useConfirmExistingPurchaseOrder,
  useConfirmNewPurchaseOrder,
  useCreatePurchaseOrderDraft,
  usePurchaseOrderMeta,
  useUpdatePurchaseOrderDraft,
} from "@/features/procurement/purchase-order/hooks/usePurchaseOrders";
import type {
  PurchaseOrderDetail,
  PurchaseOrderMeta,
} from "@/features/procurement/purchase-order/types/purchase-order";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export default function PurchaseOrderPage() {
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<PurchaseOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = usePurchaseOrderMeta();
  const createDraftMutation = useCreatePurchaseOrderDraft();
  const confirmNewMutation = useConfirmNewPurchaseOrder();
  const updateDraftMutation = useUpdatePurchaseOrderDraft();
  const confirmExistingMutation = useConfirmExistingPurchaseOrder();

  const dialogMeta = useMemo(
    (): PurchaseOrderMeta => ({
      suppliers: meta?.suppliers ?? [],
      handlers: meta?.handlers ?? [],
      product_options: meta?.product_options ?? [],
    }),
    [meta]
  );
  const dialogBusy =
    createDraftMutation.isPending ||
    confirmNewMutation.isPending ||
    updateDraftMutation.isPending ||
    confirmExistingMutation.isPending;

  function resetForm() {
    setDialogSeed(null);
    setFormState({ mode: "create", orderId: null });
    setFormRevision((current) => current + 1);
  }

  async function handleSaveDraft(payload: PurchaseOrderDialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      setDialogSeed(detail);
      return;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setFormState({ mode: "edit", orderId: detail.id });
  }

  async function handleConfirm(payload: PurchaseOrderDialogPayload) {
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
      <PurchaseOrderDialog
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
