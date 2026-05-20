import { redirect } from "next/navigation";
import { PLATFORM_HOME_PATH } from "@/shared/platform/routing";

export default function PlatformHomePage() {
  redirect(PLATFORM_HOME_PATH);
}
