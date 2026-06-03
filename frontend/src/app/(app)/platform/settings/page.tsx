import { redirect } from "next/navigation";
import { getPlatformAdminUrl, PlatformMovedPage } from "@/features/admin/pages/PlatformMovedPage";

export const dynamic = "force-dynamic";

export default function PlatformSettingsPage() {
  const adminUrl = getPlatformAdminUrl("/companies");
  if (adminUrl) {
    redirect(adminUrl);
  }
  return <PlatformMovedPage />;
}
