import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from aag.auth import digest, issue_key
from aag.config import Settings
from aag.main import create_app
from aag.models import (
    Audit,
    ExceptionRule,
    FindingExceptionRequest,
    Job,
    ScanExceptionApplication,
    Session,
    User,
)
from conftest import package, wait_job
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session as OrmSession


@pytest.fixture(params=["sqlite", "postgresql"])
def database(request, tmp_path):
    if request.param == "sqlite":
        yield "sqlite:///" + str(tmp_path / "exceptions.db")
        return
    url = os.environ.get("AAG_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Set AAG_TEST_POSTGRES_URL to owned synthetic PostgreSQL")
    schema = "aag_ex_" + uuid.uuid4().hex
    db = create_engine(url)
    with db.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        yield url + "?options=-csearch_path%3D" + schema
    finally:
        with db.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        db.dispose()


@pytest.fixture
def workflow(database):
    app = create_app(
        Settings(
            environment="test",
            database_url=database,
            public_url="http://localhost:8000",
            api_keys_enabled=True,
        )
    )
    with TestClient(app, base_url="http://localhost:8000") as client:
        with app.state.db.session.begin() as s:
            for name, role, reviewer in [
                ("owner", "admin", True),
                ("admin2", "admin", True),
                ("other", "user", False),
                ("reviewer", "user", True),
            ]:
                s.add(
                    User(id=name, subject="local:" + name, name=name, role=role, reviewer=reviewer)
                )
                s.flush()
                s.add(Session(digest=digest(name), user_id=name, expires_at=time.time() + 86400))
            _, token = issue_key(s, "owner", "synthetic")

        def call(method, path, name="owner", **kwargs):
            headers = {"Origin": "http://localhost:8000"}
            if name == "key":
                headers["Authorization"] = "Bearer " + token
            else:
                headers["Cookie"] = "aag_session=" + name
            return client.request(method, path, headers=headers, **kwargs)

        def scan(name="owner", filename="same.zip", content="process.env"):
            response = call(
                "POST",
                "/api/scans/upload",
                name,
                files={"file": (filename, package({"sample.txt": content}))},
            )
            assert response.status_code == 202, response.text
            return wait_job(
                client, response.json()["id"], headers={"Cookie": "aag_session=" + name}
            )

        yield app.state.db, call, scan


def endpoint(job):
    return "/api/scans/" + job["id"] + "/exception-requests"


def payload(job):
    return dict(
        fingerprint=job["result"]["findings"][0]["fingerprint"],
        occurrence=0,
        reason="  Synthetic reason  ",
        expires_at=time.time() + 3600,
    )


ADMIN = "/api/admin/exception-requests"
APPROVE = {"decision": "approved", "reason": "Accepted evidence"}


