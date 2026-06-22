import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { installEpipeGuard } = require("./ignore-epipe.cjs");
import { prependNodeRequireOption, resolveNodeExecutable } from "./dev-runtime.mjs";

installEpipeGuard(process.stdout);
installEpipeGuard(process.stderr);

const scriptDir = dirname(fileURLToPath(import.meta.url));
const projectRoot = join(scriptDir, "..");
const nextBin = require.resolve("next/dist/bin/next");
const guardPath = join(scriptDir, "ignore-epipe.cjs");
const nodeBin = resolveNodeExecutable(projectRoot);
const nodeOptions = prependNodeRequireOption(process.env.NODE_OPTIONS, guardPath);

const child = spawn(nodeBin, [nextBin, "dev", "--port", "3200"], {
  cwd: projectRoot,
  env: {
    ...process.env,
    NODE_OPTIONS: nodeOptions,
  },
  stdio: "inherit",
});
const signalExitCodes = {
  SIGINT: 130,
  SIGTERM: 143,
};

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => {
    child.kill(signal);
  });
}

child.on("exit", (code, signal) => {
  process.exit(code ?? signalExitCodes[signal] ?? 1);
});

child.on("error", (error) => {
  console.error(error);
  process.exit(1);
});
