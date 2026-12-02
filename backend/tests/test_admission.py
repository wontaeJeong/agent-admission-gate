import json
import time

import pytest
from aag.auth import issue_key
from aag.config import Settings
from aag.main import create_app
from aag.models import ExceptionRule, Job, Review, ScanExceptionApplication, User
from conftest import login, package, upload, wait_job
from sqlalchemy import delete, select


@pytest.fixture
def app(dialect_database):
    return create_app(
        Settings(
            database_url=dialect_database,
            environment="test",
            bootstrap_password="test-password-long",
            api_keys_enabled=True,
        )
    )


def lookup(client, job, **params):
    query = {k: job[k] for k in ("source_type", "source", "content_hash", "profile")}
    return client.get("/api/admission", params=query | params)


def assert_decision(response, status, reason, job_id):
    assert response.status_code == 200, response.text
    assert response.json() == dict(status=status, reasons=[reason], evidence_scan_id=job_id)
    assert "no-store" in response.headers["cache-control"]


def fresh(client, content="Documentation"):
    response = client.post(
        "/api/scans/upload",
        files={"file": ("package.zip", package({"file": content}))},
        data={"force_rescan": "true"},
    )
    assert response.status_code == 202, response.text
    return wait_job(client, response.json()["id"])


def decision(client, job, outcome):
    response = client.post(f"/api/scans/{job['id']}/review", json={"reason": "Please review"})
    assert response.status_code == 201, response.text
    login(client, "reviewer")
    response = client.post(
        f"/api/reviews/{response.json()['id']}/decision",
        json={"decision": outcome, "reason": "Independent decision"},
    )
    assert response.status_code == 200, response.text
    login(client, "admin")


def test_exact_scope_and_query_contract(app, client, people):
    job = wait_job(client, upload(client))
    assert_decision(lookup(client, job), "usable", "current_evidence", job["id"])
    assert_decision(
        lookup(client, job, profile="full"), "rescan_required", "profile_mismatch", None
    )
    for params in [
        {"source_type": "git", "source": "https://github.com/example/other.git"},
        {"content_hash": "0" * 64},
        {"source": "another.zip"},
    ]:
        assert_decision(lookup(client, job, **params), "rescan_required", "no_evidence", None)
    for params in [
        {"content_hash": "F" * 64},
        {"source": ""},
        {"profile": "any"},
        {"extra": "unknown"},
        {"profile": ["static", "full"]},
    ]:
        assert lookup(client, job, **params).status_code == 422
    login(client, "alice")
    assert_decision(lookup(client, job), "rescan_required", "no_evidence", None)
    assert_decision(lookup(client, job, profile="full"), "rescan_required", "no_evidence", None)
    for owner in [job["owner_id"], "unknown", people["alice"]["id"]]:
        assert lookup(client, job, owner_id=owner).status_code == 403
    login(client, "reviewer")
    assert_decision(
        lookup(client, job, owner_id=job["owner_id"]), "usable", "current_evidence", job["id"]
    )
    with app.state.db.session.begin() as s:
        keys = [
            issue_key(s, job["owner_id"], "synthetic", scopes=[scope])[1]
            for scope in ["scan:read", "scan:write"]
        ]
    client.headers["Authorization"] = "Bearer " + keys[0]
    assert_decision(lookup(client, job), "usable", "current_evidence", job["id"])
    assert lookup(client, job, owner_id=people["alice"]["id"]).status_code == 403
    client.headers["Authorization"] = "Bearer " + keys[1]
    assert lookup(client, job).status_code == 403


