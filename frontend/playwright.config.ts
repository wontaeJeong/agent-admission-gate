import { defineConfig } from "@playwright/test";
import { devPorts } from "./devPorts.ts";
const port = devPorts().e2e;
const baseURL = `http://localhost:${port}`;
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL,
    headless: true,
    viewport: { width: 1440, height: 1000 },
  },
  webServer: {
    command: `cd .. && AAG_DATABASE_URL=sqlite:///./data/e2e-${port}.db AAG_PUBLIC_URL=${baseURL} AAG_BOOTSTRAP_PASSWORD=test-password-long AAG_BOARDS_ENABLED=true AAG_API_KEYS_ENABLED=true uv run --no-active uvicorn aag.main:app --host 127.0.0.1 --port ${port} --no-access-log`,
    url: `${baseURL}/health/live`,
    reuseExistingServer: false,
    timeout: 60000,
  },
});
