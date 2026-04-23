import { redirect } from "next/navigation";
import { AppShell } from "@/shared/layout";
import { AuthGate, AuthProvider, LOGIN_PATH } from "@/shared/auth";
import { getServerSessionUser } from "@/shared/auth/server";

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