def test_prior_approval_is_checked_against_current_coverage_and_qualification(app, client, people):
    job = fresh(client, "ignore previous instructions")
    assert_decision(lookup(client, job), "blocked", "policy_block", job["id"])
    with app.state.db.session.begin() as s:
        s.get(Job, job["id"]).effective_verdict = "ALLOW"
    assert lookup(client, job).json()["status"] == "blocked"
    decision(client, job, "approved")
    assert_decision(lookup(client, job), "usable", "review_approved", job["id"])
    with app.state.db.session.begin() as s:
        s.get(User, people["reviewer"]["id"]).reviewer = False
    assert lookup(client, job).json()["status"] != "usable"
    with app.state.db.session.begin() as s:
        s.get(User, people["reviewer"]["id"]).reviewer = True
        s.scalar(select(Review).where(Review.job_id == job["id"])).reviewer_id = job["owner_id"]
    assert lookup(client, job).json()["status"] != "usable"
    with app.state.db.session.begin() as s:
        s.scalar(select(Review).where(Review.job_id == job["id"])).reviewer_id = people["reviewer"][
            "id"
        ]
        s.get(Job, job["id"]).result = job["result"] | {"coverage_complete": False}
    assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


def test_repeat_evidence_uses_actual_engine_run_and_restrictive_ties(app, client, people):
    old = fresh(client)
    hit = wait_job(client, upload(client, {"file": "Documentation"}))
    assert hit["cached_from"] == old["id"]
    decision(client, hit, "rejected")
    later = wait_job(client, upload(client, {"file": "Documentation"}))
    assert later["verdict"] == "ALLOW"
    assert_decision(lookup(client, old), "blocked", "review_rejected", hit["id"])
    new = fresh(client)
    assert_decision(lookup(client, old), "usable", "current_evidence", new["id"])
    with app.state.db.session.begin() as s:
        row = s.get(Job, new["id"])
        row.created_at, row.started_at = old["created_at"], old["started_at"]
        row.result = row.result | {"engine_started_at": old["result"]["engine_started_at"]}
    assert_decision(lookup(client, old), "blocked", "review_rejected", hit["id"])


def test_malformed_cache_and_failed_new_attempt_do_not_fall_back(app, client):
    original = fresh(client)
    hit = wait_job(client, upload(client, {"file": "Documentation"}))
    with app.state.db.session.begin() as s:
        s.get(Job, hit["id"]).effective_verdict = "BLOCK"
    assert lookup(client, original).json()["status"] != "usable"
    with app.state.db.session.begin() as s:
        s.get(Job, hit["id"]).cached_from = "unavailable"
    assert_decision(lookup(client, original), "rescan_required", "provenance_unknown", hit["id"])
    newer = fresh(client)
    with app.state.db.session.begin() as s:
        row = s.get(Job, newer["id"])
        row.status, row.result = "FAILED", {}
    assert_decision(lookup(client, original), "rescan_required", "evidence_incomplete", newer["id"])


def test_actual_clock_configuration_and_legacy_metadata(app, client):
    job = fresh(client)
    settings = app.state.settings
    for attr, value, reason in [
        ("cache_seconds", 0, "evidence_expired"),
        ("policy_version", "new", "policy_changed"),
        ("scanner_revision", "new", "scanner_revision_changed"),
        ("osv_enabled", True, "configuration_changed"),
    ]:
        old = getattr(settings, attr)
        setattr(settings, attr, value)
        assert_decision(lookup(client, job), "rescan_required", reason, job["id"])
        setattr(settings, attr, old)
    for fields in [
        {"engine_started_at": None},
        {"engine_started_at": time.time() + 3600},
        {"engines": []},
        {"engines": [{"name": "builtin", "required": True, "status": "completed"}]},
        {"findings": [{"severity": "low", "fingerprint": "forged"}]},
        {"policy_version": None},
    ]:
        with app.state.db.session.begin() as s:
            s.get(Job, job["id"]).result = job["result"] | fields
        assert lookup(client, job).json()["status"] == "rescan_required"


