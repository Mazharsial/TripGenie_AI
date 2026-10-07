// Shared helpers for the root npm scripts (cross-platform: Windows / macOS / Linux).
import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { join } from "node:path";

export const ROOT = process.cwd();
export const BACKEND = join(ROOT, "backend");
export const isWin = process.platform === "win32";

// Path to the Python inside the backend virtualenv.
export function venvPython() {
  return isWin
    ? join(BACKEND, ".venv", "Scripts", "python.exe")
    : join(BACKEND, ".venv", "bin", "python");
}

export function venvExists() {
  return existsSync(venvPython());
}

// Find a system Python to create the venv with ("python" or "python3").
export function systemPython() {
  for (const cmd of isWin ? ["python", "py", "python3"] : ["python3", "python"]) {
    const r = spawnSync(cmd, ["--version"], { stdio: "ignore", shell: false });
    if (r.status === 0) return cmd;
  }
  return null;
}

// Local-dev environment for the backend (SQLite, no Docker needed).
// Real API keys still come from the root .env; absent keys => mock mode.
export function backendEnv(extra = {}) {
  return {
    ...process.env,
    DATABASE_URL: "sqlite+aiosqlite:///./dev.db",
    APP_ENV: process.env.APP_ENV || "development",
    CORS_ORIGINS: process.env.CORS_ORIGINS || "http://localhost:3000",
    ...extra,
  };
}

export function run(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { stdio: "inherit", shell: false, ...opts });
  if (r.status !== 0) {
    console.error(`\n[error] command failed: ${cmd} ${args.join(" ")}`);
    process.exit(r.status || 1);
  }
  return r;
}
