import { readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { spawnSync } from "node:child_process";

const projectRoot = new URL("..", import.meta.url).pathname;
const sourceRoot = join(projectRoot, "src");
const testFiles = [];

function walk(directory) {
  for (const entry of readdirSync(directory)) {
    const fullPath = join(directory, entry);
    const stats = statSync(fullPath);

    if (stats.isDirectory()) {
      walk(fullPath);
      continue;
    }

    if (entry.endsWith(".test.ts") || entry.endsWith(".test.tsx")) {
      testFiles.push(relative(projectRoot, fullPath));
    }
  }
}

walk(sourceRoot);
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
