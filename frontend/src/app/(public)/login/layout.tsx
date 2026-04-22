import { AuthProvider } from "@/components/layout/AuthProvider";

export default function LoginLayout({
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
