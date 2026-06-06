"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  StockOutOrderDialog,
  type DialogPayload,
  type StockOutMeta,
  type StockOutOrderDetail,
  useConfirmExistingStockOutOrder,
  useConfirmNewStockOutOrder,
  useCreateStockOutDraft,
  useStockOutOrder,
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
  const router = useRouter();
  const searchParams = useSearchParams();
  const orderIdFromUrl = searchParams.get("order_id");
  const seededOrderIdRef = useRef<string | null>(null);
  const [businessType, setBusinessType] = useState<SalesBusinessType>(initialBusinessType);
  const customerLabel = getCounterpartyLabelForBusiness(businessType);
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<StockOutOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = useStockOutMeta(businessType);
  const { data: loadedOrder, isFetching: loadingLinkedOrder } = useStockOutOrder(orderIdFromUrl);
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
    loadingLinkedOrder ||
    createDraftMutation.isPending ||
    updateDraftMutation.isPending ||
    confirmNewMutation.isPending ||
    confirmExistingMutation.isPending;

  useEffect(() => {
    if (!orderIdFromUrl) {
      seededOrderIdRef.current = null;
      return;
    }
    if (!loadedOrder || seededOrderIdRef.current === loadedOrder.id) return;
    seededOrderIdRef.current = loadedOrder.id;
    setBusinessType(loadedOrder.outbound_type === "批发" ? "批发" : "零售");
    setDialogSeed(loadedOrder);
    setFormState({ mode: "edit", orderId: loadedOrder.id });
    setFormRevision((current) => current + 1);
  }, [orderIdFromUrl, loadedOrder]);

  function resetForm() {
    if (orderIdFromUrl) {
      seededOrderIdRef.current = orderIdFromUrl;
      router.replace(businessType === "批发" ? "/wholesale-out" : "/stock-out", { scroll: false });
    } else {
      seededOrderIdRef.current = null;
    }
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
