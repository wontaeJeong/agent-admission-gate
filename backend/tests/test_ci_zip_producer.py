import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import jwt
import pytest
from aag.auth import issue_key
from aag.config import Settings
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HELPER = Path(__file__).resolve().parents[2] / "tools" / "ci_zip.py"
REPOSITORY = "https://forge.example.test/group/example"


def git(checkout, *args):
    env = {
        "PATH": os.defpath,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.test",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.test",
    }
    return subprocess.check_output(["git", *args], cwd=checkout, env=env).decode().strip()


@pytest.fixture
def inputs(tmp_path):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    git(checkout, "init", "-q", "--template=", "-b", "main")
    (checkout / "notes.txt").write_text("committed source")
    git(checkout, "add", "notes.txt")
    git(checkout, "commit", "-qm", "Fixture")
    sha = git(checkout, "rev-parse", "HEAD")
    git(
        checkout,
        "remote",
        "add",
        "origin",
        REPOSITORY.replace("://", "://ci:fixture-only@") + ".git",
    )
    (checkout / "notes.txt").write_text("unstaged edit")
    (checkout / "untracked.txt").write_text("local workspace file")
    (checkout / ".git/info").mkdir(exist_ok=True)
    (checkout / ".git/info/attributes").write_text("notes.txt export-ignore\n")
    signing_key = Ed25519PrivateKey.generate()
    keyfile = tmp_path / "signer.pem"
    keyfile.write_bytes(
        signing_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    env = {
        "PATH": os.defpath,
        "AAG_CI_SIGNING_KEY_FILE": str(keyfile),
        "AAG_CI_SIGNING_KEY_ID": "fixture-kid",
        "CI_PROJECT_DIR": str(checkout),
        "CI_PROJECT_URL": REPOSITORY,
        "CI_COMMIT_SHA": sha,
        "CI_PIPELINE_SOURCE": "push",
        "CI_COMMIT_REF_PROTECTED": "true",
        "CI_COMMIT_BRANCH": "main",
        "GITHUB_WORKSPACE": str(checkout),
        "GITHUB_SERVER_URL": "https://forge.example.test",
        "GITHUB_REPOSITORY": "group/example",
        "GITHUB_SHA": sha,
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_REF_TYPE": "branch",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REF_PROTECTED": "true",
    }
    return env, signing_key.public_key()


def invoke(env, output, provider="ghes"):
    return subprocess.run(
        [sys.executable, "-I", str(HELPER), provider, str(output)],
        env=env,
        cwd=env["GITHUB_WORKSPACE"],
        text=True,
        capture_output=True,
    )


@pytest.mark.parametrize("provider", ["gitlab", "ghes"])
def test_signs_only_archived_ci_commit(tmp_path, inputs, provider, app, client, people):
    env, key = inputs
    output = tmp_path / "output"
    env.update(GIT_DIR=str(tmp_path / "absent"), GIT_CONFIG_GLOBAL=str(tmp_path / "unused"))
    result = invoke(env, output, provider)
    assert result.returncode == 0, result.stderr
    token = (output / "attestation.jwt").read_text()
    assert not token.endswith("\n")
    assert jwt.get_unverified_header(token)["kid"] == "fixture-kid"
    claims = jwt.decode(token, key, algorithms=["EdDSA"], audience="aag:ci-zip:v1")
    archive = output / "archive.zip"
    expected = {
        "repository": REPOSITORY,
        "commit_sha": env["CI_COMMIT_SHA"],
        "artifact_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "provider": provider,
    }
    assert json.loads((output / "origin.json").read_text()) == expected
    assert {name: claims[name] for name in expected} == expected
    assert claims["exp"] - claims["iat"] == 300
    assert output.stat().st_mode & 0o077 == 0
    with zipfile.ZipFile(archive) as z:
        assert z.comment.decode() == env["CI_COMMIT_SHA"]
        assert z.namelist() == ["notes.txt"]
        assert z.read("notes.txt") == b"committed source"
    assert not result.stdout
    assert not result.stderr

    with app.state.db.session.begin() as session:
        record, credential = issue_key(session, people["alice"]["id"], "Fixture CI")
        key_id = record.id
    trust = {
        "fixture-kid": {
            "provider": provider,
            "repository": REPOSITORY,
            "api_key_id": key_id,
            "public_key": key.public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            ).decode(),
        }
    }
    app.state.settings.ci_zip_trust = Settings(ci_zip_trust=trust).ci_zip_trust
    headers = {"Authorization": "Bearer " + credential}
    response = client.post(
        "/api/scans/upload",
        headers=headers,
        files={"file": ("archive.zip", archive.read_bytes())},
        data={
            "origin_repository": expected["repository"],
            "origin_commit": expected["commit_sha"],
            "ci_attestation": token,
        },
    )
    assert response.status_code == 202
    detail = client.get("/api/scans/" + response.json()["id"], headers=headers)
    assert detail.status_code == 200
    evidence = detail.json()["zip_provenance"]
    assert evidence == expected | {
        "status": "verified",
        "key_id": "fixture-kid",
        "attestation_sha256": hashlib.sha256(token.encode("ascii")).hexdigest(),
    }


@pytest.mark.parametrize(
    ("provider", "key", "value"),
    [
        ("gitlab", "CI_PIPELINE_SOURCE", "merge_request_event"),
        ("gitlab", "CI_COMMIT_REF_PROTECTED", "false"),
        ("gitlab", "CI_COMMIT_BRANCH", ""),
        ("gitlab", "CI_COMMIT_SHA", "f" * 40),
        ("gitlab", "CI_PROJECT_URL", "https://forge.example.test/group/else"),
        ("gitlab", "CI_PROJECT_URL", "https://ci:fixture-only@forge.example.test/group/example"),
        ("ghes", "GITHUB_EVENT_NAME", "pull_request"),
        ("ghes", "GITHUB_REF_PROTECTED", "false"),
        ("ghes", "GITHUB_REF", "refs/pull/1/merge"),
        ("ghes", "GITHUB_REF_TYPE", "tag"),
        ("ghes", "GITHUB_SERVER_URL", "https://other.example.test"),
        ("ghes", "GITHUB_SHA", "abc"),
    ],
)
def test_rejects_untrusted_ci_context(tmp_path, inputs, provider, key, value):
    env, _ = inputs
    output = tmp_path / "output"
    result = invoke(env | {key: value}, output, provider)
    assert result.returncode != 0
    assert "fixture-only" not in result.stderr
    assert not output.exists()


def test_preserves_existing_output_and_rejects_checkout_paths(tmp_path, inputs):
    env, _ = inputs
    checkout = Path(env["CI_PROJECT_DIR"])
    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "archive.zip").write_text("existing")
    assert invoke(env, existing).returncode != 0
    assert (existing / "archive.zip").read_text() == "existing"
    assert invoke(env, checkout / "output").returncode != 0
    assert not (checkout / "output").exists()
    result = invoke(
        env | {"AAG_CI_SIGNING_KEY_FILE": str(checkout / "notes.txt")}, tmp_path / "output"
    )
    assert result.returncode != 0
    assert not (tmp_path / "output").exists()


def test_rejects_even_matching_noncanonical_provider_host(tmp_path, inputs):
    env, _ = inputs
    mixed = REPOSITORY.replace("forge.example.test", "Forge.example.test")
    git(Path(env["CI_PROJECT_DIR"]), "remote", "set-url", "origin", mixed + ".git")
    result = invoke(env | {"CI_PROJECT_URL": mixed}, tmp_path / "output", "gitlab")
    assert result.returncode != 0
    assert not (tmp_path / "output").exists()
