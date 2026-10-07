// Start the FastAPI backend (SQLite dev DB, auto-reload). Called by `npm run dev`.
import { BACKEND, venvPython, venvExists, backendEnv, run } from "./_common.mjs";

if (!venvExists()) {
  console.error("\n[error] Backend is not set up yet. Run `npm run setup` first.\n");
  process.exit(1);
}

run(venvPython(), ["-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000"], {
  cwd: BACKEND,
  env: backendEnv(),
});
