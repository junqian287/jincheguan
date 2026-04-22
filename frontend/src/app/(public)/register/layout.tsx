import { AuthProvider } from "@/components/layout/AuthProvider";

export default function RegisterLayout({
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
