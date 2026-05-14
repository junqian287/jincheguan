"use client";

import { useState } from "react";
import {
  SalesExchangeOrderDialog,
  type SalesExchangeDialogPayload,
} from "@/features/sales/sales-exchange/components";
import {
  useConfirmExistingSalesExchangeOrder,
  useConfirmNewSalesExchangeOrder,
  useCreateSalesExchangeDraft,
  useSalesExchangeMeta,
  useUpdateSalesExchangeDraft,
} from "@/features/sales/sales-exchange/hooks/useSalesExchangeOrders";
import type { SalesExchangeOrderDetail } from "@/features/sales/sales-exchange/types/sales-exchange";
import {
  getCounterpartyLabelForBusiness,
  getModuleLabelForBusiness,
  type SalesBusinessType,
} from "@/features/sales/lib/business";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export function SalesExchangePageContent({
  businessType: initialBusinessType = "零售",
}: {
  businessType?: SalesBusinessType;
  exportPrefix?: string;
}) {
  const [businessType, setBusinessType] = useState<SalesBusinessType>(initialBusinessType);
  const moduleLabel = getModuleLabelForBusiness(businessType);
  const customerLabel = getCounterpartyLabelForBusiness(businessType);
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<SalesExchangeOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = useSalesExchangeMeta(businessType);
  const createDraftMutation = useCreateSalesExchangeDraft();
  const updateDraftMutation = useUpdateSalesExchangeDraft();
  const confirmNewMutation = useConfirmNewSalesExchangeOrder();
  const confirmExistingMutation = useConfirmExistingSalesExchangeOrder();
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

  async function handleSaveDraft(payload: SalesExchangeDialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      setDialogSeed(detail);
      return;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setFormState({ mode: "edit", orderId: detail.id });
  }

  async function handleConfirm(payload: SalesExchangeDialogPayload) {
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
      <SalesExchangeOrderDialog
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
