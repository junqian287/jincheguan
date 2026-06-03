"use client";

import { AdminShell } from "@/components/AdminShell";
import { AccountSettingsPage } from "@/features/account/AccountSettingsPage";
import { AuthGate } from "@/shared/auth";

export default function Page() {
  return (
    <AuthGate>
      <AdminShell>
        <AccountSettingsPage />
      </AdminShell>
    </AuthGate>
  );
}
