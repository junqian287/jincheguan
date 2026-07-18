"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  StockInOrderDialog,
  type DialogPayload,
  type StockInMeta,
  type StockInOrderDetail,
  useCreateStockInDraft,
  useApproveStockInOrder,
  useConfirmExistingStockInOrder,
  useConfirmNewStockInOrder,
  useStockInOrder,
  useStockInMeta,
  useRejectStockInOrder,
  useSubmitStockInOrder,
  useUpdateStockInDraft,
} from "@/features/procurement/stock-in";
import { useAuth } from "@/shared/auth";
import { canCompanyAdminConfirmStockInDirectly } from "@/features/procurement/stock-in/lib/permissions";
import { OrderFormPage } from "@/shared/orders";

type FormState = { mode: "create" | "edit"; orderId: string | null };

export default function StockInPage() {
  const { user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const orderIdFromUrl = searchParams.get("order_id");
  const seededOrderIdRef = useRef<string | null>(null);
  const [formState, setFormState] = useState<FormState>({ mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<StockInOrderDetail | null>(null);
  const [formRevision, setFormRevision] = useState(0);

  const { data: meta } = useStockInMeta();
  const { data: loadedOrder, isFetching: loadingLinkedOrder } = useStockInOrder(orderIdFromUrl);
  const createDraftMutation = useCreateStockInDraft();
  const updateDraftMutation = useUpdateStockInDraft();
  const submitMutation = useSubmitStockInOrder();
  const approveMutation = useApproveStockInOrder();
  const confirmNewMutation = useConfirmNewStockInOrder();
  const confirmExistingMutation = useConfirmExistingStockInOrder();
  const rejectMutation = useRejectStockInOrder();
  const canConfirmDirectly = canCompanyAdminConfirmStockInDirectly(user);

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
    loadingLinkedOrder ||
    createDraftMutation.isPending ||
    updateDraftMutation.isPending ||
    submitMutation.isPending ||
    approveMutation.isPending ||
    confirmNewMutation.isPending ||
    confirmExistingMutation.isPending ||
    rejectMutation.isPending;

  useEffect(() => {
    if (!orderIdFromUrl) {
      seededOrderIdRef.current = null;
      return;
    }
    if (!loadedOrder || seededOrderIdRef.current === loadedOrder.id) return;
    seededOrderIdRef.current = loadedOrder.id;
    setDialogSeed(loadedOrder);
    setFormState({ mode: "edit", orderId: loadedOrder.id });
    setFormRevision((current) => current + 1);
  }, [orderIdFromUrl, loadedOrder]);

  function resetForm() {
    if (orderIdFromUrl) {
      seededOrderIdRef.current = orderIdFromUrl;
      router.replace("/stock-in", { scroll: false });
    } else {
      seededOrderIdRef.current = null;
    }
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
      if (dialogSeed?.status === "待审核") {
        const detail = await approveMutation.mutateAsync({ id: formState.orderId, payload });
        resetForm();
        return detail;
      }
      if (canConfirmDirectly && dialogSeed?.status === "草稿") {
        const detail = await confirmExistingMutation.mutateAsync({
          id: formState.orderId,
          payload,
        });
        resetForm();
        return detail;
      }
      await updateDraftMutation.mutateAsync({ id: formState.orderId, payload });
      const detail = await submitMutation.mutateAsync(formState.orderId);
      resetForm();
      return detail;
    }
    if (canConfirmDirectly) {
      const detail = await confirmNewMutation.mutateAsync(payload);
      resetForm();
      return detail;
    }
    const draft = await createDraftMutation.mutateAsync(payload);
    const detail = await submitMutation.mutateAsync(draft.id);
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
        onReject={async (reason) => {
          if (!formState.orderId) throw new Error("缺少入库单");
          const detail = await rejectMutation.mutateAsync({ id: formState.orderId, reason });
          resetForm();
          return detail;
        }}
      />
    </OrderFormPage>
  );
}
