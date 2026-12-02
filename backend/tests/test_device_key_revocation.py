import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from aag.config import Settings
from aag.main import create_app
from aag.models import APIKey, Audit
from conftest import login
from sqlalchemy import create_engine, func, inspect, select, text


@pytest.fixture(params=["sqlite", "postgresql"])
def database_url(request, tmp_path):
    if request.param == "sqlite":
        yield "sqlite:///" + str(tmp_path / "device-keys.db")
        return
    url = os.environ.get("AAG_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Set AAG_TEST_POSTGRES_URL to owned synthetic PostgreSQL")
    admin = create_engine(url)
    schema = "aag_device_keys_" + uuid.uuid4().hex
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        yield url + ("&" if "?" in url else "?") + "options=-csearch_path%3D" + schema
    finally:
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture
def app(database_url):
    return create_app(
        Settings(
            environment="test",
            database_url=database_url,
            bootstrap_password="test-password-long",
            public_url="http://localhost:8000",
            api_keys_enabled=True,
        )
    )


def register(client):
    response = client.post("/api/device-clients", json={"name": "Shared display name"})
    assert response.status_code == 201
    return response.json()["id"]


def issue_device_key(client, app_id):
    grant = client.post("/api/device/authorize", json={"client_id": app_id}).json()
    approved = client.post(
        "/api/device/decision", json={"user_code": grant["user_code"], "approve": True}
    )
    assert approved.status_code == 200
    response = client.post(
        "/api/device/token", json={"client_id": app_id, "device_code": grant["device_code"]}
    )
    assert response.status_code == 200
    return response.json()


def summary(client, app_id):
    return next(row for row in client.get("/api/device-clients").json() if row["id"] == app_id)


def revoke(client, app_id, preview, **kwargs):
    return client.post(
        f"/api/device-clients/{app_id}/revoke-keys",
        json={"preview_token": preview, "reason": "Retired integration"},
        **kwargs,
    )


def key_status(client, token):
    return client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code


def test_registration_owner_revokes_only_linked_active_keys(client, app, people):
    login(client, "alice")
    app_id = register(client)
    other_app = register(client)
    alice_key = issue_device_key(client, app_id)
    other = issue_device_key(client, other_app)
    manual = client.post("/api/api-keys", json={"name": "Device: Shared display name"}).json()
    login(client, "bob")
    bob_key = issue_device_key(client, app_id)
    expired = issue_device_key(client, app_id)
    old = issue_device_key(client, app_id)
    with app.state.db.session.begin() as s:
        s.get(APIKey, expired["key_id"]).expires_at = time.time() - 1
        revoked = s.get(APIKey, old["key_id"])
        revoked.revoked_at = 200
        revoked.last_used_at = 195
    assert client.get("/api/device-clients").json() == []
    login(client, "alice")
    row = summary(client, app_id)
    assert row.get("active_key_count") == 2
    assert row["last_key_used_at"] == 195
    assert set(row) == {
        "id",
        "owner_id",
        "name",
        "active",
        "created_at",
        "active_key_count",
        "last_key_used_at",
        "key_preview_token",
    }
    assert client.delete(f"/api/device-clients/{app_id}").status_code == 200
    assert client.post("/api/device/authorize", json={"client_id": app_id}).status_code == 400
    assert key_status(client, bob_key["access_token"]) == 200
    assert key_status(client, alice_key["access_token"]) == 200
    app.state.settings.api_keys_enabled = False
    result = revoke(client, app_id, row["key_preview_token"])
    assert result.status_code == 200
    assert result.json() == {"revoked_count": 2}
    after = summary(client, app_id)
    assert after["active_key_count"] == 0
    assert after["last_key_used_at"] > 195
    app.state.settings.api_keys_enabled = True
    for key in (alice_key, bob_key):
        assert key_status(client, key["access_token"]) == 401
    for token in (manual["token"], other["access_token"]):
        assert key_status(client, token) == 200
    with app.state.db.session() as s:
        assert s.get(APIKey, expired["key_id"]).revoked_at is None
        assert s.get(APIKey, old["key_id"]).revoked_at == 200
        audits = s.scalars(select(Audit).where(Audit.details.is_not(None))).all()
        events = [event for event in audits if event.details.get("reason") == "Retired integration"]
        assert {event.target_id for event in events} == {
            app_id,
            alice_key["key_id"],
            bob_key["key_id"],
        }
        assert all(event.actor_id == people["alice"]["id"] for event in events)
        bulk = next(event for event in events if event.target_id == app_id)
        assert bulk.details == {"revoked_count": 2, "reason": "Retired integration"}
        for event in events:
            if event.target_id != app_id:
                assert event.details == {"client_id": app_id, "reason": "Retired integration"}
    login(client, "admin")
    detail = client.get(f"/api/admin/api-keys/{bob_key['key_id']}").json()
    assert any(event["reason"] == "Retired integration" for event in detail["audit"]["items"])


