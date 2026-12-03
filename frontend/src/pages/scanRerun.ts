import type { Job } from "../api";
export type RerunMode = "latest" | "snapshot";
export const snapshotCommit = (job: Job) => {
  const value = job.target_commit || job.resolved_commit;
  return value && /^(?:[a-f\d]{40}|[a-f\d]{64})$/i.test(value) ? value : null;
};
export function rerunFields(job?: Job, fullRescan = false) {
  return {
    type: job?.source_type || "git",
    url: job?.source_type === "git" ? job.source : "",
    ref: job?.ref || "",
    profile: fullRescan ? "full" : job?.profile || "static",
    force: fullRescan || job?.recovery?.requires_rescan === true,
  };
}
