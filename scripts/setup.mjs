// One-time project setup: creates the backend venv, installs all dependencies,
// prepares env files, and seeds a local SQLite dev database.
// Run once on a new machine:  npm run setup
import { existsSync, copyFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ROOT, BACKEND, venvPython, venvExists, systemPython, backendEnv, run } from "./_common.mjs";

console.log("\n== Journey Junction setup ==\n");

// 1) root .env
const envPath = join(ROOT, ".env");
if (!existsSync(envPath)) {
  copyFileSync(join(ROOT, ".env.example"), envPath);
  console.log("[1/5] created .env from .env.example (add your API keys later; blank = mock mode)");
} else {
  console.log("[1/5] .env already exists — keeping it");
}

// 2) frontend .env.local (tells the browser where the API is, in dev)
const feEnv = join(ROOT, "frontend", ".env.local");
if (!existsSync(feEnv)) {
  writeFileSync(feEnv, "NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1\n");
  console.log("[2/5] created frontend/.env.local");
} else {
  console.log("[2/5] frontend/.env.local already exists — keeping it");
}

// 3) backend virtualenv
if (!venvExists()) {
  const py = systemPython();
  if (!py) {
    console.error("\n[error] Python 3.12 was not found. Install it from https://www.python.org/downloads/ and re-run `npm run setup`.");
    process.exit(1);
  }
  console.log(`[3/5] creating backend virtualenv with '${py}' ...`);
  run(py, ["-m", "venv", ".venv"], { cwd: BACKEND });
} else {
  console.log("[3/5] backend virtualenv already exists");
}

// 4) install backend + frontend dependencies
console.log("[4/5] installing backend dependencies (pip) ...");
run(venvPython(), ["-m", "pip", "install", "--upgrade", "pip"], { cwd: BACKEND });
run(venvPython(), ["-m", "pip", "install", "-r", "requirements.txt"], { cwd: BACKEND });
console.log("[4/5] installing frontend dependencies (npm) ...");
run("npm", ["--prefix", "frontend", "install"], { cwd: ROOT, shell: true });

// 5) seed a local SQLite dev database + a super admin
console.log("[5/5] creating & seeding the local dev database ...");
run(venvPython(), ["-m", "scripts.dev_seed"], {
  cwd: BACKEND,
  env: backendEnv({
    SUPERUSER_EMAIL: "admin@journeyjunction.app",
    SUPERUSER_PASSWORD: "Admin@12345",
  }),
});

console.log("\n== Setup complete ==");
console.log("Start the app with:  npm run dev");
console.log("Then open http://localhost:3000  (login: admin@journeyjunction.app / Admin@12345)\n");
