"use client";

import { SalesExchangePageContent } from "@/features/sales/sales-exchange/pages";

export default function SalesExchangePage() {
  return (
    <SalesExchangePageContent
      businessType="零售"
      exportPrefix="sales-exchange"
      documentsHref="/sales-documents"
    />
  );
}
