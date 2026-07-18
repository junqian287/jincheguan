import { redirect } from "next/navigation";
import { AppShell } from "@/shared/layout";
import { AuthGate, AuthProvider, LOGIN_PATH } from "@/shared/auth";
import { getServerSessionUser } from "@/shared/auth/server";
import { AssistantPanel } from "@/features/assistant/components";

export const dynamic = "force-dynamic";

export default async function ProtectedLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const currentUser = await getServerSessionUser();
  if (!currentUser) {
    redirect(LOGIN_PATH);
  }

  return (
    <AuthProvider initialUser={currentUser}>
      <AuthGate>
        <AppShell assistantPanel={<AssistantPanel compact />}>{children}</AppShell>
      </AuthGate>
    </AuthProvider>
  );
}
