"""Read-only projection of stored coverage and human-review evidence."""

from typing import Literal, get_args

from .policy import FINDING_SEVERITIES

EngineName = Literal["builtin", "skill", "mcp", "syft", "grype", "grant", "osv", "llm"]
ENGINE_NAMES = get_args(EngineName)
TERMINAL_STATUSES = ("COMPLETED", "FAILED", "CANCELLED")
FAILED_STATUSES = ("failed", "partial", "skipped", "unavailable", "timeout")
PROFILE_ENGINES = {
    "static": {"builtin"},
    "full": {"builtin", "syft", "grype", "grant", "llm"},
}


def _finding_evidence(findings):
    if not isinstance(findings, list):
        return 0, False
    complete = True
    risk_count = 0
    for finding in findings:
        if not isinstance(finding, dict) or not isinstance(finding.get("severity"), str):
            complete = False
            continue
        fingerprint = finding.get("fingerprint")
        if (
            finding["severity"] not in FINDING_SEVERITIES
            or not isinstance(fingerprint, str)
            or not fingerprint.strip()
            or not isinstance(finding.get("suppressed", False), bool)
        ):
            complete = False
        if finding.get("suppressed") is not True and finding["severity"] in (
            "medium",
            "unknown",
            "high",
            "critical",
        ):
            risk_count += 1

    return risk_count, complete


def _engine_evidence(engines, profile):
    if not isinstance(engines, list):
        return [], False
    required = PROFILE_ENGINES.get(profile)
    complete = True
    observed = set()
    failures = {}
    for entry in engines:
        if not isinstance(entry, dict) or entry.get("name") not in ENGINE_NAMES:
            complete = False
            continue
        name, status = entry["name"], entry.get("status")
        if not isinstance(entry.get("required"), bool) or status not in (
            "completed",
            *FAILED_STATUSES,
        ):
            complete = False
            continue
        if not entry["required"]:
            if required and name in required:
                complete = False
            continue
        observed.add(name)
        skipped, truncated = entry.get("skipped", []), entry.get("truncated", False)
        if not isinstance(skipped, list) or not isinstance(truncated, bool):
            complete = False
        if status == "completed" and (truncated is True or isinstance(skipped, list) and skipped):
            status = "partial"
        if status in FAILED_STATUSES:
            complete = False
            failures[name, status] = {"name": name, "status": status}
    return list(failures.values()), complete and required is not None and required <= observed


def scan_recovery(job):
    result = job.result if isinstance(job.result, dict) else {}
    risk_count, findings_valid = _finding_evidence(result.get("findings"))
    failures, engines_complete = _engine_evidence(result.get("engines"), job.profile)
    complete = result.get("coverage_complete") is True and findings_valid and engines_complete
    terminal = job.status in TERMINAL_STATUSES
    return {
        "requires_rescan": terminal and (job.status != "COMPLETED" or not complete),
        "risk_count": risk_count,
        "failed_engines": failures if terminal else [],
    }
