"use client";

import { AdminShell } from "@/components/AdminShell";
import { AuthGate } from "@/shared/auth";
import { AuditPage } from "@/features/platform/AuditPage";

export default function Page() {
  return (
    <AuthGate>
      <AdminShell>
        <AuditPage />
      </AdminShell>
    </AuthGate>
  );
}
