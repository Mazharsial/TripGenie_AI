// Run the backend test suite. Called by `npm test`.
import { BACKEND, venvPython, venvExists, backendEnv, run } from "./_common.mjs";

if (!venvExists()) {
  console.error("\n[error] Backend is not set up yet. Run `npm run setup` first.\n");
  process.exit(1);
}

run(venvPython(), ["-m", "pytest"], {
  cwd: BACKEND,
  env: backendEnv({ APP_ENV: "testing" }),
});
