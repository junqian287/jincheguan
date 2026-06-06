import { redirect } from "next/navigation";
import { AppShell } from "@/shared/layout";
import { AuthGate, AuthProvider, LOGIN_PATH } from "@/shared/auth";
import { getServerSessionUser } from "@/shared/auth/server";
import { AssistantStockInPanel } from "@/features/assistant/components";
import { getPlatformAdminUrl, PlatformMovedPage } from "@/features/admin/pages/PlatformMovedPage";

export default async function ProtectedLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const currentUser = await getServerSessionUser();
  if (!currentUser) {
    redirect(LOGIN_PATH);
  }

  if (currentUser.is_platform_admin) {
    const adminUrl = getPlatformAdminUrl();
    if (adminUrl) {
      redirect(adminUrl);
    }

    return (
      <AuthProvider initialUser={currentUser}>
        <AuthGate>
          <div className="h-screen bg-[var(--color-canvas)]">
            <PlatformMovedPage />
          </div>
        </AuthGate>
      </AuthProvider>
    );
  }

  return (
    <AuthProvider initialUser={currentUser}>
      <AuthGate>
        <AppShell assistantPanel={<AssistantStockInPanel compact />}>{children}</AppShell>
      </AuthGate>
    </AuthProvider>
  );
}