def test_lifecycle_and_immutable_cross_owner_links(workflow):
    db, call, scan = workflow
    # Origin belongs to a non-staff owner. The first cached rescan precedes approval.
    original = scan("other")
    path = endpoint(original)
    data = payload(original)
    created = call("POST", path, "other", json=data)
    assert created.status_code == 201, created.text
    req = created.json()
    assert req["reason"] == "Synthetic reason"
    assert (req["source"], req["content_hash"], req["owner_id"]) == (
        "same.zip",
        original["content_hash"],
        "other",
    )
    assert req["status"] == "pending" and req["exception_id"] is None
    early = scan("other")
    assert early["verdict"] == original["verdict"] == "REVIEW"
    assert call("POST", path, "other", json=data).status_code == 409
    decision = ADMIN + "/" + req["id"] + "/decision"
    assert call("POST", decision, "reviewer", json=APPROVE).status_code == 403
    approved = call("POST", decision, json=APPROVE)
    assert approved.status_code == 200
    assert approved.json()["decided_by"] == "owner"
    rule_id = approved.json()["exception_id"]
    # A second, manual matching rule must be traced independently.
    manual = call(
        "POST",
        "/api/admin/allowlist",
        json={
            k: v
            for k, v in {
                **data,
                "content_hash": original["content_hash"],
                "source": "same.zip",
            }.items()
            if k != "occurrence"
        },
    ).json()["id"]
    rules = {r["id"]: r["request_id"] for r in call("GET", "/api/admin/allowlist").json()}
    assert rules == {rule_id: req["id"], manual: None}
    later = scan("other")
    assert later["cached_from"] == original["id"] and later["verdict"] == "ALLOW"
    foreign = scan()
    assert foreign["verdict"] == "ALLOW"
    assert scan("other", filename="different.zip")["verdict"] == "REVIEW"
    assert scan("other", content="process.env changed")["verdict"] == "REVIEW"
    for past in [original, early]:
        assert call("GET", endpoint(past), "other").json()["applied"] == []
        stored = call("GET", "/api/scans/" + past["id"], "other").json()
        assert stored["verdict"] == "REVIEW" and stored["result"] == past["result"]
    links = call("GET", endpoint(later), "other").json()["applied"]
    assert {link["exception_id"] for link in links} == {rule_id, manual}
    assert next(link for link in links if link["exception_id"] == rule_id) == dict(
        exception_id=rule_id,
        fingerprint=data["fingerprint"],
        request_id=req["id"],
        origin_job_id=original["id"],
        occurrence=0,
    )
    assert next(link for link in links if link["exception_id"] == manual)["origin_job_id"] is None
    assert call("GET", path, "other").json()["requests"][0]["applied_scan_ids"] == [later["id"]]
    assert set(
        call("GET", ADMIN, params={"request_id": req["id"]}).json()["items"][0]["applied_scan_ids"]
    ) == {later["id"], foreign["id"]}
    assert call("GET", ADMIN, params={"request_id": "missing"}).json()["total"] == 0
    call("DELETE", "/api/admin/allowlist/" + rule_id)
    call("DELETE", "/api/admin/allowlist/" + manual)
    assert scan("other")["verdict"] == "REVIEW"
    assert call("GET", endpoint(later), "other").json()["applied"] == links
    with db.session() as s:
        audits = list(s.scalars(select(Audit).where(Audit.target_id.in_([req["id"], rule_id]))))
        assert {a.action for a in audits} >= {
            "exception.request",
            "exception.decide",
            "exception.create",
        }
        assert all(
            "Synthetic reason" not in str(a.details) and "Accepted evidence" not in str(a.details)
            for a in audits
        )


def race(call):
    barrier = Barrier(2)

    def invoke(_):
        barrier.wait(timeout=10)
        return call()

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(invoke, range(2)))


def test_authorization_races_and_rejection(workflow):
    db, call, scan = workflow
    original = scan()
    p, data = endpoint(original), payload(original)
    for method, path, body in [
        ("GET", p, None),
        ("POST", p, data),
        ("GET", ADMIN, None),
        ("POST", ADMIN + "/missing/decision", APPROVE),
    ]:
        assert call(method, path, "key", json=body).status_code == 403
    assert call("GET", p, "other").status_code == 404
    assert call("POST", p, "other", json=data).status_code == 404
    assert call("GET", p, "reviewer").status_code == 200
    assert call("POST", p, "reviewer", json=data).status_code == 403
    assert call("GET", ADMIN, "reviewer").status_code == 403
    created = race(lambda: call("POST", p, json=data))
    assert sorted(r.status_code for r in created) == [201, 409]
    req = next(r.json() for r in created if r.status_code == 201)
    decision = ADMIN + "/" + req["id"] + "/decision"
    assert call("POST", decision, json=APPROVE).status_code == 403
    decided = race(lambda: call("POST", decision, "admin2", json=APPROVE))
    assert sorted(r.status_code for r in decided) == [200, 409]
    other_scan = scan("other")
    applied = call("GET", endpoint(other_scan), "other").json()["applied"][0]
    assert applied["exception_id"] == next(
        r.json()["exception_id"] for r in decided if r.status_code == 200
    )
    assert all(applied[k] is None for k in ["origin_job_id", "request_id", "occurrence"])
    req2 = call("POST", p, json=data).json()
    rejected = call(
        "POST",
        ADMIN + "/" + req2["id"] + "/decision",
        "admin2",
        json={"decision": "rejected", "reason": "Insufficient evidence"},
    )
    assert rejected.json()["status"] == "rejected" and rejected.json()["exception_id"] is None
    with db.session() as s:
        assert len(s.scalars(select(ExceptionRule)).all()) == 1


