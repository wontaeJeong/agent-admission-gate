"""Operator lookup of historically allowed inventory and explicit owner requests."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from .auth import Actor, actor
from .db import audit
from .identity_lifecycle import assert_identity_epoch
from .models import Job, SBOMRescanRequest, User
from .notifications import conflict_insert, emit_resource_notification
from .sbom_impact import coordinate, impact_query, inventory_v1

router = APIRouter(prefix="/api")
Page = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


class RescanCoordinate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    package: str = Field(min_length=1, max_length=1024)
    version: str = Field(min_length=1, max_length=256)


def checked_coordinate(package, version):
    try:
        return coordinate(package, version)
    except ValueError:
        raise HTTPException(
            422, "Provide a versionless base Package URL and an exact version"
        ) from None


def same_account(request, a):
    expected = request.headers.get("x-aag-account")
    if (expected is not None or request.method == "POST") and expected != a.id:
        raise HTTPException(409, "Account changed; reopen the view")


def paged(s, query, ordering, page, page_size):
    total = s.scalar(select(func.count()).select_from(query.subquery()))
    rows = s.execute(query.order_by(*ordering).offset((page - 1) * page_size).limit(page_size))
    return {"items": list(rows.mappings()), "total": total, "page": page, "page_size": page_size}


@router.get("/admin/sbom-impact")
def sbom_impact(
    request: Request,
    package: str = Query(min_length=1, max_length=1024),
    version: str = Query(min_length=1, max_length=256),
    page: Page = 1,
    page_size: PageSize = 25,
    a: Actor = Depends(actor),
):
    a.admin()
    same_account(request, a)
    _, digest = checked_coordinate(package, version)
    with request.app.state.db.session() as s:
        return paged(
            s, impact_query(digest), [Job.created_at.desc(), Job.id.desc()], page, page_size
        )


@router.post("/admin/sbom-impact/{job_id}/request-rescan")
def request_sbom_rescan(
    job_id: str, data: RescanCoordinate, request: Request, a: Actor = Depends(actor)
):
    a.admin()
    same_account(request, a)
    package, digest = checked_coordinate(data.package, data.version)
    db = request.app.state.db
    with db.lifecycle_lock, db.session.begin() as s:
        if s.get_bind().dialect.name == "sqlite":
            s.connection().exec_driver_sql("BEGIN IMMEDIATE")
        assert_identity_epoch(db, a.identity_subject, a.identity_epoch)
        active_admin = select(User.id).where(
            User.id == a.id, User.role == "admin", User.active.is_(True)
        )
        if s.scalar(active_admin.with_for_update(read=True)) is None:
            raise HTTPException(403, "Active administrator required")
        job = s.scalar(select(Job).where(Job.id == job_id).with_for_update())
        if job is None:
            raise HTTPException(404, "Scan not found")
        complete, matches = inventory_v1(job.result) if job.profile == "full" else (False, set())
        if (
            job.status != "COMPLETED"
            or job.effective_verdict != "ALLOW"
            or (complete and digest not in matches)
        ):
            raise HTTPException(
                409, {"code": "impact_changed", "message": "Scan is no longer affected or unknown"}
            )
        inserted = s.scalar(
            conflict_insert(s, SBOMRescanRequest)
            .values(
                job_id=job_id,
                coordinate_digest=digest,
                package=package,
                version=data.version,
                requested_by=a.id,
            )
            .on_conflict_do_nothing(index_elements=["job_id", "coordinate_digest"])
            .returning(SBOMRescanRequest.job_id)
        )
        if inserted is None:
            return {"created": False, "notified": False}
        notified = emit_resource_notification(
            s,
            "scan.rescan_requested",
            "scan",
            job.id,
            {job.owner_id},
            f"sbom.rescan:{job.id}:{digest}",
        )
        audit(
            s,
            a.id,
            "sbom.rescan_requested",
            job.id,
            owner_id=job.owner_id,
            coordinate_digest=digest,
            notified=bool(notified),
        )
        return {"created": True, "notified": bool(notified)}


@router.get("/scans/{job_id}/sbom-rescan-requests")
def scan_rescan_requests(
    job_id: str,
    request: Request,
    page: Page = 1,
    page_size: PageSize = 25,
    a: Actor = Depends(actor),
):
    a.scope("scan:read")
    same_account(request, a)
    with request.app.state.db.session() as s:
        scope = select(Job.id).where(Job.id == job_id)
        if a.key_id or not a.staff:
            scope = scope.where(Job.owner_id == a.id)
        if s.scalar(scope) is None:
            raise HTTPException(404, "Scan not found")
        rows = select(
            SBOMRescanRequest.package, SBOMRescanRequest.version, SBOMRescanRequest.created_at
        ).where(SBOMRescanRequest.job_id.in_(scope))
        return paged(
            s,
            rows,
            [SBOMRescanRequest.created_at.desc(), SBOMRescanRequest.coordinate_digest],
            page,
            page_size,
        )
