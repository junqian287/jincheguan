import { AuthProvider } from "@/shared/auth";

export default async function LoginLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AuthProvider autoRefresh={false} redirectOnForcedLogout={false}>
      {children}
    </AuthProvider>
  );
}
