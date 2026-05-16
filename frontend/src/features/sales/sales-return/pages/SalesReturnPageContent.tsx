"use client";

import { useState } from "react";
import { SalesReturnOrderDialog, type SalesReturnDialogPayload } from "@/features/sales/sales-return/components";
import {
  useConfirmExistingSalesReturnOrder,
  useConfirmNewSalesReturnOrder,
  useCreateSalesReturnDraft,
  useSalesReturnMeta,
  useUpdateSalesReturnDraft,
} from "@/features/sales/sales-return/hooks/useSalesReturnOrders";
import type { SalesReturnOrderDetail } from "@/features/sales/sales-return/types/sales-return";
import {
  getCounterpartyLabelForBusiness,
  getModuleLabelForBusiness,
  type SalesBusinessType,
} from "@/features/sales/lib/business";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export function SalesReturnPageContent({
  businessType: initialBusinessType = "零售",
}: {
  businessType?: SalesBusinessType;
  exportPrefix?: string;
}) {
  const [businessType, setBusinessType] = useState<SalesBusinessType>(initialBusinessType);
  const moduleLabel = getModuleLabelForBusiness(businessType);
  const customerLabel = getCounterpartyLabelForBusiness(businessType);
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<SalesReturnOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = useSalesReturnMeta(businessType);
  const createDraftMutation = useCreateSalesReturnDraft();
  const confirmNewMutation = useConfirmNewSalesReturnOrder();
  const updateDraftMutation = useUpdateSalesReturnDraft();
  const confirmExistingMutation = useConfirmExistingSalesReturnOrder();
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

  function handleBusinessTypeChange(nextBusinessType: SalesBusinessType) {
    if (nextBusinessType === businessType) return;
    setBusinessType(nextBusinessType);
    resetForm();
  }

  async function handleSaveDraft(payload: SalesReturnDialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      setDialogSeed(detail);
      return;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setFormState({ mode: "edit", orderId: detail.id });
  }

  async function handleConfirm(payload: SalesReturnDialogPayload) {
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
      <SalesReturnOrderDialog
        key={`${businessType}-${formRevision}`}
        open
        mode={formState.mode}
        order={formState.mode === "edit" ? dialogSeed : null}
        meta={meta}
        businessType={businessType}
        moduleLabel={moduleLabel}
        customerLabel={customerLabel}
        busy={dialogBusy}
        presentation="page"
        onBusinessTypeChange={handleBusinessTypeChange}
        onReset={resetForm}
        onClose={resetForm}
        onSaveDraft={handleSaveDraft}
        onConfirm={handleConfirm}
      />
    </OrderFormPage>
  );
}
