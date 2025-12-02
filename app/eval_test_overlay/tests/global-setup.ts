/**
 * Starts a freshly built Nest API on a free port when DATABASE_URL is set, so
 * integration tests do not depend on a stale long-lived server (e.g. :3000).
 * Workers (fork pool) read the URL from .vitest-rc2-api.json via setup-api-url.ts.
 *
 * Use existing server: VITEST_USE_EXISTING_API=1 and API_BASE_URL=...
 * Skip rebuild: RC2_SKIP_API_BUILD=1
 */
import { execSync, spawn, type ChildProcess } from "node:child_process";
import { existsSync, unlinkSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";
import { APPS_API, REPO_ROOT } from "./helpers/paths.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const MARKER = path.join(__dirname, ".vitest-rc2-api.json");

const PRISMA_SCHEMA = "apps/api/prisma/schema.prisma";

function getFreePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const s = createServer();
    s.listen(0, "127.0.0.1", () => {
      const addr = s.address();
      const port = typeof addr === "object" && addr ? addr.port : 0;
      s.close((err) => (err ? reject(err) : resolve(port)));
    });
    s.on("error", reject);
  });
}

async function waitForApi(
  child: ChildProcess,
  baseUrl: string,
  getApiStderr: () => string,
  maxMs = 90_000,
): Promise<void> {
  const deadline = Date.now() + maxMs;
  let lastErr: unknown;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      const tail = getApiStderr().trim().slice(-6000);
      throw new Error(
        `API process exited with code ${child.exitCode}${tail ? `\n--- API stderr ---\n${tail}` : ""}`,
      );
    }
    try {
      const r = await fetch(`${baseUrl}/api/dashboard`);
      if (r.ok) return;
    } catch (e) {
      lastErr = e;
    }
    await delay(150);
  }
  throw new Error(
    `API did not become ready at ${baseUrl} within ${maxMs}ms (last error: ${String(lastErr)})`,
  );
}

export default async function globalSetup(): Promise<() => Promise<void>> {
  if (process.env.VITEST_USE_EXISTING_API === "1") {
    if (!process.env.API_BASE_URL?.trim()) {
      throw new Error("VITEST_USE_EXISTING_API=1 requires API_BASE_URL to be set.");
    }
    return async () => {};
  }

  if (!process.env.DATABASE_URL?.trim()) {
    return async () => {};
  }

  if (!existsSync(path.join(APPS_API, "package.json"))) {
    return async () => {};
  }

  try {
    unlinkSync(MARKER);
  } catch {
    /* absent */
  }

  const cwd = APPS_API;

  if (process.env.RC2_SKIP_API_BUILD !== "1") {
    execSync("npx nest build", { cwd, stdio: "inherit", env: process.env });
  }

  execSync(`npx prisma generate --schema=${PRISMA_SCHEMA}`, {
    cwd: REPO_ROOT,
    stdio: "inherit",
    env: process.env,
  });

  const port = await getFreePort();
  const baseUrl = `http://127.0.0.1:${port}`;

  let apiStderr = "";
  const child = spawn("node", ["dist/main.js"], {
    cwd,
    env: {
      ...process.env,
      PORT: String(port),
    },
    stdio: ["ignore", "ignore", "pipe"],
    detached: false,
  });
  child.stderr?.setEncoding("utf8");
  child.stderr?.on("data", (chunk: string) => {
    apiStderr += chunk;
  });

  await new Promise<void>((resolve, reject) => {
    child.once("error", reject);
    child.once("spawn", () => resolve());
  });

  try {
    writeFileSync(MARKER, JSON.stringify({ baseUrl }), "utf8");
    await waitForApi(child, baseUrl, () => apiStderr);
  } catch (e) {
    child.kill("SIGTERM");
    try {
      unlinkSync(MARKER);
    } catch {
      /* */
    }
    throw e;
  }

  return async () => {
    child.kill("SIGTERM");
    await delay(300);
    try {
      unlinkSync(MARKER);
    } catch {
      /* */
    }
  };
}