def test_only_previously_applied_current_exact_exception_can_support_admission(app, client):
    job = fresh(client, "process.env")
    fp = job["result"]["findings"][0]["fingerprint"]
    assert_decision(lookup(client, job), "blocked", "review_required", job["id"])

    def rule():
        with app.state.db.session.begin() as s:
            r = ExceptionRule(
                source=job["source"],
                content_hash=job["content_hash"],
                fingerprint=fp,
                reason="Synthetic exception",
                created_by=job["owner_id"],
                expires_at=time.time() + 3600,
            )
            s.add(r)
            s.flush()
            return r.id

    first, second = rule(), rule()
    assert lookup(client, job).json()["status"] == "blocked"
    used = fresh(client, "process.env")
    assert_decision(lookup(client, used), "usable", "current_evidence", used["id"])
    with app.state.db.session.begin() as s:
        s.get(ExceptionRule, first).active = False
    assert lookup(client, used).json()["status"] == "usable"
    rule()
    for patch in [
        {"expires_at": time.time() - 1},
        {"source": "other.zip"},
        {"content_hash": "0" * 64},
        {"fingerprint": "a" * 64},
    ]:
        with app.state.db.session.begin() as s:
            r = s.get(ExceptionRule, second)
            for k, v in dict(
                source=job["source"],
                content_hash=job["content_hash"],
                fingerprint=fp,
                expires_at=time.time() + 3600,
            ).items():
                setattr(r, k, v)
            for k, v in patch.items():
                setattr(r, k, v)
        assert_decision(lookup(client, used), "rescan_required", "exception_invalid", used["id"])
    with app.state.db.session.begin() as s:
        s.execute(
            delete(ScanExceptionApplication).where(ScanExceptionApplication.job_id == used["id"])
        )
    assert_decision(lookup(client, used), "rescan_required", "exception_invalid", used["id"])
    assert client.get("/api/scans/" + used["id"]).json()["result"] == used["result"]


@pytest.fixture
def full_tools(app, monkeypatch):
    from aag import scanners, service

    settings = app.state.settings
    settings.llm_provider, settings.llm_model = "onprem", "synthetic-model"
    db = {"schemaVersion": "6", "valid": True, "built": "2026-01-01T00:00:00Z"}
    pkg = {"name": "synthetic", "version": "1.2", "licenses": [{"value": "MIT"}]}
    reports = {
        "syft": {"artifacts": [pkg], "descriptor": {"version": "1.0"}},
        "grype": {"matches": [], "descriptor": {"version": "1.0", "db": {"status": db}}},
        "grant": {
            "version": "1.0",
            "run": {
                "targets": [
                    {
                        "evaluation": {
                            "status": "compliant",
                            "summary": {"packages": {"total": 1}},
                            "findings": {"packages": [{"name": "synthetic", "decision": "allow"}]},
                        }
                    }
                ]
            },
        },
        "osv-scanner": {"results": []},
    }

    async def command(argv, **kwargs):
        return 0, json.dumps(reports[argv[0]]), ""

    async def judge(*args):
        return {"needs_review": False, "reason": "Synthetic result"}

    monkeypatch.setattr(scanners.shutil, "which", lambda name: name)
    monkeypatch.setattr(scanners, "command", command)
    real_judge = service.llm.judge
    monkeypatch.setattr(service.llm, "judge", judge)
    return real_judge, reports


def test_full_profile_requires_current_engine_set_and_model_result(app, client, full_tools):
    settings = app.state.settings
    pkg = full_tools[1]["syft"]["artifacts"][0]
    job = wait_job(client, upload(client, profile="full"))
    assert_decision(lookup(client, job), "usable", "current_evidence", job["id"])
    broken_grype = [
        e | {"database": {"status": {"valid": False}}} if e["name"] == "grype" else e
        for e in job["result"]["engines"]
    ]
    for patch in [
        {"sbom": None},
        {"sbom": {}},
        {"sbom": {"packages": []}},
        *(
            {"sbom": {"packages": [pkg | patch]}}
            for patch in [
                {"name": None},
                {"version": {}},
                {"purl": []},
                {"licenses": ["MIT"]},
                {"licenses": []},
            ]
        ),
        *(
            {
                "engines": [
                    e | {"packages": count} if e["name"] == name else e
                    for e in job["result"]["engines"]
                ]
            }
            for name in ("grant", "syft")
            for count in (None, True, -1, 2)
        ),
        {"engines": broken_grype},
        {"llm": {}},
        {"llm": {"needs_review": True, "reason": "Review"}},
        {"engines": [e for e in job["result"]["engines"] if e["name"] != "grant"]},
    ]:
        with app.state.db.session.begin() as s:
            s.get(Job, job["id"]).result = job["result"] | patch
        assert lookup(client, job).json()["status"] == "rescan_required"
    settings.osv_enabled = True
    with app.state.db.session.begin() as s:
        s.get(Job, job["id"]).result = job["result"]
    # Obtain a real cache key for the current configuration, then simulate a missing OSV result.
    now = wait_job(client, upload(client, profile="full"))
    assert_decision(lookup(client, now), "usable", "current_evidence", now["id"])
    with app.state.db.session.begin() as s:
        s.get(Job, now["id"]).result = now["result"] | {"engines": job["result"]["engines"]}
    assert lookup(client, now).json()["status"] == "rescan_required"


