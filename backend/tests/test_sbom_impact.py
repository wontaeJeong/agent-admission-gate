import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from aag.auth import issue_key
from aag.config import Settings
from aag.main import create_app
from aag.models import Audit, Job, Notification, NotificationPreference, User
from aag.return_paths import normalize_return_to
from conftest import login
from sqlalchemy import create_engine, delete, func, insert, select
from sqlalchemy.orm import Session

URL = "/api/admin/sbom-impact"
TARGET = {"package": "pkg:npm/%40demo/component", "version": "1.2"}
PACKAGE = {"purl": TARGET["package"] + "@1.2?arch=x86", "name": "component", "version": "1.2"}


@pytest.fixture
def app(dialect_database):
    return create_app(
        Settings(
            environment="test",
            database_url=dialect_database,
            bootstrap_password="test-password-long",
            api_keys_enabled=True,
        )
    )


def result(packages):
    return {
        "findings": [],
        "sbom": {"packages": packages},
        "engines": [
            {"name": "syft", "status": "completed", "required": True, "packages": len(packages)}
        ],
    }


def job_fields(id, owner, packages, **overrides):
    return {
        "id": id,
        "owner_id": owner,
        "source": id + ".zip",
        "source_type": "upload",
        "profile": "full",
        "status": "COMPLETED",
        "effective_verdict": "ALLOW",
        "verdict": "ALLOW",
        "content_hash": "a" * 64,
        "completed_at": time.time(),
        "result": result(packages),
    } | overrides


def migrate(url, direction, rev):
    return subprocess.run(
        [sys.executable, "-m", "alembic", direction, rev],
        check=True,
        env={**os.environ, "AAG_DATABASE_URL": url},
        capture_output=True,
    )


def test_legacy_packages_are_backfilled_and_indexed_without_findings(dialect_database):
    migrate(dialect_database, "upgrade", "a701a701a701")
    engine = create_engine(dialect_database)
    try:
        with Session(engine) as s, s.begin():
            s.add(User(id="owner", name="owner", subject="local:owner"))
            s.flush()
            # Only columns present in this historical revision may be inserted.
            s.execute(
                insert(Job),
                [
                    job_fields("match", "owner", [PACKAGE, PACKAGE]),
                    job_fields(
                        "legacy-python",
                        "owner",
                        [
                            PACKAGE
                            | {"purl": "pkg:pypi/Example._-Demo@1.2", "name": "Example._-Demo"}
                        ],
                    ),
                    job_fields("missing", "owner", [], result={}),
                    job_fields("static", "owner", [], profile="static"),
                    job_fields("without-purl", "owner", [{"name": "component", "version": "1.2"}]),
                    job_fields(
                        "other-ecosystem", "owner", [PACKAGE | {"purl": "pkg:pypi/component@1.2"}]
                    ),
                    job_fields(
                        "other-version",
                        "owner",
                        [PACKAGE | {"purl": TARGET["package"] + "@1.20", "version": "1.20"}],
                    ),
                    job_fields("mismatch", "owner", [PACKAGE | {"version": "1.20"}]),
                    job_fields("empty", "owner", []),
                    job_fields("blocked", "owner", [PACKAGE], effective_verdict="BLOCK"),
                    job_fields(
                        "partial",
                        "owner",
                        [],
                        result={"sbom": {"packages": [PACKAGE]}, "engines": []},
                    ),
                    job_fields(
                        "inconsistent",
                        "owner",
                        [],
                        result=result([PACKAGE]) | {"sbom": {"packages": []}},
                    ),
                ],
            )
        migrate(dialect_database, "upgrade", "head")
        from fastapi.testclient import TestClient

        with TestClient(
            create_app(
                Settings(
                    environment="test",
                    database_url=dialect_database,
                    bootstrap_password="test-password-long",
                )
            ),
            base_url="http://localhost:8000",
            headers={"Origin": "http://localhost:8000"},
        ) as c:
            login(c, "admin")
            response = c.get(URL, params=TARGET)
            assert response.status_code == 200, response.text
            rows = response.json()
            assert rows["total"] == 7
            assert {item["job_id"]: item["status"] for item in rows["items"]} == {
                "match": "affected",
                **dict.fromkeys(
                    ["static", "missing", "without-purl", "mismatch", "partial", "inconsistent"],
                    "unknown",
                ),
            }
            assert all(
                item["owner_name"] == "owner" and not item["requested"] for item in rows["items"]
            )
            for version, expected in [("1.2", {"legacy-python"}), ("1.20", set())]:
                lookup = c.get(
                    URL, params={"package": "pkg:pypi/example-demo", "version": version}
                ).json()
                assert {
                    item["job_id"] for item in lookup["items"] if item["status"] == "affected"
                } == expected
            page = c.get(URL, params=TARGET | {"page": 2, "page_size": 2}).json()
            assert page["total"] == 7 and page["items"] == rows["items"][2:4]
        migrate(dialect_database, "downgrade", "a701a701a701")
        migrate(dialect_database, "upgrade", "head")
    finally:
        engine.dispose()


