import { redirect } from "next/navigation";
import { AuthGate } from "@/components/layout/AuthGate";
import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider } from "@/components/layout/AuthProvider";
import { LOGIN_PATH } from "@/lib/auth/constants";
import { getServerSessionUser } from "@/lib/auth/server";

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
        <AppShell>{children}</AppShell>
      </AuthGate>
    </AuthProvider>
  );
}