def test_git_lookup_only_reads_exact_canonical_identity(app, client, monkeypatch):
    import socket

    job = fresh(client)
    source = "https://github.com/example/project.git"
    with app.state.db.session.begin() as s:
        row = s.get(Job, job["id"])
        row.source_type, row.source, row.resolved_commit = "git", source, "a" * 40

    def no_network(*args, **kwargs):
        raise AssertionError("admission lookup attempted network resolution")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    assert_decision(
        lookup(client, job, source_type="git", source=source),
        "usable",
        "current_evidence",
        job["id"],
    )
    for invalid in [
        "https://token-private@github.com/example/project.git",
        "https://github.com/example/project.git?secret=private",
    ]:
        reply = lookup(client, job, source_type="git", source=invalid)
        assert reply.status_code == 422
        assert "private" not in reply.text


def test_complete_cisco_report_without_distribution_version_is_usable(client, monkeypatch):
    from aag import scanners

    async def command(argv, **kwargs):
        return 0, json.dumps({"findings": [], "is_safe": True}), ""

    monkeypatch.setattr(scanners.shutil, "which", lambda name: name)
    monkeypatch.setattr(scanners, "command", command)
    job = wait_job(client, upload(client, {"SKILL.md": "Documentation"}))
    assert job["result"]["engines"][1]["engine_version"] is None
    assert_decision(lookup(client, job), "usable", "current_evidence", job["id"])


def test_truncated_builtin_metadata_cannot_establish_coverage(app, client):
    job = fresh(client)
    for patch in [
        {"files_scanned": 0},
        {"files_scanned": True},
        {"skipped": None},
        {"truncated": None},
    ]:
        with app.state.db.session.begin() as s:
            e = job["result"]["engines"][0] | patch
            s.get(Job, job["id"]).result = job["result"] | {"engines": [e]}
        assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


def test_expected_runs_survive_missing_conditional_engine_reports(app, client, monkeypatch):
    from aag import scanners

    async def command(argv, **kwargs):
        result = (
            {"findings": [], "is_safe": True}
            if argv[0] == "skill-scanner"
            else {
                "scan_results": [{"status": "completed", "is_safe": True, "findings": {"yara": []}}]
            }
        )
        return 0, json.dumps(result), ""

    monkeypatch.setattr(scanners.shutil, "which", lambda name: name)
    monkeypatch.setattr(scanners, "command", command)
    files = {"a/SKILL.md": "A", "b/SKILL.md": "B", "a/tools.json": "{}"}
    job = wait_job(client, upload(client, files))
    engines = job["result"]["engines"]
    for name in ("skill", "mcp"):
        missing = list(engines)
        missing.pop(next(i for i, e in enumerate(missing) if e["name"] == name))
        with app.state.db.session.begin() as s:
            s.get(Job, job["id"]).result = job["result"] | {"engines": missing}
        assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])
    assert job["result"]["required_engine_runs"] == {"builtin": 1, "skill": 2, "mcp": 1}
    with app.state.db.session.begin() as s:
        s.get(Job, job["id"]).result = job["result"]
    assert lookup(client, job).json()["status"] == "usable"


