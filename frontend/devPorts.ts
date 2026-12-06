import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

export function devPorts() {
  const settings = JSON.parse(
    execFileSync(
      "python3",
      [resolve(import.meta.dirname, "../tools/worktree.py"), "info"],
      {
        encoding: "utf8",
      },
    ),
  );
  return {
    api: Number(settings.AAG_API_PORT),
    web: Number(settings.AAG_WEB_PORT),
    e2e: Number(settings.AAG_E2E_PORT),
  };
}
