"use client";

import { useQuery } from "@tanstack/react-query";
import type { SalesBusinessType } from "@/features/sales/lib/business";
import {
  fetchPurchaseDocuments,
  fetchSalesDocuments,
  type BusinessDocumentFilters,
} from "@/features/documents/api/business-documents";

export const PURCHASE_DOCUMENTS_KEY = "purchaseDocuments";
export const SALES_DOCUMENTS_KEY = "salesDocuments";

export function usePurchaseDocuments(filters: BusinessDocumentFilters) {
  return useQuery({
    queryKey: [PURCHASE_DOCUMENTS_KEY, filters],
    queryFn: () => fetchPurchaseDocuments(filters),
  });
}

export function useSalesDocuments(filters: BusinessDocumentFilters, businessType: SalesBusinessType) {
  return useQuery({
    queryKey: [SALES_DOCUMENTS_KEY, businessType, filters],
    queryFn: () => fetchSalesDocuments(filters, businessType),
  });
}
