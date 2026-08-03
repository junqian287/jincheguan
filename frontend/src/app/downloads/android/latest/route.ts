import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ANDROID_RELEASE } from "@/features/downloads/androidRelease";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const apk = await readFile(
    join(process.cwd(), "public", "downloads", ANDROID_RELEASE.fileName)
  );

  return new Response(new Uint8Array(apk), {
    headers: {
      "Cache-Control": "public, max-age=300, must-revalidate",
      "Content-Disposition": `attachment; filename="${ANDROID_RELEASE.fileName}"`,
      "Content-Length": String(apk.byteLength),
      "Content-Type": "application/vnd.android.package-archive",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