def test_historical_evidence_expiry_and_occurrence(workflow, monkeypatch):
    db, call, scan = workflow
    job = scan()
    p, data = endpoint(job), payload(job)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now)
    for change in [
        {"fingerprint": "F" * 64},
        {"occurrence": 1},
        {"occurrence": True},
        {"source": "forged"},
        {"content_hash": "a" * 64},
        {"reason": "    a  "},
        {"expires_at": now},
        {"expires_at": now + 90 * 86400 + 0.01},
    ]:
        assert call("POST", p, json={**data, **change}).status_code in (409, 422)
    original = job["result"]["findings"][0]

    def change_job(**changes):
        with db.session.begin() as s:
            row = s.get(Job, job["id"])
            for field, value in changes.items():
                setattr(row, field, value)

    for name, value in [
        ("status", "FAILED"),
        ("content_hash", "Z" * 64),
        ("source", ""),
        ("result", {"findings": [None, original]}),
        ("result", {"findings": [{"fingerprint": data["fingerprint"]}]}),
        ("result", {"findings": {}}),
    ]:
        change_job(**{name: value})
        assert call("POST", p, json=data).status_code == 409
        change_job(**{name: job[name]})
    change_job(result={"findings": [original, original]})
    created = call("POST", p, json={**data, "occurrence": 1, "expires_at": now + 90 * 86400})
    assert created.status_code == 201
    decision = ADMIN + "/" + created.json()["id"] + "/decision"
    # Duplicate fingerprints can have different evidence. Replacing the selected
    # occurrence must invalidate the pending request even if the scope still matches.
    change_job(result={"findings": [original, {**original, "evidence": "changed evidence"}]})
    assert call("POST", decision, "admin2", json=APPROVE).status_code == 409
    change_job(result=job["result"])
    assert call("POST", decision, "admin2", json=APPROVE).status_code == 409
    change_job(result={"findings": [original, original]}, content_hash="0" * 64)
    assert call("POST", decision, "admin2", json=APPROVE).status_code == 409
    change_job(content_hash=job["content_hash"])
    monkeypatch.setattr(time, "time", lambda: now + 3600)
    # Keep the synthetic login session valid through the new decision time.
    second = call("POST", p, json={**data, "expires_at": now + 3601}).json()
    monkeypatch.setattr(time, "time", lambda: now + 3601)
    assert (
        call("POST", ADMIN + "/" + second["id"] + "/decision", "admin2", json=APPROVE).status_code
        == 409
    )
    with db.session() as s:
        assert s.scalar(select(ExceptionRule)) is None


