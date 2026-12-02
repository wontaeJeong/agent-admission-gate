"""Read-only admission for one exact source snapshot under the current configuration."""

import time
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import or_, select

from .models import ExceptionRule, Job, Review, ScanExceptionApplication, User
from .policy import decide, valid_finding
from .scan_recovery import scan_recovery
from .scanners import ScannerContractError, report_versions
from .service import scan_cache_key
from .sources import validate_git_url

ReasonCode = Literal[
    "current_evidence",
    "review_approved",
    "review_rejected",
    "policy_block",
    "review_required",
    "no_evidence",
    "profile_mismatch",
    "evidence_incomplete",
    "evidence_expired",
    "policy_changed",
    "scanner_revision_changed",
    "configuration_changed",
    "exception_invalid",
    "provenance_unknown",
]


class Admission(BaseModel):
    status: Literal["usable", "rescan_required", "blocked"]
    reasons: list[ReasonCode]
    evidence_scan_id: str | None


def rescan(reason, job_id=None):
    return Admission(status="rescan_required", reasons=[reason], evidence_scan_id=job_id)


def valid_time(value, now):
    return type(value) in (int, float) and 0 < value <= now


def rank_attempt(row, now):
    if (
        row.cached_from is None
        and row.status == "COMPLETED"
        and all(
            valid_time(t, now)
            for t in (row.created_at, row.started_at, row.engine_start, row.completed_at)
        )
        and row.created_at <= row.started_at <= row.engine_start <= row.completed_at
    ):
        return row.engine_start
    # An undated original or orphan receipt cannot prove older evidence is still current.
    activity = [t for t in (row.created_at, row.started_at, row.completed_at) if t is not None]
    if not activity or not all(valid_time(t, now) for t in activity):
        return float("inf")
    return max(activity)


def engine_evidence(job, settings):
    if scan_recovery(job)["requires_rescan"]:
        return False
    findings, engines = job.result["findings"], job.result["engines"]
    observed = {e["name"] for e in engines}
    if not all(valid_finding(f) and f["engine"] in observed for f in findings):
        return False
    for engine in engines:
        name = engine["name"]
        if engine["required"] is not True or engine["status"] != "completed":
            return False
        db_applicable = name in ("grype", "osv")
        if engine.get("database_applicable") is not db_applicable:
            return False
        if name == "builtin":
            if (
                type(engine.get("files_scanned")) is not int
                or engine["files_scanned"] < 1
                or engine.get("truncated") is not False
                or engine.get("skipped") != []
            ):
                return False
        if name not in ("llm", "builtin"):
            if type(engine.get("exit_code")) is not int or engine["exit_code"] not in (0, 1):
                return False
        if name == "grype":
            try:
                versions = report_versions("grype", {"descriptor": {"db": engine.get("database")}})
            except ScannerContractError:
                return False
            if not versions["database_version"] or versions["database_version"] != engine.get(
                "database_version"
            ):
                return False
        # Cisco can run outside a versioned distribution and OSV reports no DB/build version.
        # The scanner_revision binds these tools; a missing engine run is still incomplete.
        if name not in ("llm", "skill", "mcp", "osv") and not nonempty(
            engine.get("engine_version")
        ):
            return False
    if job.profile == "static":
        return observed <= {"builtin", "skill", "mcp"}
    advice = job.result.get("llm")
    return (
        settings.llm_provider != "disabled"
        and (("osv" in observed) == settings.osv_enabled)
        and isinstance(advice, dict)
        and type(advice.get("needs_review")) is bool
        and isinstance(advice.get("reason"), str)
        and advice["needs_review"]
        == any(f["engine"] == "llm" and f["rule"] == "advisory.review" for f in findings)
        and (
            settings.llm_provider != "systemone"
            or advice.get("runtime") == settings.systemone_runtime
        )
    )


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def exceptions_current(s, job, now):
    suppressed = {f["fingerprint"] for f in job.result["findings"] if f["suppressed"]}
    if not suppressed:
        return True
    active = s.scalars(
        select(ExceptionRule.fingerprint)
        .join(ScanExceptionApplication, ScanExceptionApplication.exception_id == ExceptionRule.id)
        .where(
            ScanExceptionApplication.job_id == job.id,
            ExceptionRule.source == job.source,
            ExceptionRule.content_hash == job.content_hash,
            ExceptionRule.active.is_(True),
            ExceptionRule.expires_at > now,
        )
    )
    return suppressed.issubset(active)


