import { redirect } from "next/navigation";
import { DEFAULT_AUTHENTICATED_PATH } from "@/lib/auth/constants";
import { getServerSessionUser } from "@/lib/auth/server";

export default async function PublicLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const currentUser = await getServerSessionUser();
  if (currentUser) {
    redirect(DEFAULT_AUTHENTICATED_PATH);
  }

  return children;
}