def test_migration_preserves_existing_schema_without_fabricating_links(database):
    def migrate(direction, target):
        subprocess.run(
            [sys.executable, "-m", "alembic", direction, target],
            env={**os.environ, "AAG_DATABASE_URL": database},
            check=True,
            capture_output=True,
        )

    db = create_engine(database)
    try:
        migrate("upgrade", "a601a601a601")
        with OrmSession(db) as session, session.begin():
            session.add(User(id="user", subject="local:user", name="user"))
            session.flush()
            session.add(
                Job(
                    id="legacy",
                    owner_id="user",
                    source="old.zip",
                    source_type="upload",
                    profile="static",
                    status="COMPLETED",
                    content_hash="a" * 64,
                    result={"findings": [{"fingerprint": "b" * 64, "suppressed": True}]},
                )
            )
            session.add(
                ExceptionRule(
                    id="manual",
                    created_by="user",
                    source="old.zip",
                    content_hash="a" * 64,
                    fingerprint="b" * 64,
                    reason="Legacy exception",
                    expires_at=100,
                )
            )
        previous = set(inspect(db).get_table_names())
        migrate("upgrade", "head")
        assert {"exception_requests", "scan_exception_applications"} <= set(
            inspect(db).get_table_names()
        )
        with db.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM scan_exception_applications")) == 0
        migrate("downgrade", "a601a601a601")
        assert set(inspect(db).get_table_names()) == previous
        migrate("upgrade", "head")
        with db.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO scan_exception_applications (job_id,exception_id) VALUES ('legacy','manual')"
                )
            )
        with pytest.raises(subprocess.CalledProcessError):
            migrate("downgrade", "a601a601a601")
        with db.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM scan_exception_applications")) == 1
    finally:
        db.dispose()


def test_selected_finding_filters_before_cap_and_exact_old_request(workflow):
    db, call, scan = workflow
    original = scan("other", content="process.env\nprocess.env")
    path = endpoint(original)
    fingerprint, unrelated = (f["fingerprint"] for f in original["result"]["findings"])
    params = {"fingerprint": fingerprint, "occurrence": 0}
    old = call("POST", path, "other", json=payload(original)).json()
    call("POST", ADMIN + "/" + old["id"] + "/decision", json=APPROVE).raise_for_status()

    def populate_history(count, fp, occurrence):
        with db.session.begin() as session:
            for offset in range(count):
                session.add(
                    FindingExceptionRequest(
                        owner_id="other",
                        origin_job_id=original["id"],
                        fingerprint=fp,
                        occurrence=occurrence,
                        source="same.zip",
                        content_hash=original["content_hash"],
                        expires_at=time.time() + 3600,
                        evidence_digest="c" * 64,
                        status="rejected",
                        created_at=old["created_at"] + offset + 1,
                        reason="Historical request",
                    )
                )

    populate_history(101, unrelated, 0)
    populate_history(1, fingerprint, 1)
    assert [r["id"] for r in call("GET", path, "other", params=params).json()["requests"]] == [
        old["id"]
    ]
    populate_history(101, fingerprint, 0)
    exact = {**params, "request_id": old["id"]}
    assert [r["id"] for r in call("GET", path, "other", params=exact).json()["requests"]] == [
        old["id"]
    ]
    assert old["id"] not in {
        r["id"] for r in call("GET", path, "other", params=params).json()["requests"]
    }
    assert call("GET", path, "other", params={**exact, "occurrence": 1}).json()["requests"] == []
    foreign = scan(content="process.env\nprocess.env")
    assert call("GET", endpoint(foreign), "other", params=exact).status_code == 404
    assert call("GET", endpoint(foreign), params=exact).json()["requests"] == []
    assert (
        call("GET", endpoint(foreign), params={"fingerprint": unrelated, "occurrence": 0}).json()[
            "applied"
        ]
        == []
    )
    assert [
        a["request_id"] for a in call("GET", endpoint(foreign), params=params).json()["applied"]
    ] == [old["id"]]
    for partial in [
        {"fingerprint": fingerprint},
        {"occurrence": 0},
        {"fingerprint": "A" * 64, "occurrence": 0},
    ]:
        assert call("GET", path, "other", params=partial).status_code == 422


