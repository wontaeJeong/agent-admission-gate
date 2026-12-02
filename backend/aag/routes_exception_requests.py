import hashlib
import json
import re
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select, text, update

from .auth import Actor, actor
from .db import audit, record
from .models import ExceptionRule, FindingExceptionRequest, Job, ScanExceptionApplication
from .notifications import conflict_insert
from .policy import FINDING_SEVERITIES, finding_fingerprint
from .review_workflow import current_actor
from .schemas import FindingExceptionDecision, FindingExceptionSubmission
from .service import owned_job
from .sources import validate_git_url

router = APIRouter(prefix="/api")
SHA256 = re.compile(r"[a-f0-9]{64}")
TRACE_LIMIT = 100


def valid_finding(item):
    if not isinstance(item, dict) or not all(
        isinstance(item.get(key), str) and item[key].strip()
        for key in ("engine", "rule", "title", "action")
    ):
        return False
    if not all(isinstance(item.get(key), str) for key in ("path", "evidence", "remediation")):
        return False
    if (
        "line" not in item
        or type(item.get("suppressed")) is not bool
        or item.get("severity") not in FINDING_SEVERITIES
    ):
        return False
    line = item["line"]
    # The Skill adapter historically preserves decimal line numbers as strings.
    if line is not None and not (
        (type(line) is int and line > 0)
        or (isinstance(line, str) and re.fullmatch(r"0*[1-9][0-9]*", line))
    ):
        return False
    return item.get("fingerprint") == finding_fingerprint(
        item["engine"], item["rule"], item["path"], line, item["title"]
    )


