/**
 * Resolves the workspace root: monorepo root (package.json + apps/api, apps/web).
 * Default: one level above `tests/` (tests live inside the repo).
 * Docker evaluator: set RC2_WORKSPACE_ROOT=/app when tests live under /eval_assets/tests.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export const TESTS_DIR = path.resolve(__dirname, "..");

function resolvedRepoRoot(): string {
  const raw = process.env.RC2_WORKSPACE_ROOT?.trim();
  if (raw) return path.resolve(raw);
  return path.resolve(TESTS_DIR, "..");
}

export const REPO_ROOT = resolvedRepoRoot();
export const APPS_API = path.join(REPO_ROOT, "apps", "api");
export const APPS_WEB = path.join(REPO_ROOT, "apps", "web");
export const PRISMA_SCHEMA = path.join(APPS_API, "prisma", "schema.prisma");

export function pathExists(p: string): boolean {
  try {
    fs.accessSync(p);
    return true;
  } catch {
    return false;
  }
}
