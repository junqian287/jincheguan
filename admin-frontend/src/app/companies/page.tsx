"use client";

import { AdminShell } from "@/components/AdminShell";
import { AuthGate } from "@/shared/auth";
import { CompaniesPage } from "@/features/platform/CompaniesPage";

export default function Page() {
  return (
    <AuthGate>
      <AdminShell>
        <CompaniesPage />
      </AdminShell>
    </AuthGate>
  );
}
