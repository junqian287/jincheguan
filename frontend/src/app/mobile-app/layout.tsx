import type { Metadata } from "next";
import { MobileAppShell } from "@/features/mobile-app";
import { AuthGate, AuthProvider } from "@/shared/auth";
import { getServerSessionUser } from "@/shared/auth/server";

export const metadata: Metadata = {
  title: "金车管移动客户端",
  description: "金车管手机端经营客户端",
};

export const dynamic = "force-dynamic";

export default async function MobileAppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const currentUser = await getServerSessionUser();

  return (
    <AuthProvider initialUser={currentUser}>
      <AuthGate>
        <MobileAppShell>{children}</MobileAppShell>
      </AuthGate>
    </AuthProvider>
  );
}