def test_visible_application_limit_indicates_truncation_only_for_visible_scans(workflow):
    db, call, scan = workflow
    original = scan("other")
    path = endpoint(original)
    req = call("POST", path, "other", json=payload(original)).json()
    rule = call("POST", ADMIN + "/" + req["id"] + "/decision", json=APPROVE).json()["exception_id"]
    with db.session.begin() as session:
        for i in range(101):
            session.add(
                Job(
                    id=f"applied-{i}",
                    owner_id="other" if i < 100 else "owner",
                    source="same.zip",
                    source_type="upload",
                    profile="static",
                    status="COMPLETED",
                    created_at=i,
                )
            )
        session.flush()
        session.add_all(
            ScanExceptionApplication(exception_id=rule, job_id=f"applied-{i}") for i in range(101)
        )
    visible = call("GET", path, "other").json()["requests"][0]
    assert visible["applied_scan_ids"] == [f"applied-{i}" for i in reversed(range(100))]
    assert visible["applied_truncated"] is False
    staff = call("GET", ADMIN, params={"request_id": req["id"]}).json()["items"][0]
    assert staff["applied_scan_ids"] == [f"applied-{i}" for i in reversed(range(1, 101))]
    assert staff["applied_truncated"] is True


def test_exception_refuses_inconsistent_canonical_identity_and_malformed_originals(workflow):
    import hashlib
    import json

    from aag.policy import finding

    db, call, scan = workflow
    job = scan("other")
    path = endpoint(job)
    valid = finding("skill", "example", "medium", "Possible access", path="doc.md", line="7")
    fingerprint = "f99642d8ad5f0eb84451931f53f8b58eaa588a69ccd515034c5e106bdc04902c"
    assert valid["fingerprint"] == fingerprint
    data = {**payload(job), "fingerprint": fingerprint, "occurrence": 1}

    def store(rows):
        with db.session.begin() as s:
            s.get(Job, job["id"]).result = {"findings": rows}

    store([valid, {**valid, "evidence": "second occurrence"}])
    created = call("POST", path, "other", json=data)
    assert created.status_code == 201
    assert (
        call("POST", ADMIN + "/" + created.json()["id"] + "/decision", json=APPROVE).status_code
        == 200
    )

    for mismatch in [
        {"title": "Substituted evidence"},
        {"line": 7},
        {"severity": "artificial"},
        {"action": []},
        {"evidence": {}},
        {"remediation": False},
        {"path": None},
        {"line": True},
        {"line": 0},
        {"line": "NaN"},
        {"suppressed": 1},
    ]:
        malformed = {**valid, **mismatch}
        store([valid, malformed])
        assert call("POST", path, "other", json=data).status_code == 409, mismatch
    # Simulate a pre-fix pending request with an accurate snapshot digest of an
    # invalid finding. Comparing the stored digest alone would allow approval.
    malformed = {**valid, "title": "Wrong identity"}
    store([malformed])
    with db.session.begin() as s:
        pending = FindingExceptionRequest(
            owner_id="other",
            origin_job_id=job["id"],
            source=job["source"],
            content_hash=job["content_hash"],
            fingerprint=fingerprint,
            occurrence=0,
            reason="Before validation",
            expires_at=time.time() + 3600,
            evidence_digest=hashlib.sha256(
                json.dumps(malformed, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
        )
        s.add(pending)
        s.flush()
        request_id = pending.id
    assert call("POST", ADMIN + "/" + request_id + "/decision", json=APPROVE).status_code == 409
    with db.session() as s:
        assert s.get(FindingExceptionRequest, request_id).status == "pending"


def test_admin_demotion_after_authentication_prevents_exception_decision(workflow, monkeypatch):
    from aag import auth

    db, call, scan = workflow
    original = scan("other")
    req = call("POST", endpoint(original), "other", json=payload(original)).json()
    authenticate = auth.authenticate

    def demote(*args, **kwargs):
        actor = authenticate(*args, **kwargs)
        with db.session.begin() as s:
            s.get(User, actor.id).role = "user"
        return actor

    monkeypatch.setattr(auth, "authenticate", demote)
    assert call("POST", ADMIN + "/" + req["id"] + "/decision", json=APPROVE).status_code == 403
    with db.session() as s:
        assert s.scalar(select(ExceptionRule)) is None
        assert s.get(FindingExceptionRequest, req["id"]).status == "pending"
