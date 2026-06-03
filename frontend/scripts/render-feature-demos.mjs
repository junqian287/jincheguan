import { execFile } from "node:child_process";
import { mkdir, unlink } from "node:fs/promises";
import { promisify } from "node:util";

const run = promisify(execFile);

const renders = [
  ["FeatureInventory", "inventory.mp4"],
  ["FeatureProcurement", "procurement.mp4"],
  ["FeatureAssistant", "assistant.mp4"],
  ["FeatureVehicleStatus", "vehicle-status.mp4"],
  ["FeatureFinance", "finance.mp4"],
];

await mkdir("public/marketing/feature-demos", { recursive: true });

for (const [composition, fileName] of renders) {
  const output = `public/marketing/feature-demos/${fileName}`;
  const temporaryOutput = `public/marketing/feature-demos/.${fileName}`;
  console.log(`Rendering ${composition} -> ${output}`);
  await run(
    "npx",
    [
      "remotion",
      "render",
      "remotion/index.ts",
      composition,
      temporaryOutput,
      "--codec=h264",
      "--pixel-format=yuv420p",
      "--concurrency=1",
    ],
    { maxBuffer: 1024 * 1024 * 20 },
  );
  await run(
    "ffmpeg",
    ["-y", "-i", temporaryOutput, "-an", "-c:v", "copy", "-movflags", "+faststart", output],
    { maxBuffer: 1024 * 1024 * 20 },
  );
  await unlink(temporaryOutput);
}
