import type { Job } from "../api";

function records(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value)
    ? value.filter(
        (row) => row && typeof row === "object" && !Array.isArray(row),
      )
    : [];
}

const text = (value: unknown) => (typeof value === "string" ? value : "");
const numeric = (value: unknown) =>
  typeof value === "number" && Number.isFinite(value) ? value : undefined;

function sourceLine(value: unknown) {
  if (
    typeof value === "string" &&
    /^[1-9]\d*$/.test(value) &&
    Number.isSafeInteger(Number(value))
  )
    return Number(value);
  return numeric(value);
}

// A malformed optional field must not hide the rest of the evidence. Keep raw
// JSON on the original job, and preserve occurrence order for finding links.
export function displayJob(job: Job): Job {
  const result = job.result || {};
  return {
    ...job,
    result: {
      ...result,
      findings: records(result.findings).map((f) => ({
        fingerprint: text(f.fingerprint),
        engine: text(f.engine),
        rule: text(f.rule),
        severity: text(f.severity),
        title: text(f.title),
        path: text(f.path),
        line: sourceLine(f.line),
        action: text(f.action),
        evidence: text(f.evidence),
        remediation: text(f.remediation),
        suppressed: f.suppressed === true,
      })),
      engines: records(result.engines).map((e) => ({
        name: text(e.name),
        status: text(e.status),
        required: e.required === true,
        started_at: numeric(e.started_at),
        duration_ms: numeric(e.duration_ms),
        packages: numeric(e.packages),
        engine_version: text(e.engine_version),
        database_version: text(e.database_version),
        database_applicable:
          typeof e.database_applicable === "boolean"
            ? e.database_applicable
            : null,
        error: text(e.error),
      })),
      limitations: Array.isArray(result.limitations)
        ? result.limitations.filter((value) => typeof value === "string")
        : [],
      policy_version: text(result.policy_version),
      scanner_revision: text(result.scanner_revision),
    },
  };
}
