import { redirect } from "next/navigation";
import { AuthProvider } from "@/shared/auth";
import { DEFAULT_AUTHENTICATED_PATH } from "@/shared/auth";
import { getServerSessionUser } from "@/shared/auth/server";

export default async function RegisterLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const currentUser = await getServerSessionUser();
  if (currentUser) {
    redirect(DEFAULT_AUTHENTICATED_PATH);
  }

  return (
    <AuthProvider autoRefresh={false} redirectOnForcedLogout={false}>
      {children}
    </AuthProvider>
  );
}
