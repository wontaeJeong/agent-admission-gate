import { homedir } from "node:os";
import { join } from "node:path";
import manifest from "@playwright/test/package.json" with { type: "json" };

// The installer and test runner must resolve the same browser revision directory.
process.env.PLAYWRIGHT_BROWSERS_PATH ||= join(
  process.env.XDG_CACHE_HOME || join(homedir(), ".cache"),
  "agent-admission-gate",
  "playwright",
  manifest.version,
);

await import("@playwright/test/cli");
