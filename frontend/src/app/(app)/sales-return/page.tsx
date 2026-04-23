"use client";

import { SalesReturnPageContent } from "@/features/sales/sales-return/pages";

export default function SalesReturnPage() {
  return (
    <SalesReturnPageContent
      businessType="零售"
      exportPrefix="sales-return"
      documentsHref="/sales-documents"
    />
  );
}
