import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { join } from "node:path";
import {
  PHASE_DEVELOPMENT_SERVER,
  PHASE_PRODUCTION_BUILD,
} from "next/constants.js";

test("development and production builds use isolated Next output directories", async () => {
  const configUrl = pathToFileURL(join(process.cwd(), "next.config.mjs")).href;
  const { default: createConfig } = await import(configUrl);

  assert.equal(createConfig(PHASE_DEVELOPMENT_SERVER).distDir, ".next-dev");
  assert.equal(createConfig(PHASE_PRODUCTION_BUILD).distDir, ".next");

  const eslintConfig = readFileSync(join(process.cwd(), "eslint.config.mjs"), "utf8");
  assert.match(eslintConfig, /"\.next-dev\/\*\*"/);

  const packageJson = JSON.parse(
    readFileSync(join(process.cwd(), "package.json"), "utf8"),
  );
  assert.equal(packageJson.scripts.predev, "node scripts/check-dev-backend.mjs");

  const composeConfig = readFileSync(join(process.cwd(), "..", "docker-compose.yml"), "utf8");
  assert.match(composeConfig, /frontend_dev_next:\/app\/\.next-dev/);
});
