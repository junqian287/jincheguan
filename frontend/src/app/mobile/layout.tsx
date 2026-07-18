import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AuthGate, AuthProvider, LOGIN_PATH } from "@/shared/auth";
import { getServerSessionUser } from "@/shared/auth/server";

export const metadata: Metadata = {
  title: "金车管移动端",
  description: "金车管手机端入库录入",
};

export const dynamic = "force-dynamic";

export default async function MobileLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const currentUser = await getServerSessionUser();
  if (!currentUser) {
    redirect(`${LOGIN_PATH}?next=/mobile`);
  }

  return (
    <AuthProvider initialUser={currentUser}>
      <AuthGate>{children}</AuthGate>
    </AuthProvider>
  );
}
