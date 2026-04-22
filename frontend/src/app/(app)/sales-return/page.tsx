"use client";

import { SalesReturnPageContent } from "./SalesReturnPageContent";

export default function SalesReturnPage() {
  return (
    <SalesReturnPageContent
      businessType="零售"
      exportPrefix="sales-return"
      documentsHref="/sales-documents"
    />
  );
}
