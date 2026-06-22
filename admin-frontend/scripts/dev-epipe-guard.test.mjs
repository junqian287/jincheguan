import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";
import { prependNodeRequireOption, resolveNodeExecutable } from "./dev-runtime.mjs";

const scriptDir = dirname(fileURLToPath(import.meta.url));
const projectRoot = join(scriptDir, "..");
const guardPath = join(scriptDir, "ignore-epipe.cjs");

test("ignores EPIPE errors from inherited stdio streams", () => {
  const result = spawnSync(
    process.execPath,
    [
      "--require",
      guardPath,
      "-e",
      [
        "const err = Object.assign(new Error('write EPIPE'), { code: 'EPIPE' });",
        "process.stdout.emit('error', err);",
        "process.stderr.emit('error', err);",
        "process.stdout.write('alive');",
      ].join(""),
    ],
    { cwd: projectRoot, encoding: "utf8" }
  );

  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stdout, "alive");
});

test("does not hide non-EPIPE stdio stream errors", () => {
  const result = spawnSync(
    process.execPath,
    [
      "--require",
      guardPath,
      "-e",
      "process.stderr.emit('error', Object.assign(new Error('boom'), { code: 'EACCES' }));",
    ],
    { cwd: projectRoot, encoding: "utf8" }
  );

  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /boom/);
});

test("dev script starts through the guarded wrapper", () => {
  const packageJson = JSON.parse(readFileSync(join(projectRoot, "package.json"), "utf8"));

  assert.equal(packageJson.scripts.dev, "node scripts/dev-server.mjs");
});

test("dev wrapper prefers the project-local Node runtime", () => {
  const root = mkdtempSync(join(tmpdir(), "jincheguan-node-runtime-"));
  try {
    const localNode = join(root, "node_modules", "node", "bin", "node");
    mkdirSync(dirname(localNode), { recursive: true });
    writeFileSync(localNode, "");

    assert.equal(resolveNodeExecutable(root, "/fallback/node"), localNode);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("dev wrapper falls back when no project-local Node runtime exists", () => {
  const root = mkdtempSync(join(tmpdir(), "jincheguan-node-runtime-"));
  try {
    assert.equal(resolveNodeExecutable(root, "/fallback/node"), "/fallback/node");
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("dev wrapper preserves existing NODE_OPTIONS when adding the EPIPE guard", () => {
  assert.equal(
    prependNodeRequireOption("--trace-warnings", guardPath),
    `--require=${guardPath} --trace-warnings`
  );
  assert.equal(
    prependNodeRequireOption(`--require=${guardPath} --trace-warnings`, guardPath),
    `--require=${guardPath} --trace-warnings`
  );
});