def seed(app, people, name="prior", owner="alice", packages=()):
    from aag.sbom_impact import index_scan_sbom

    with app.state.db.session.begin() as s:
        j = Job(**job_fields(name, people[owner]["id"], list(packages)))
        s.add(j)
        s.flush()
        index_scan_sbom(s, j)


def request(c, job_id="prior", **kw):
    return c.post(URL + "/" + job_id + "/request-rescan", json=TARGET, **kw)


def test_mixed_auth_and_duplicate_requests(app, client, people):
    assert client.get(URL, params=TARGET).status_code == 200
    seed(app, people, packages=[PACKAGE])
    seed(app, people, name="unknown", packages=[{"name": "unidentified"}])
    seed(app, people, name="empty")
    seed(app, people, name="bob", owner="bob", packages=[PACKAGE])
    admin_id = client.get("/api/auth/me").json()["id"]
    headers = {"X-AAG-Account": admin_id}
    login(client, "reviewer")
    assert client.get(URL, params=TARGET).status_code == 403
    assert request(client).status_code == 403
    login(client, "admin")
    with app.state.db.session.begin() as s:
        _, token = issue_key(s, admin_id, "integration")
    assert (
        client.get(URL, params=TARGET, headers={"Authorization": "Bearer " + token}).status_code
        == 403
    )
    assert request(client, headers={"Authorization": "Bearer " + token}).status_code == 403
    assert request(client, headers={"X-AAG-Account": "old"}).status_code == 409
    assert client.get(URL, params=TARGET, headers={"X-AAG-Account": "old"}).status_code == 409
    assert request(client, "empty", headers=headers).status_code == 409
    assert request(client, "missing", headers=headers).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(lambda _: request(client, headers=headers), range(2)))
    assert all(r.status_code == 200 for r in receipts), [r.text for r in receipts]
    assert sorted((r.json()["created"], r.json()["notified"]) for r in receipts) == [
        (False, False),
        (True, True),
    ]
    assert {
        x["job_id"] for x in client.get(URL, params=TARGET).json()["items"] if x["requested"]
    } == {"prior"}
    assert request(client, "unknown", headers=headers).json() == {"created": True, "notified": True}
    with app.state.db.session.begin() as s:
        s.add(NotificationPreference(user_id=people["bob"]["id"], scans=False))
    assert request(client, "bob", headers=headers).json() == {"created": True, "notified": False}
    with app.state.db.session() as s:
        assert (
            s.scalar(
                select(func.count())
                .select_from(Audit)
                .where(Audit.action == "sbom.rescan_requested")
            )
            == 3
        )
        assert s.scalar(select(func.count()).select_from(Job)) == 4
    login(client, "alice")
    inbox = client.get(
        "/api/notifications", headers={"X-AAG-Account": people["alice"]["id"]}
    ).json()
    assert {(r["href"], r["kind"]) for r in inbox["items"]} == {
        ("/jobs/prior", "scan.rescan_requested"),
        ("/jobs/unknown", "scan.rescan_requested"),
    }
    assert client.get("/api/scans/prior").json()["sbom_rescan_requested"] is True
    items = client.get("/api/scans/prior/sbom-rescan-requests").json()["items"]
    assert len(items) == 1 and {k: items[0][k] for k in TARGET} == TARGET
    assert client.get("/api/scans/bob/sbom-rescan-requests").status_code == 404
    with app.state.db.session.begin() as s:
        s.execute(delete(Notification))
    login(client, "admin")
    assert request(client, headers=headers).json() == {"created": False, "notified": False}


def test_validate_identity_and_recheck_current_evidence(app, client, people):
    assert client.get(URL, params=TARGET).status_code == 200
    seed(app, people, packages=[PACKAGE])
    for data in (
        {"package": "component"},
        {"package": "pkg:pypi/demo@"},
        {"package": "pkg:pypi/%FF"},
        {"package": "pkg:/pypi/demo"},
        {"package": TARGET["package"] + "@1.2"},
        {"package": "pkg:pypi/component?arch=x86"},
        {"version": ""},
        {"version": "1\n2"},
    ):
        assert client.get(URL, params=TARGET | data).status_code == 422
    with app.state.db.session.begin() as s:
        s.get(Job, "prior").result = result([])
    resp = request(client, headers={"X-AAG-Account": client.get("/api/auth/me").json()["id"]})
    assert resp.status_code == 409
    with app.state.db.session() as s:
        assert s.scalar(select(func.count()).select_from(Notification)) == 0


