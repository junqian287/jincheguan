import { copyFile, mkdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const sharp = require("sharp");

const scriptDir = dirname(fileURLToPath(import.meta.url));
const frontendRoot = resolve(scriptDir, "..");
const repoRoot = resolve(frontendRoot, "..");
const brandDir = resolve(frontendRoot, "public/brand");
const adminBrandDir = resolve(repoRoot, "admin-frontend/public/brand");
const adminAppDir = resolve(repoRoot, "admin-frontend/src/app");
const sourceLogo = await readFile(resolve(brandDir, "yuncheguan-logo.png"));

await mkdir(adminBrandDir, { recursive: true });
await mkdir(adminAppDir, { recursive: true });

await sharp(sourceLogo)
  .resize(512, 512)
  .png()
  .toFile(resolve(brandDir, "yuncheguan-logo-mark.png"));

await Promise.all([
  sharp(sourceLogo).png().toFile(resolve(brandDir, "jincheguan-logo.png")),
  sharp(sourceLogo).resize(512, 512).png().toFile(resolve(brandDir, "jincheguan-logo-mark.png")),
]);

await Promise.all([
  copyFile(resolve(brandDir, "yuncheguan-logo.png"), resolve(adminBrandDir, "yuncheguan-logo.png")),
  copyFile(resolve(brandDir, "yuncheguan-logo-mark.png"), resolve(adminBrandDir, "yuncheguan-logo-mark.png")),
  copyFile(resolve(brandDir, "jincheguan-logo.png"), resolve(adminBrandDir, "jincheguan-logo.png")),
  copyFile(resolve(brandDir, "jincheguan-logo-mark.png"), resolve(adminBrandDir, "jincheguan-logo-mark.png")),
  copyFile(resolve(brandDir, "yuncheguan-logo.svg"), resolve(adminBrandDir, "yuncheguan-logo.svg")),
  copyFile(resolve(brandDir, "yuncheguan-logo-mark.svg"), resolve(adminBrandDir, "yuncheguan-logo-mark.svg")),
  copyFile(resolve(brandDir, "jincheguan-logo.svg"), resolve(adminBrandDir, "jincheguan-logo.svg")),
]);

await sharp(sourceLogo).resize(512, 512).png().toFile(resolve(frontendRoot, "src/app/icon.png"));
await sharp(sourceLogo).resize(180, 180).png().toFile(resolve(frontendRoot, "src/app/apple-icon.png"));

const faviconSizes = [16, 32, 48];
const faviconImages = await Promise.all(
  faviconSizes.map((size) => sharp(sourceLogo).resize(size, size).png().toBuffer())
);
const faviconHeader = Buffer.alloc(6 + faviconImages.length * 16);
faviconHeader.writeUInt16LE(0, 0);
faviconHeader.writeUInt16LE(1, 2);
faviconHeader.writeUInt16LE(faviconImages.length, 4);
let faviconOffset = faviconHeader.length;
faviconImages.forEach((image, index) => {
  const entryOffset = 6 + index * 16;
  faviconHeader.writeUInt8(faviconSizes[index], entryOffset);
  faviconHeader.writeUInt8(faviconSizes[index], entryOffset + 1);
  faviconHeader.writeUInt16LE(1, entryOffset + 4);
  faviconHeader.writeUInt16LE(32, entryOffset + 6);
  faviconHeader.writeUInt32LE(image.length, entryOffset + 8);
  faviconHeader.writeUInt32LE(faviconOffset, entryOffset + 12);
  faviconOffset += image.length;
});
await writeFile(
  resolve(frontendRoot, "src/app/favicon.ico"),
  Buffer.concat([faviconHeader, ...faviconImages])
);
await Promise.all([
  copyFile(resolve(frontendRoot, "src/app/icon.png"), resolve(adminAppDir, "icon.png")),
  copyFile(resolve(frontendRoot, "src/app/apple-icon.png"), resolve(adminAppDir, "apple-icon.png")),
  copyFile(resolve(frontendRoot, "src/app/favicon.ico"), resolve(adminAppDir, "favicon.ico")),
]);

const androidRes = resolve(repoRoot, "mobile-shell/android/app/src/main/res");
const densitySizes = {
  mdpi: 48,
  hdpi: 72,
  xhdpi: 96,
  xxhdpi: 144,
  xxxhdpi: 192,
};

for (const [density, size] of Object.entries(densitySizes)) {
  const targetDir = resolve(androidRes, `mipmap-${density}`);
  const icon = await sharp(sourceLogo).resize(size, size).png().toBuffer();
  const foreground = await sharp(sourceLogo).resize(size * 2.25, size * 2.25).png().toBuffer();
  await Promise.all([
    sharp(icon).toFile(resolve(targetDir, "ic_launcher.png")),
    sharp(icon).toFile(resolve(targetDir, "ic_launcher_round.png")),
    sharp(foreground).toFile(resolve(targetDir, "ic_launcher_foreground.png")),
  ]);
}

const splashTargets = [
  ["drawable/splash.png", 480, 320],
  ["drawable-land-mdpi/splash.png", 480, 320],
  ["drawable-land-hdpi/splash.png", 800, 480],
  ["drawable-land-xhdpi/splash.png", 1280, 720],
  ["drawable-land-xxhdpi/splash.png", 1600, 960],
  ["drawable-land-xxxhdpi/splash.png", 1920, 1280],
  ["drawable-port-mdpi/splash.png", 320, 480],
  ["drawable-port-hdpi/splash.png", 480, 800],
  ["drawable-port-xhdpi/splash.png", 720, 1280],
  ["drawable-port-xxhdpi/splash.png", 960, 1600],
  ["drawable-port-xxxhdpi/splash.png", 1280, 1920],
];

for (const [relativePath, width, height] of splashTargets) {
  const markSize = Math.round(Math.min(width, height) * 0.3);
  const mark = await sharp(sourceLogo).resize(markSize, markSize).png().toBuffer();
  await sharp({
    create: {
      width,
      height,
      channels: 3,
      background: "#F7F4EE",
    },
  })
    .composite([{ input: mark, gravity: "center" }])
    .png()
    .toFile(resolve(androidRes, relativePath));
}
