"use client";

import { SalesExchangePageContent } from "./SalesExchangePageContent";

export default function SalesExchangePage() {
  return (
    <SalesExchangePageContent
      businessType="零售"
      exportPrefix="sales-exchange"
      documentsHref="/sales-documents"
    />
  );
}