def test_preview_binds_exact_keys_and_replay_spares_new_issuance(client):
    app_id = register(client)
    first = issue_device_key(client, app_id)
    original = summary(client, app_id)
    assert original.get("key_preview_token")
    second = issue_device_key(client, app_id)
    assert (
        client.post(
            f"/api/api-keys/{first['key_id']}/revoke", json={"reason": "Replace first grant"}
        ).status_code
        == 200
    )
    conflict = revoke(client, app_id, original["key_preview_token"])
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "device_key_set_changed"
    assert key_status(client, second["access_token"]) == 200
    current = summary(client, app_id)
    assert current["active_key_count"] == original["active_key_count"] == 1
    assert revoke(client, app_id, current["key_preview_token"]).json() == {"revoked_count": 1}
    third = issue_device_key(client, app_id)
    assert revoke(client, app_id, current["key_preview_token"]).status_code == 409
    assert key_status(client, third["access_token"]) == 200


def test_bulk_requires_registration_owner_same_origin_session(client, people):
    login(client, "alice")
    app_id = register(client)
    key = issue_device_key(client, app_id)
    row = summary(client, app_id)
    assert row.get("key_preview_token")
    preview = row["key_preview_token"]
    assert (
        revoke(client, app_id, preview, headers={"Origin": "https://other.invalid"}).status_code
        == 403
    )
    assert (
        revoke(client, app_id, preview, headers={"X-AAG-Account": people["bob"]["id"]}).status_code
        == 409
    )
    bearer = {"Authorization": "Bearer " + key["access_token"]}
    assert client.get("/api/device-clients", headers=bearer).status_code == 403
    assert revoke(client, app_id, preview, headers=bearer).status_code == 403
    assert (
        client.post(
            f"/api/device-clients/{app_id}/revoke-keys",
            json={"reason": "     ", "preview_token": preview},
        ).status_code
        == 422
    )
    login(client, "admin")
    assert revoke(client, app_id, preview).status_code == 404
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/device-clients").status_code == 401
    assert revoke(client, app_id, preview).status_code == 401
    assert key_status(client, key["access_token"]) == 200


def test_concurrent_confirmations_audit_each_key_once(client, app):
    app_id = register(client)
    key = issue_device_key(client, app_id)
    row = summary(client, app_id)
    assert row.get("key_preview_token")
    barrier = Barrier(2)

    def confirm():
        barrier.wait(timeout=10)
        return revoke(client, app_id, row["key_preview_token"]).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(confirm) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [200, 409]
    assert summary(client, app_id)["active_key_count"] == 0
    with app.state.db.session() as s:
        assert (
            s.scalar(
                select(func.count(Audit.id)).where(
                    Audit.action == "key.revoke", Audit.target_id == key["key_id"]
                )
            )
            == 1
        )


def test_provenance_migration_preserves_unattributed_legacy_keys(database_url):
    engine = create_engine(database_url)

    def migrate(target, direction="upgrade"):
        subprocess.run(
            [sys.executable, "-m", "alembic", direction, target],
            env={**os.environ, "AAG_DATABASE_URL": database_url},
            check=True,
            capture_output=True,
            text=True,
        )
        engine.dispose()

    try:
        migrate("a401a401a401")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO users (id,subject,name,role,reviewer,active,created_at) VALUES ('owner','local:test','owner','user',false,true,1)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO device_clients (id,owner_id,name,active,created_at) VALUES ('app','owner','legacy',true,1)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO api_keys (id,owner_id,name,digest,suffix,scopes,created_at,expires_at) VALUES ('key','owner','Device: legacy','synthetic','mask','[]',1,2)"
                )
            )
        migrate("head")
        indexes = inspect(engine).get_indexes("api_keys")
        assert any(i["column_names"] == ["client_id"] for i in indexes)
        assert any(
            f["constrained_columns"] == ["client_id"] and f["referred_table"] == "device_clients"
            for f in inspect(engine).get_foreign_keys("api_keys")
        )
        with engine.begin() as connection:
            assert connection.execute(text("SELECT id, client_id FROM api_keys")).one() == (
                "key",
                None,
            )
            connection.execute(text("UPDATE api_keys SET client_id='app' WHERE id='key'"))
        migrate("a401a401a401", "downgrade")
        assert "client_id" not in {c["name"] for c in inspect(engine).get_columns("api_keys")}
        migrate("head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT id, client_id FROM api_keys")).one() == (
                "key",
                None,
            )
    finally:
        engine.dispose()
