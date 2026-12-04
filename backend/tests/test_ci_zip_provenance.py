import hashlib
import json
import time

import jwt
import pytest
from aag.auth import issue_key
from aag.config import Settings
from aag.main import create_app
from aag.models import Audit, Job, ScanSubmission
from aag.submissions import submission_identity
from conftest import package, wait_job
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy import func, select

REPO = "https://scm.example.test:8443/group/project"
COMMIT = "a" * 40
KID = "fixture-identity"
ARCHIVE = package({"readme.txt": "Synthetic safe fixture."})
ARTIFACT = hashlib.sha256(ARCHIVE).hexdigest()
FIELDS = {"origin_repository": REPO, "origin_commit": COMMIT}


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


def upload(c, *, fields=None, token=None, key=None, artifact=ARCHIVE):
    headers = {"Authorization": "Bearer " + token} if token else {}
    if key:
        headers["Idempotency-Key"] = key
    return c.post(
        "/api/scans/upload", data=fields, files={"file": ("source.zip", artifact)}, headers=headers
    )


@pytest.fixture
def trust(app, client, people):
    private = Ed25519PrivateKey.generate()
    public = (
        private.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode()
    )
    with app.state.db.session.begin() as s:
        key, token = issue_key(s, people["alice"]["id"], "Synthetic CI")
        key_id = key.id

    def configure(provider="gitlab"):
        raw = {
            KID: {
                "provider": provider,
                "repository": REPO,
                "api_key_id": key_id,
                "public_key": public,
            }
        }
        # Parse via the same Settings model as production configuration.
        app.state.settings.ci_zip_trust = Settings(ci_zip_trust=raw).ci_zip_trust

    def sign(provider="gitlab", overrides=None, *, headers=None, signing_key=private):
        now = int(time.time())
        payload = dict(
            aud="aag:ci-zip:v1",
            provider=provider,
            repository=REPO,
            commit_sha=COMMIT,
            artifact_sha256=ARTIFACT,
            iat=now,
            exp=now + 300,
        )
        return jwt.encode(
            payload | (overrides or {}),
            signing_key,
            algorithm="EdDSA",
            headers=headers if headers is not None else {"kid": KID},
        )

    return configure, sign, token


@pytest.mark.parametrize("provider", ["gitlab", "ghes"])
def test_signed_upload_result_is_owned_and_bound_to_received_bytes(
    app, client, people, trust, provider, monkeypatch
):
    configure, sign, token = trust
    configure(provider)
    attestation = sign(provider)

    def forbidden(*args, **kwargs):
        pytest.fail("Provenance consulted a network destination")

    monkeypatch.setattr("socket.getaddrinfo", forbidden)
    fields = FIELDS | {"ci_attestation": attestation}
    r = upload(client, fields=fields, token=token, key="attempt")
    assert r.status_code == 202, r.text
    evidence = wait_job(client, r.json()["id"], headers={"Authorization": "Bearer " + token})
    proven = evidence["zip_provenance"]
    assert proven == dict(
        status="verified",
        repository=REPO,
        commit_sha=COMMIT,
        artifact_sha256=ARTIFACT,
        provider=provider,
        key_id=KID,
        attestation_sha256=hashlib.sha256(attestation.encode()).hexdigest(),
    )
    assert evidence["content_hash"] != ARTIFACT
    assert upload(client, fields=fields, token=token, key="attempt").json()["id"] == evidence["id"]
    assert upload(client, fields=FIELDS, token=token, key="attempt").status_code == 409
    replacement = sign(provider, {"exp": int(time.time()) + 310})
    assert (
        upload(
            client, fields=FIELDS | {"ci_attestation": replacement}, token=token, key="attempt"
        ).status_code
        == 409
    )
    assert (
        upload(client, fields=fields, token=people["alice"]["token"], key="attempt").status_code
        == 403
    )
    assert (
        client.get(
            "/api/scans/" + evidence["id"],
            headers={"Authorization": "Bearer " + people["bob"]["token"]},
        ).status_code
        == 404
    )
    plain = upload(client, token=token)
    copied = wait_job(client, plain.json()["id"], headers={"Authorization": "Bearer " + token})
    assert copied["cached_from"] == evidence["id"]
    assert copied["zip_provenance"] == {"status": "unverified", "artifact_sha256": ARTIFACT}
    declared = upload(client, token=token, fields=FIELDS, key="declared-once")
    assert declared.json()["zip_provenance"] == dict(
        status="declared", repository=REPO, commit_sha=COMMIT, artifact_sha256=ARTIFACT
    )
    assert (
        upload(
            client, token=token, fields=FIELDS | {"origin_commit": "b" * 40}, key="declared-once"
        ).status_code
        == 409
    )
    with app.state.db.session() as s:
        stored = [j.zip_provenance for j in s.scalars(select(Job))]
        stored += [a.details for a in s.scalars(select(Audit))]
        stored += [r.request_digest for r in s.scalars(select(ScanSubmission))]
        assert attestation not in repr(stored) and token not in repr(stored)