def evidence_problem(s, job, settings, now, engine_start):
    result = job.result
    if job.status != "COMPLETED" or not isinstance(result, dict):
        return "evidence_incomplete"
    started = result.get("engine_started_at")
    if not all(
        valid_time(t, now) for t in (started, job.created_at, job.started_at, job.completed_at)
    ):
        return "provenance_unknown"
    if not (job.created_at <= job.started_at <= job.completed_at and started <= job.completed_at):
        return "provenance_unknown"
    if (job.cached_from is None and started < job.started_at) or started != engine_start:
        return "provenance_unknown"
    if started <= now - settings.cache_seconds:
        return "evidence_expired"
    for field, reason in (
        ("policy_version", "policy_changed"),
        ("scanner_revision", "scanner_revision_changed"),
    ):
        if not nonempty(result.get(field)):
            return "provenance_unknown"
        if result[field] != getattr(settings, field):
            return reason
    if not job.cache_key:
        return "provenance_unknown"
    if job.cache_key != scan_cache_key(job.content_hash, job.profile, settings):
        return "configuration_changed"
    if not engine_evidence(job, settings):
        return "evidence_incomplete"
    if not exceptions_current(s, job, now):
        return "exception_invalid"
    if job.verdict != decide(result["findings"], result["engines"]):
        return "evidence_incomplete"
    return None


def assess(s, job, review, reviewer_qualified, settings, now, engine_start):
    if review and review.status == "rejected":
        return Admission(status="blocked", reasons=["review_rejected"], evidence_scan_id=job.id)
    if problem := evidence_problem(s, job, settings, now, engine_start):
        return rescan(problem, job.id)
    if review and review.status == "approved" and job.cached_from is None:
        if (
            review.requester_id == job.owner_id
            and review.reviewer_id != job.owner_id
            and review.workflow_state == "closed"
            and reviewer_qualified
            and valid_time(review.decided_at, now)
            and review.decided_at >= job.completed_at
            and job.effective_verdict == "ALLOW"
        ):
            return Admission(status="usable", reasons=["review_approved"], evidence_scan_id=job.id)
    if job.verdict == "BLOCK":
        return Admission(status="blocked", reasons=["policy_block"], evidence_scan_id=job.id)
    if job.verdict == "REVIEW" or review:
        return Admission(status="blocked", reasons=["review_required"], evidence_scan_id=job.id)
    if job.effective_verdict != "ALLOW":
        return rescan("evidence_incomplete", job.id)
    return Admission(status="usable", reasons=["current_evidence"], evidence_scan_id=job.id)


def restrictiveness(result):
    # For equivalent evidence prefer explicit human rejection, then stable reason and ID.
    return (
        {"blocked": 0, "rescan_required": 1, "usable": 2}[result.status],
        result.reasons != ["review_rejected"],
        result.reasons,
        result.evidence_scan_id,
    )


def current_admission(s, actor, settings, source_type, source, content_hash, profile, owner_id):
    actor.scope("scan:read")
    if owner_id is not None and (actor.key_id or not actor.staff):
        raise HTTPException(403, "Interactive staff session required for owner selection")
    if (
        not source.strip()
        or not source.isprintable()
        or (source_type == "upload" and "/" in source)
    ):
        raise HTTPException(422, "Invalid source identity")
    if source_type == "git":
        try:
            canonical = validate_git_url(source, settings.allowed_git_hosts, resolve=False)
        except ValueError:
            raise HTTPException(422, "Invalid source identity") from None
        if canonical != source:
            raise HTTPException(422, "Use the canonical stored source identity")

    # Evaluate jobs, reviews and live exceptions against the same database snapshot.
    if s.get_bind().dialect.name == "postgresql":
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    else:
        s.connection().exec_driver_sql("BEGIN")
    exact = (
        Job.owner_id == (owner_id or actor.id),
        Job.source_type == source_type,
        Job.source == source,
        Job.content_hash == content_hash,
    )
    scope = (*exact, Job.profile == profile)
    now = time.time()
    rows = s.execute(
        select(
            Job.id,
            Job.cached_from,
            Job.status,
            Job.created_at,
            Job.started_at,
            Job.completed_at,
            # JSON_QUOTE on SQLite rounds timestamps; -> preserves the stored JSON number.
            Job.result.op("->")("engine_started_at").label("engine_start"),
        ).where(*scope)
    ).all()
    if not rows:
        other = s.scalar(select(Job.id).where(*exact).limit(1))
        return rescan("profile_mismatch" if other else "no_evidence")
    originals = {r.id for r in rows if r.cached_from is None}
    ranked = [(rank_attempt(r, now), r) for r in rows if r.cached_from not in originals]
    latest = max(rank for rank, _ in ranked)
    outcomes = []
    for rank, row in ranked:
        if rank != latest:
            continue
        if row.cached_from is not None:
            outcomes.append(rescan("provenance_unknown", row.id))
            continue
        group = (
            select(Job, Review, User.active & User.reviewer)
            .outerjoin(Review, Review.job_id == Job.id)
            .outerjoin(User, User.id == Review.reviewer_id)
            .where(*scope, or_(Job.id == row.id, Job.cached_from == row.id))
        )
        for job, review, qualified in s.execute(group.execution_options(yield_per=16)):
            result = assess(s, job, review, qualified, settings, now, row.engine_start)
            if job.id == row.id or result.status != "usable":
                outcomes.append(result)
    return min(outcomes, key=restrictiveness)