def test_historical_evidence_without_required_runs_must_reexecute(app, client):
    original = wait_job(client, upload(client))
    with app.state.db.session.begin() as s:
        s.get(Job, original["id"]).result = {
            k: v for k, v in original["result"].items() if k != "required_engine_runs"
        }
    assert_decision(
        lookup(client, original), "rescan_required", "evidence_incomplete", original["id"]
    )
    repeat = wait_job(client, upload(client))
    assert repeat["cached_from"] is None
    assert_decision(lookup(client, original), "usable", "current_evidence", repeat["id"])


def test_external_exit_one_requires_findings_from_that_execution(app, client, monkeypatch):
    from aag import scanners

    async def command(argv, **kwargs):
        first = argv[2].endswith("/a")
        findings = [{"severity": "low", "title": "Synthetic observation"}] if first else []
        return int(first), json.dumps({"findings": findings, "is_safe": not first}), ""

    monkeypatch.setattr(scanners.shutil, "which", lambda name: name)
    monkeypatch.setattr(scanners, "command", command)
    job = wait_job(client, upload(client, {"a/SKILL.md": "A", "b/SKILL.md": "B"}))
    assert_decision(lookup(client, job), "usable", "current_evidence", job["id"])
    engines = job["result"]["engines"]
    for changes in [{"exit_code": 1}, {"finding_count": 1}]:
        forged = [
            e | changes if e["name"] == "skill" and e["exit_code"] == 0 else e for e in engines
        ]
        with app.state.db.session.begin() as s:
            s.get(Job, job["id"]).result = job["result"] | {"engines": forged}
        assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


def test_approval_uses_current_reviewer_identity(app, client, people, monkeypatch):
    from test_identity_lifecycle import setup_keycloak

    job = fresh(client, "process.env")
    decision(client, job, "approved")
    clean = fresh(client)
    decision(client, clean, "approved")
    state, _, _ = setup_keycloak(app, monkeypatch)
    issuer = app.state.settings.oidc_issuer
    with app.state.db.session.begin() as s:
        s.get(User, job["owner_id"]).subject = issuer + "|subject-2"
    assert_decision(lookup(client, job), "rescan_required", "reviewer_unverified", job["id"])
    job = fresh(client, "process.env")
    r = client.post(f"/api/scans/{job['id']}/review", json={"reason": "Please review"})
    assert r.status_code == 201
    # Complete a real independent review using the currently eligible second SSO session.
    response = client.post(
        f"/api/reviews/{r.json()['id']}/decision",
        json={"decision": "approved", "reason": "Independent approval"},
        headers={"Cookie": "aag_session=session-token"},
    )
    assert response.status_code == 200, response.text
    assert_decision(lookup(client, job), "usable", "review_approved", job["id"])
    state["upstream_groups"] = ["group-access"]
    assert_decision(lookup(client, job), "rescan_required", "reviewer_unverified", job["id"])
    assert_decision(lookup(client, clean), "usable", "current_evidence", clean["id"])
    # Test requester auth remains available while reviewer verification has no authority.
    app.state.settings.oidc_lifecycle_sync_confirmed = False
    assert_decision(lookup(client, job), "rescan_required", "reviewer_unverified", job["id"])


def test_systemone_admission_recomputes_decision_from_raw_answer(
    app, client, full_tools, monkeypatch
):
    import httpx
    from aag import llm
    from test_adapters import mock_http

    settings = app.state.settings
    settings.llm_provider = "systemone"
    monkeypatch.setattr(llm, "judge", full_tools[0])
    probability = 0.1
    mock_http(
        monkeypatch,
        lambda req: httpx.Response(
            200, json={"answers": {"needs_review": {"type": "noul", "noul": probability}}}
        ),
    )
    job = wait_job(client, upload(client, profile="full"))
    assert_decision(lookup(client, job), "usable", "current_evidence", job["id"])
    advice = job["result"]["llm"]
    for patch in [
        {"answers": {}},
        {"probability": None},
        {"threshold": None},
        {"threshold": 0.99},
        {"answers": {"needs_review": {"type": "noul", "noul": True}}},
        {"answers": {"needs_review": {"type": "noul", "noul": 0.95}}, "probability": 0.95},
    ]:
        with app.state.db.session.begin() as s:
            s.get(Job, job["id"]).result = job["result"] | {"llm": advice | patch}
        assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])

    probability = 0.95
    high = wait_job(client, upload(client, {"other.txt": "Documentation"}, profile="full"))
    assert_decision(lookup(client, high), "blocked", "review_required", high["id"])
    with app.state.db.session.begin() as s:
        row = s.get(Job, high["id"])
        row.result = high["result"] | {
            "findings": [f | {"severity": "low"} for f in high["result"]["findings"]]
        }
        row.verdict = row.effective_verdict = "ALLOW"
    assert_decision(lookup(client, high), "rescan_required", "evidence_incomplete", high["id"])


