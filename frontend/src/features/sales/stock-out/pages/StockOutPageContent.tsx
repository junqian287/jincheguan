"use client";

import { useMemo, useState } from "react";
import {
  StockOutOrderDialog,
  type DialogPayload,
  type StockOutMeta,
  type StockOutOrderDetail,
  useConfirmExistingStockOutOrder,
  useConfirmNewStockOutOrder,
  useCreateStockOutDraft,
  useStockOutMeta,
  useUpdateStockOutDraft,
} from "@/features/sales/stock-out";
import {
  getCounterpartyLabelForBusiness,
  type SalesBusinessType,
} from "@/features/sales/lib/business";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export function StockOutPageContent({
  businessType: initialBusinessType = "零售",
}: {
  businessType?: SalesBusinessType;
}) {
  const [businessType, setBusinessType] = useState<SalesBusinessType>(initialBusinessType);
  const customerLabel = getCounterpartyLabelForBusiness(businessType);
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<StockOutOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = useStockOutMeta(businessType);
  const createDraftMutation = useCreateStockOutDraft();
  const updateDraftMutation = useUpdateStockOutDraft();
  const confirmNewMutation = useConfirmNewStockOutOrder();
  const confirmExistingMutation = useConfirmExistingStockOutOrder();

  const dialogMeta: StockOutMeta = useMemo(
    () =>
      meta ?? {
        accounts: [],
        customers: [],
        handlers: [],
        warehouses: [],
        outbound_types: [businessType],
        product_options: [],
      },
    [businessType, meta]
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

  function handleBusinessTypeChange(nextBusinessType: SalesBusinessType) {
    if (nextBusinessType === businessType) return;
    setBusinessType(nextBusinessType);
    resetForm();
  }

  async function handleSaveDraft(payload: DialogPayload) {
    if (formState.mode === "edit" && formState.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      resetForm();
      return detail;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    resetForm();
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
      <StockOutOrderDialog
        key={`${businessType}-${formRevision}`}
        open
        mode={formState.mode}
        order={formState.mode === "edit" ? dialogSeed : null}
        meta={dialogMeta}
        businessType={businessType}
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
