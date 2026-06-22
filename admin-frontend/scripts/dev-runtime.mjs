import { existsSync } from "node:fs";
import { join } from "node:path";

export function resolveNodeExecutable(projectRoot, fallback = process.execPath) {
  const localNode = join(projectRoot, "node_modules", "node", "bin", "node");
  return existsSync(localNode) ? localNode : fallback;
}

export function prependNodeRequireOption(existingNodeOptions, requirePath) {
  const requireOption = `--require=${requirePath}`;
  const existing = existingNodeOptions?.trim() ?? "";
  return existing.includes(requireOption)
    ? existing
    : [requireOption, existing].filter(Boolean).join(" ");
}