def evidence_digest(job, fingerprint, occurrence, settings):
    conflict = HTTPException(409, "The original scan has no valid matching finding")
    if (
        job.status != "COMPLETED"
        or not SHA256.fullmatch(job.content_hash or "")
        or not job.source.strip()
        or not job.source.isprintable()
        or len(job.source) > 2048
    ):
        raise conflict
    if job.source_type == "git":
        try:
            if (
                validate_git_url(job.source, settings.allowed_git_hosts, resolve=False)
                != job.source
            ):
                raise conflict
        except ValueError as exc:
            raise conflict from exc
    elif job.source_type != "upload" or "/" in job.source:
        raise conflict
    findings = job.result.get("findings") if isinstance(job.result, dict) else None
    if not isinstance(findings, list):
        raise conflict
    matches = 0
    selected = None
    for item in findings:
        if not valid_finding(item):
            raise conflict
        if item["fingerprint"] == fingerprint:
            if matches == occurrence:
                selected = item
            matches += 1
    if selected is None:
        raise conflict
    encoded = json.dumps(selected, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def request_records(s, requests, a):
    rows = list(requests)
    applied = defaultdict(list)
    rule_ids = [row.exception_id for row in rows if row.exception_id]
    if rule_ids:
        # Rank only scans visible to this actor, then cap each request independently.
        links = (
            select(
                ScanExceptionApplication.exception_id,
                Job.id,
                func.row_number()
                .over(
                    partition_by=ScanExceptionApplication.exception_id,
                    order_by=(Job.created_at.desc(), Job.id.desc()),
                )
                .label("position"),
            )
            .join(Job, Job.id == ScanExceptionApplication.job_id)
            .where(ScanExceptionApplication.exception_id.in_(rule_ids))
        )
        if not a.staff:
            links = links.where(Job.owner_id == a.id)
        ranked = links.subquery()
        for rule_id, scan_id in s.execute(
            select(ranked.c.exception_id, ranked.c.id)
            .where(ranked.c.position <= TRACE_LIMIT + 1)
            .order_by(ranked.c.position)
        ):
            applied[rule_id].append(scan_id)
    return [
        {
            **record(row, ("evidence_digest",)),
            "applied_scan_ids": applied[row.exception_id][:TRACE_LIMIT],
            "applied_truncated": len(applied[row.exception_id]) > TRACE_LIMIT,
        }
        for row in rows
    ]


@router.post("/scans/{job_id}/exception-requests", status_code=201)
def submit(
    job_id: str, data: FindingExceptionSubmission, request: Request, a: Actor = Depends(actor)
):
    a.interactive()
    with request.app.state.db.session.begin() as s:
        current_actor(s, a)
        job = owned_job(s, job_id, a)
        if job.owner_id != a.id:
            raise HTTPException(403, "Only the scan owner can request an exception")
        digest = evidence_digest(job, data.fingerprint, data.occurrence, request.app.state.settings)
        now = time.time()
        if not now < data.expires_at <= now + 90 * 86400:
            raise HTTPException(422, "Expiry must be in the future and within 90 days")
        row = s.scalar(
            conflict_insert(s, FindingExceptionRequest)
            .values(
                owner_id=a.id,
                origin_job_id=job.id,
                source=job.source,
                content_hash=job.content_hash,
                created_at=now,
                evidence_digest=digest,
                **data.model_dump(),
            )
            .on_conflict_do_nothing(
                index_elements=["origin_job_id", "fingerprint", "occurrence"],
                index_where=text("status = 'pending'"),
            )
            .returning(FindingExceptionRequest)
        )
        if row is None:
            raise HTTPException(409, "A request for this finding is already pending")
        audit(s, a.id, "exception.request", row.id, origin_job_id=job.id)
        return {
            **record(row, ("evidence_digest",)),
            "applied_scan_ids": [],
            "applied_truncated": False,
        }


@router.get("/scans/{job_id}/exception-requests")
def scan_requests(
    job_id: str,
    request: Request,
    fingerprint: str | None = Query(None, pattern=r"^[a-f0-9]{64}$"),
    occurrence: int | None = Query(None, ge=0, le=2**31 - 1),
    request_id: str | None = Query(None, pattern=r"^[A-Za-z0-9_-]{1,64}$"),
    a: Actor = Depends(actor),
):
    a.interactive()
    if (fingerprint is None) != (occurrence is None):
        raise HTTPException(422, "Provide both fingerprint and occurrence")
    with request.app.state.db.session() as s:
        owned_job(s, job_id, a)
        query = select(FindingExceptionRequest).where(
            FindingExceptionRequest.origin_job_id == job_id
        )
        if fingerprint is not None:
            query = query.where(
                FindingExceptionRequest.fingerprint == fingerprint,
                FindingExceptionRequest.occurrence == occurrence,
            )
        if request_id is not None:
            query = query.where(FindingExceptionRequest.id == request_id)
        rows = s.scalars(
            query.order_by(
                FindingExceptionRequest.created_at.desc(), FindingExceptionRequest.id.desc()
            ).limit(TRACE_LIMIT)
        )
        items = request_records(s, rows, a)
        origins = select(
            FindingExceptionRequest.exception_id,
            FindingExceptionRequest.id,
            FindingExceptionRequest.origin_job_id,
            FindingExceptionRequest.occurrence,
        ).join(Job, Job.id == FindingExceptionRequest.origin_job_id)
        if not a.staff:
            origins = origins.where(Job.owner_id == a.id)
        visible = origins.subquery()
        links = (
            select(
                ExceptionRule.id.label("exception_id"),
                ExceptionRule.fingerprint,
                visible.c.id.label("request_id"),
                visible.c.origin_job_id,
                visible.c.occurrence,
            )
            .join(
                ScanExceptionApplication, ScanExceptionApplication.exception_id == ExceptionRule.id
            )
            .outerjoin(visible, visible.c.exception_id == ExceptionRule.id)
            .where(ScanExceptionApplication.job_id == job_id)
            .order_by(ExceptionRule.id)
        )
        if fingerprint is not None:
            links = links.where(ExceptionRule.fingerprint == fingerprint)
        return {"requests": items, "applied": s.execute(links).mappings().all()}


@router.get("/admin/exception-requests")
def admin_requests(
    request: Request,
    request_id: str | None = Query(None, min_length=1, max_length=64),
    page: int = Query(1, ge=1, le=2**31 - 1),
    page_size: int = Query(25, ge=1, le=100),
    a: Actor = Depends(actor),
):
    a.admin()
    query = select(FindingExceptionRequest)
    if request_id:
        query = query.where(FindingExceptionRequest.id == request_id)
    with request.app.state.db.session() as s:
        total = s.scalar(select(func.count()).select_from(query.subquery()))
        rows = s.scalars(
            query.order_by(
                FindingExceptionRequest.created_at.desc(), FindingExceptionRequest.id.desc()
            )
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return {
            "items": request_records(s, rows, a),
            "total": total,
            "page": page,
            "page_size": page_size,
        }


@router.post("/admin/exception-requests/{request_id}/decision")
def decide(
    request_id: str, data: FindingExceptionDecision, request: Request, a: Actor = Depends(actor)
):
    a.admin()
    with request.app.state.db.session.begin() as s:
        if current_actor(s, a).role != "admin":
            raise HTTPException(403, "Current administrator required")
        # Acquire the decision atomically, then validate the evidence and time while
        # holding the row. A validation failure rolls the transition back.
        row = s.scalar(
            update(FindingExceptionRequest)
            .where(
                FindingExceptionRequest.id == request_id,
                FindingExceptionRequest.owner_id != a.id,
                FindingExceptionRequest.status == "pending",
            )
            .values(status=data.decision)
            .returning(FindingExceptionRequest)
        )
        if row is None:
            original = s.get(FindingExceptionRequest, request_id)
            if original is None:
                raise HTTPException(404, "Exception request not found")
            if original.owner_id == a.id:
                raise HTTPException(403, "Cannot decide your own exception request")
            raise HTTPException(409, "Exception request already decided")
        if data.decision == "approved":
            job = s.scalar(select(Job).where(Job.id == row.origin_job_id).with_for_update())
            if not job or (job.owner_id, job.source, job.content_hash) != (
                row.owner_id,
                row.source,
                row.content_hash,
            ):
                raise HTTPException(409, "Original scan scope has changed")
            if (
                evidence_digest(job, row.fingerprint, row.occurrence, request.app.state.settings)
                != row.evidence_digest
            ):
                raise HTTPException(409, "Original finding evidence has changed")
            if row.expires_at <= time.time():
                raise HTTPException(409, "Requested exception has expired")
            rule = ExceptionRule(
                source=row.source,
                content_hash=row.content_hash,
                fingerprint=row.fingerprint,
                expires_at=row.expires_at,
                reason=row.reason,
                created_by=a.id,
            )
            s.add(rule)
            s.flush()
            row.exception_id = rule.id
            audit(s, a.id, "exception.create", rule.id, request_id=row.id)
        row.decided_at, row.decided_by, row.decision_reason = time.time(), a.id, data.reason
        audit(
            s, a.id, "exception.decide", row.id, decision=row.status, exception_id=row.exception_id
        )
        return {
            **record(row, ("evidence_digest",)),
            "applied_scan_ids": [],
            "applied_truncated": False,
        }