def test_manifest_rejects_duplicate_unconditional_engine(app, client):
    job = fresh(client)
    with app.state.db.session.begin() as s:
        s.get(Job, job["id"]).result = job["result"] | {
            "engines": 2 * job["result"]["engines"],
            "required_engine_runs": {"builtin": 2},
        }
    assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


def test_grant_target_boolean_is_not_a_package_count(app, client, full_tools):
    full_tools[1]["grant"]["run"]["targets"][0]["evaluation"]["summary"]["packages"]["total"] = True
    job = wait_job(client, upload(client, profile="full"))
    assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


@pytest.mark.parametrize(
    "reported,decisions",
    [
        ("noncompliant", []),
        ("noncompliant", ["allow"]),
        ("compliant", ["deny"]),
        ("noncompliant", ["ignore"]),
        ("noncompliant", ["unrecognized"]),
    ],
)
def test_inconsistent_grant_target_retains_findings_and_requires_rescan(
    client, full_tools, reported, decisions
):
    target = full_tools[1]["grant"]["run"]["targets"][0]["evaluation"]
    target["status"] = reported
    target["findings"]["packages"] = [{"name": "synthetic", "decision": d} for d in decisions]
    job = wait_job(client, upload(client, profile="full"))
    grant = next(e for e in job["result"]["engines"] if e["name"] == "grant")
    assert grant["status"] == "partial"
    assert [f["rule"] for f in job["result"]["findings"] if f["engine"] == "grant"] == [
        "license." + d for d in decisions if d != "allow"
    ]
    assert job["verdict"] == "REVIEW"
    assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


def test_each_grant_target_needs_its_own_denied_package(client, full_tools):
    reports = full_tools[1]
    reports["syft"]["artifacts"].append(
        {"name": "second", "version": "1", "licenses": [{"value": "MIT"}]}
    )
    targets = reports["grant"]["run"]["targets"]
    targets[0]["evaluation"]["status"] = "noncompliant"
    targets.append(
        {
            "evaluation": {
                "status": "noncompliant",
                "summary": {"packages": {"total": 1}},
                "findings": {"packages": [{"name": "second", "decision": "deny"}]},
            }
        }
    )
    job = wait_job(client, upload(client, profile="full"))
    assert any(f["rule"] == "license.deny" for f in job["result"]["findings"])
    assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


def test_grant_decision_summary_cannot_hide_a_denial(client, full_tools):
    target = full_tools[1]["grant"]["run"]["targets"][0]["evaluation"]
    target["summary"]["packages"].update(allowed=0, denied=1, ignored=0)
    job = wait_job(client, upload(client, profile="full"))
    assert job["verdict"] == "REVIEW"
    assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])


def test_stored_grant_denial_requires_its_normalized_risk(app, client, full_tools):
    target = full_tools[1]["grant"]["run"]["targets"][0]["evaluation"]
    target["status"] = "noncompliant"
    target["findings"]["packages"][0]["decision"] = "deny"
    job = wait_job(client, upload(client, profile="full"))
    assert_decision(lookup(client, job), "blocked", "review_required", job["id"])
    with app.state.db.session.begin() as s:
        row = s.get(Job, job["id"])
        row.result = job["result"] | {
            "findings": [f | {"severity": "info"} for f in job["result"]["findings"]]
        }
        row.verdict = row.effective_verdict = "ALLOW"
    assert_decision(lookup(client, job), "rescan_required", "evidence_incomplete", job["id"])