def test_plain_and_legacy_uploads_preserve_existing_receipt_digest(app, client):
    old_intent = ["upload", "source.zip", "static", False, None, ARTIFACT]
    digest = hashlib.sha256(
        json.dumps(old_intent, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert (
        submission_identity("receipt", None, ARCHIVE, "source.zip", "static", False, None)[1]
        == digest
    )
    r = upload(client, key="receipt")
    assert r.status_code == 202, r.text
    assert r.json()["zip_provenance"] == dict(status="unverified", artifact_sha256=ARTIFACT)
    assert upload(client, key="receipt").json()["id"] == r.json()["id"]
    with app.state.db.session.begin() as s:
        s.get(Job, r.json()["id"]).zip_provenance = None
    assert client.get("/api/scans/" + r.json()["id"]).json()["zip_provenance"] is None


def test_invalid_attestations_do_not_enqueue_or_downgrade(app, client, people, trust):
    configure, sign, token = trust
    configure()
    valid = sign()
    now = int(time.time())
    for bad in (
        jwt.encode({"aud": "aag:ci-zip:v1"}, "x" * 40, algorithm="HS256", headers={"kid": KID}),
        sign("ghes"),
        sign(overrides={"artifact_sha256": "0" * 64}),
        sign(overrides={"repository": REPO + "-other"}),
        sign(overrides={"commit_sha": "b" * 40}),
        sign(overrides={"aud": "other"}),
        sign(overrides={"aud": ["aag:ci-zip:v1", "other"]}),
        sign(overrides={"exp": now - 1, "iat": now - 10}),
        sign(overrides={"iat": now + 10}),
        sign(overrides={"exp": now + 1000}),
        sign(overrides={"iat": True}),
        sign(headers={"kid": "unknown"}),
        sign(headers={"kid": KID, "jku": "https://fixture.example.test/key"}),
        sign(signing_key=Ed25519PrivateKey.generate()),
        "not-a-jws",
        "",
        "x" * 10000,
    ):
        response = upload(client, fields=FIELDS | {"ci_attestation": bad}, token=token)
        assert 400 <= response.status_code < 500, response.status_code
        assert valid not in response.text
    for fields in (
        {"origin_repository": REPO},
        {"origin_commit": COMMIT},
        {"ci_attestation": valid},
        FIELDS | {"origin_repository": "https://user:example@scm.example.test/group/project"},
        FIELDS | {"origin_repository": REPO + "?secret=fixture"},
        FIELDS | {"origin_commit": "short"},
        FIELDS | {"origin_commit": "b" * 40, "ci_attestation": valid},
    ):
        assert upload(client, fields=fields, token=token).status_code == 422
    assert (
        upload(
            client, fields=FIELDS | {"ci_attestation": valid}, token=token, artifact=ARCHIVE + b" "
        ).status_code
        == 422
    )
    assert upload(client, fields=FIELDS | {"ci_attestation": valid}).status_code == 403
    with app.state.db.session.begin() as s:
        _, read_key = issue_key(s, people["alice"]["id"], "reader", scopes=["scan:read"])
    assert (
        upload(client, fields=FIELDS | {"ci_attestation": valid}, token=read_key).status_code == 403
    )
    with app.state.db.session() as s:
        assert s.scalar(select(func.count()).select_from(Job)) == 0
        assert s.scalar(select(func.count()).select_from(ScanSubmission)) == 0
    assert "scm.example.test" not in app.state.settings.allowed_git_hosts
    assert client.post("/api/scans", json={"url": REPO}).status_code == 422


def test_declared_upload_accepts_private_label_without_git_access(client):
    response = upload(client, fields=FIELDS)
    assert response.status_code == 202, response.text
    assert response.json()["zip_provenance"]["status"] == "declared"


def test_ambiguous_or_file_provenance_form_fields_are_rejected(app, client):
    for second in [(None, COMMIT), (None, "b" * 40), ("commit.txt", COMMIT)]:
        response = client.post(
            "/api/scans/upload",
            files=[
                ("file", ("source.zip", ARCHIVE)),
                ("origin_repository", (None, REPO)),
                ("origin_commit", (None, COMMIT)),
                ("origin_commit", second),
            ],
        )
        assert response.status_code == 422
    with app.state.db.session() as s:
        assert s.scalar(select(func.count()).select_from(Job)) == 0


def test_zip_provenance_migration_preserves_legacy_and_evidence(dialect_database):
    import subprocess

    from aag.models import User
    from sqlalchemy import create_engine, insert, text
    from test_sbom_impact import migrate

    engine = create_engine(dialect_database)
    try:
        migrate(dialect_database, "upgrade", "a901a901a901")
        with engine.begin() as conn:
            conn.execute(insert(User).values(id="owner", name="Owner", subject="local:owner"))
            conn.execute(
                insert(Job).values(
                    id="old",
                    owner_id="owner",
                    source="old.zip",
                    source_type="upload",
                    profile="static",
                )
            )
        migrate(dialect_database, "upgrade", "head")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT zip_provenance FROM jobs WHERE id='old'")).one() == (
                None,
            )
        migrate(dialect_database, "downgrade", "a901a901a901")
        migrate(dialect_database, "upgrade", "head")
        receipt = {"status": "unverified", "artifact_sha256": ARTIFACT}
        with engine.begin() as conn:
            conn.execute(
                Job.__table__.update().where(Job.id == "old").values(zip_provenance=receipt)
            )
        with pytest.raises(subprocess.CalledProcessError):
            migrate(dialect_database, "downgrade", "a901a901a901")
        with engine.connect() as conn:
            assert conn.scalar(select(Job.zip_provenance).where(Job.id == "old")) == receipt
    finally:
        engine.dispose()


def test_env_trust_accepts_only_public_ed25519_and_redacts_config_errors(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed448 import Ed448PrivateKey
    from pydantic import ValidationError

    public = (
        Ed25519PrivateKey.generate()
        .public_key()
        .public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    config = {
        "provider": "gitlab",
        "api_key_id": "fixture",
        "repository": REPO,
        "public_key": public,
    }
    monkeypatch.setenv("AAG_CI_ZIP_TRUST", json.dumps({KID: config}))
    assert Settings().ci_zip_trust[KID].repository == REPO
    other = (
        Ed448PrivateKey.generate()
        .public_key()
        .public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    for bad in ["SYNTHETIC_PRIVATE_MARKER", public + "SYNTHETIC_PRIVATE_MARKER", other]:
        monkeypatch.setenv("AAG_CI_ZIP_TRUST", json.dumps({KID: config | {"public_key": bad}}))
        with pytest.raises(ValidationError) as exc:
            Settings()
        assert "SYNTHETIC_PRIVATE_MARKER" not in str(exc.value)
