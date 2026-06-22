import { existsSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { spawnSync } from "node:child_process";

const projectRoot = new URL("..", import.meta.url).pathname;
const testRoots = [join(projectRoot, "src"), join(projectRoot, "scripts")];
const testFiles = [];

function walk(directory) {
  for (const entry of readdirSync(directory)) {
    const fullPath = join(directory, entry);
    const stats = statSync(fullPath);

    if (stats.isDirectory()) {
      walk(fullPath);
      continue;
    }

    if (entry.endsWith(".test.ts") || entry.endsWith(".test.tsx") || entry.endsWith(".test.mjs")) {
      testFiles.push(relative(projectRoot, fullPath));
    }
  }
}

for (const root of testRoots) {
  if (existsSync(root)) {
    walk(root);
  }
}
testFiles.sort();

if (testFiles.length === 0) {
  console.log("No admin frontend test files found.");
  process.exit(0);
}

const result = spawnSync(process.execPath, ["--import", "tsx", "--test", ...testFiles], {
  cwd: projectRoot,
  stdio: "inherit",
});

process.exit(result.status ?? 1);