def test_full_rerun_login_return_preserves_valid_context_only():
    route = "/new?from=abc&mode=snapshot"
    assert normalize_return_to(route + "&profile=full") == route + "&profile=full"
    for invalid in (
        "/new?profile=full",
        "/new?from=abc&profile=full",
        route + "&profile=other",
        route + "&profile=full&profile=full",
    ):
        assert "profile=" not in normalize_return_to(invalid)


def test_new_and_cached_full_runs_are_indexed_without_prior_finding(client, full_tools):
    from conftest import upload, wait_job

    full_tools[1]["syft"]["artifacts"][0].update(PACKAGE)
    first = wait_job(client, upload(client, profile="full"))
    second = wait_job(client, upload(client, profile="full"))
    assert second["cached_from"] == first["id"]
    assert first["result"]["findings"] == [] and first["effective_verdict"] == "ALLOW"
    assert {
        row["job_id"]: row["status"] for row in client.get(URL, params=TARGET).json()["items"]
    } == {first["id"]: "affected", second["id"]: "affected"}


def test_delivery_failure_rolls_back_request_audit_and_allows_retry(
    app, client, people, monkeypatch
):
    from aag import routes_sbom_impact
    from aag.models import SBOMRescanRequest

    seed(app, people, packages=[PACKAGE])
    headers = {"X-AAG-Account": client.get("/api/auth/me").json()["id"]}

    def unavailable(*args, **kwargs):
        raise RuntimeError("Synthetic delivery failure")

    with monkeypatch.context() as m:
        m.setattr(routes_sbom_impact, "emit_resource_notification", unavailable)
        with pytest.raises(RuntimeError, match="Synthetic delivery failure"):
            request(client, headers=headers)
    with app.state.db.session() as s:
        assert s.scalar(select(SBOMRescanRequest)) is None
        assert s.scalar(select(Audit).where(Audit.action == "sbom.rescan_requested")) is None
    assert request(client, headers=headers).json() == {"created": True, "notified": True}


def test_pypi_aliases_share_one_owner_request_and_notification(app, client, people):
    seed(
        app,
        people,
        packages=[PACKAGE | {"purl": "pkg:pypi/example.demo@1.2", "name": "example.demo"}],
    )
    headers = {"X-AAG-Account": client.get("/api/auth/me").json()["id"]}
    action = URL + "/prior/request-rescan"
    for name, created in (
        ("example.demo", True),
        ("EXAMPLE-._.-DEMO", False),
        ("example-demo", False),
    ):
        response = client.post(
            action, headers=headers, json={"package": "pkg:pypi/" + name, "version": "1.2"}
        )
        assert response.status_code == 200, response.text
        assert response.json() == {"created": created, "notified": created}
    items = client.get("/api/scans/prior/sbom-rescan-requests").json()["items"]
    assert [item["package"] for item in items] == ["pkg:pypi/example-demo"]
    with app.state.db.session() as s:
        assert s.scalar(select(func.count()).select_from(Notification)) == 1


def test_legacy_npm_case_distinguishes_names_scopes_and_owner_requests(app, client, people):
    names = ["pkg:npm/%40Old/Thing", "pkg:npm/%40Old/thing", "pkg:npm/%40old/Thing"]
    rows = [PACKAGE | {"purl": name + "@1.2"} for name in names]
    seed(app, people, name="all", packages=rows)
    for i, row in enumerate(rows):
        seed(app, people, name=f"only-{i}", packages=[row])
    headers = {"X-AAG-Account": client.get("/api/auth/me").json()["id"]}
    for i, name in enumerate(names):
        data = TARGET | {"package": name}
        matches = client.get(URL, params=data).json()["items"]
        assert {item["job_id"] for item in matches} == {"all", f"only-{i}"}
        response = client.post(URL + "/all/request-rescan", headers=headers, json=data)
        assert response.json() == {"created": True, "notified": True}
    encoded_alias = TARGET | {"package": "pkg:npm/%40Old/%54hing"}
    assert client.post(URL + "/all/request-rescan", headers=headers, json=encoded_alias).json() == {
        "created": False,
        "notified": False,
    }
    items = client.get("/api/scans/all/sbom-rescan-requests").json()["items"]
    assert {item["package"] for item in items} == set(names)


def test_malformed_pypi_identifiers_leave_historical_impact_unknown(app, client, people):
    for index, name in enumerate(
        ("acme/example", ".leading", "trailing_", "bad%2Bname", "%E2%84%AA")
    ):
        purl = "pkg:pypi/" + name
        seed(app, people, name="bad-" + str(index), packages=[PACKAGE | {"purl": purl + "@1.2"}])
        assert client.get(URL, params=TARGET | {"package": purl}).status_code == 422
    rows = client.get(URL, params=TARGET | {"package": "pkg:pypi/example"}).json()["items"]
    assert {x["job_id"]: x["status"] for x in rows} == {f"bad-{i}": "unknown" for i in range(5)}
