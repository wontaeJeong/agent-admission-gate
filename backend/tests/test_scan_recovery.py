"""Persisted recovery evidence, independent approval and engine-impact search."""

from aag.auth import issue_key
from aag.models import Job, Review
from aag.policy import finding
from aag.return_paths import normalize_return_to
from test_review_claims import workflow as workflow


def engine(name="builtin", status="completed", **values):
    return {"name": name, "status": status, "required": True, **values}


def result(engines, findings=None, complete=True):
    return {"coverage_complete": complete, "engines": engines, "findings": findings or []}


def session(actor):
    return {"Cookie": "aag_session=" + actor}


def test_scan_and_review_keep_risk_independent_from_coverage(workflow):
    app, client, call = workflow
    risks = [
        finding("builtin", "rule", severity, "Synthetic")
        for severity in ("high", "critical", "unknown", "medium", "low", "info", "negligible")
    ] + [finding("builtin", "rule", "high", "Suppressed") | {"suppressed": True}]
    failures = [engine(), engine("grype", "timeout", error="private diagnostic")]
    for engines, findings, failed in [
        (failures, [], [{"name": "grype", "status": "timeout"}]),
        (failures, risks, [{"name": "grype", "status": "timeout"}]),
        ([engine()], risks, []),
    ]:
        stored = result(engines, findings)
        with app.state.db.session.begin() as s:
            s.get(Job, "job").result = stored
        expected = {
            "risk_count": 4 if findings else 0,
            "requires_rescan": bool(failed),
            "failed_engines": failed,
        }
        job = client.get("/api/scans/job", headers=session("owner")).json()
        review = client.get("/api/reviews/review", headers=session("one")).json()
        row = client.get("/api/reviews", headers=session("one")).json()["items"][0]
        assert job["recovery"] == row["recovery"] == review["job"]["recovery"] == expected
        assert row["source_type"] == "upload"
        decision = call("one", "decision", decision="approved", reason="Reviewed evidence")
        assert decision.status_code == (409 if failed else 200)
        with app.state.db.session() as s:
            j, r = s.get(Job, "job"), s.get(Review, "review")
            assert j.verdict == "REVIEW" and j.result == stored
            assert j.effective_verdict == ("REVIEW" if failed else "ALLOW")
            assert (r.status, r.revision) == (("pending", 1) if failed else ("approved", 2))


def test_incomplete_evidence_cannot_be_approved(workflow):
    app, client, call = workflow
    for stored in (
        result([engine()], [finding("builtin", "rule", "unexpected", "Synthetic")]),
        result([engine()], [finding("builtin", "rule", "  ", "Synthetic")]),
        result(
            [engine()], [finding("builtin", "rule", "low", "Synthetic") | {"fingerprint": None}]
        ),
        {"coverage_complete": True},
        result([]),
        result([engine(required=False)]),
        result([engine(), None]),
        result([engine(status="other-private-status")]),
        result([engine()], [None]),
        result([engine()], [{"severity": ["high"]}]),
        result([engine()], complete=False),
        result([engine(truncated=True)]),
        result([engine(skipped=["private/file"])]),
    ):
        with app.state.db.session.begin() as s:
            s.get(Job, "job").result = stored
        decision = call("one", "decision", decision="approved", reason="Reviewed evidence")
        assert decision.status_code == 409, stored
        projected = client.get("/api/scans/job", headers=session("owner")).json()["recovery"]
        assert projected["requires_rescan"] is True
        assert "private" not in str(projected)
    with app.state.db.session.begin() as s:
        job = s.get(Job, "job")
        job.profile = "full"
        job.result = result([engine()])
    assert (
        call("one", "decision", decision="approved", reason="Incomplete profile").status_code == 409
    )
    assert (
        client.get("/api/scans/job", headers=session("owner")).json()["recovery"]["failed_engines"]
        == []
    )


def test_failed_engine_scope_before_count_and_pagination(workflow):
    app, client, _ = workflow
    with app.state.db.session.begin() as s:
        _, key = issue_key(s, "ops", "synthetic")
        for ordinal, (id, owner, status, engines) in enumerate(
            [
                (
                    "own",
                    "owner",
                    "COMPLETED",
                    [engine("grype", "failed"), engine("grype", "failed")],
                ),
                ("partial", "other", "COMPLETED", [engine("grype", skipped=["one"])]),
                ("failed", "owner", "FAILED", [engine("grype", "unavailable")]),
                ("optional", "other", "COMPLETED", [engine("grype", "failed", required=False)]),
                (
                    "invalid",
                    "owner",
                    "COMPLETED",
                    ["no JSON", 42, engine("grype", required="true")],
                ),
                ("unreported", "owner", "COMPLETED", None),
                ("object", "owner", "COMPLETED", {"fake": engine("grype", "failed")}),
                ("running", "other", "RUNNING", [engine("grype", "failed")]),
                ("clean", "owner", "COMPLETED", [engine("grype", skipped=[], truncated=False)]),
            ]
        ):
            s.add(
                Job(
                    id=id,
                    owner_id=owner,
                    status=status,
                    profile="full",
                    source=id + ".zip",
                    source_type="upload",
                    result=result(engines),
                    created_at=ordinal + 1,
                )
            )

    def page(actor, **params):
        return client.get(
            "/api/scans", headers=session(actor), params={"failed_engine": "grype", **params}
        )

    for index, id in enumerate(["failed", "partial", "own"], 1):
        body = page("ops", scope="all", page_size=1, page=index).json()
        assert body["total"] == 3
        assert [row["id"] for row in body["items"]] == [id]
    assert page("ops", scope="review").status_code == 403
    assert page("one", scope="review").json()["total"] == 0
    assert page("other", scope="all").status_code == 403
    assert page("other").json()["total"] == 1
    assert page("owner", q="own", status="COMPLETED").json()["total"] == 1
    assert (
        client.get(
            "/api/scans?failed_engine=grype", headers={"Authorization": "Bearer " + key}
        ).json()["total"]
        == 0
    )
    assert page("ops", failed_engine="made-up-engine").status_code == 422
    for id, rescan, failures in [
        ("partial", True, [{"name": "grype", "status": "partial"}]),
        ("own", True, [{"name": "grype", "status": "failed"}]),
        ("running", False, []),
        ("unreported", True, []),
        ("object", True, []),
        ("failed", True, [{"name": "grype", "status": "unavailable"}]),
    ]:
        assert client.get("/api/scans/" + id, headers=session("ops")).json()["recovery"] == {
            "risk_count": 0,
            "requires_rescan": rescan,
            "failed_engines": failures,
        }


def test_jobs_engine_filter_saved_view_and_login_return(workflow):
    _, client, _ = workflow
    destination = "/jobs?scope=all&failed_engine=grype"
    assert normalize_return_to(destination) == destination
    assert normalize_return_to("/jobs?failed_engine=unknown") == "/jobs"
    response = client.post(
        "/api/saved-views",
        headers={**session("ops"), "Origin": "http://localhost:8000", "X-AAG-Account": "ops"},
        json={
            "name": "Grype",
            "resource": "jobs",
            "filters": {"version": 1, "failed_engine": "grype"},
        },
    )
    assert response.status_code == 201
    assert response.json()["filters"]["failed_engine"] == "grype"
