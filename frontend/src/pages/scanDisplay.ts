import type { Engine, Finding, Job } from "../api";

// Older reports can contain scalar or malformed array entries. Keep the source
// untouched for the raw view and use only renderable values in React children.
function rows<T extends Engine | Finding>(
  input: unknown,
  required: string[],
  textFields: string[],
  numberFields: string[],
): T[] {
  if (!Array.isArray(input)) return [];
  return input.filter(
    (row) =>
      row &&
      typeof row === "object" &&
      required.every((key) => typeof row[key] === "string") &&
      textFields.every(
        (key) => row[key] == null || typeof row[key] === "string",
      ) &&
      numberFields.every(
        (key) => row[key] == null || typeof row[key] === "number",
      ),
  );
}
export function displayJob(job: Job): Job {
  const result = job.result || {};
  return {
    ...job,
    result: {
      ...result,
      findings: rows<Finding>(
        result.findings,
        ["fingerprint"],
        [
          "engine",
          "rule",
          "severity",
          "title",
          "path",
          "evidence",
          "remediation",
          "action",
        ],
        ["line"],
      ),
      engines: rows<Engine>(
        result.engines,
        ["name", "status"],
        ["engine_version", "database_version", "error"],
        ["duration_ms", "started_at", "packages"],
      ),
      limitations: Array.isArray(result.limitations)
        ? result.limitations.filter((value) => typeof value === "string")
        : [],
      policy_version:
        typeof result.policy_version === "string"
          ? result.policy_version
          : undefined,
      scanner_revision:
        typeof result.scanner_revision === "string"
          ? result.scanner_revision
          : undefined,
    },
  };
}
