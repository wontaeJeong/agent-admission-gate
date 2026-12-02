from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
import pytest
from aag import cli, service
from aag.models import Job
from conftest import package, wait_job
from sqlalchemy import func, select, text
from test_review_claims import workflow  # noqa: F401
from typer.testing import CliRunner


def test_concurrent_zip_replay_conflict_and_owner_scope(workflow):  # noqa: F811
    app, client, _ = workflow
    archive = package()
    barrier = Barrier(2)

    def send(owner="owner", payload=archive, key="same-key", **fields):
        return client.post(
            "/api/scans/upload",
            headers={
                "Cookie": "aag_session=" + owner,
                "Origin": "http://localhost:8000",
                "Idempotency-Key": key,
            },
            files={"file": ("demo.zip", payload)},
            data=fields,
        )

    def concurrent(_):
        barrier.wait(timeout=10)
        return send().json()["id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, replay = list(pool.map(concurrent, range(2)))
    assert first == replay
    assert send().json()["id"] == first
    assert send(profile="full").status_code == 409
    assert send(payload=package({"other": "changed"})).status_code == 409
    assert send(owner="other").json()["id"] != first
    assert send(key="fresh-key").json()["id"] != first
    with app.state.db.session() as s:
        assert s.scalar(select(func.count()).select_from(Job).where(Job.source == "demo.zip")) == 3


def test_git_recovery_after_completion_and_queue_full(app, client, monkeypatch):
    monkeypatch.setattr(service, "validate_git_url", lambda url, *args, **kwargs: url)

    async def clone(*args, **kw):
        root = args[3]
        path = root / "readme"
        path.write_text("synthetic")
        return root, [path], "a" * 40

    monkeypatch.setattr(service, "clone", clone)
    body = {"url": "https://github.com/example/demo.git", "credential": "synthetic-pat"}
    headers = {"Idempotency-Key": "git-attempt"}
    first = client.post("/api/scans", json=body, headers=headers).json()
    wait_job(client, first["id"])
    app.state.settings.queue_capacity = 0
    replay = client.post("/api/scans?wait=5", json=body, headers=headers)
    assert replay.status_code == 200
    assert replay.json()["id"] == first["id"]
    assert (
        client.post("/api/scans", json=body | {"ref": "next"}, headers=headers).status_code == 409
    )
    assert (
        client.post(
            "/api/scans", json=body | {"credential": "changed"}, headers=headers
        ).status_code
        == 409
    )
    with app.state.db.session() as s:
        assert "synthetic-pat" not in repr(s.execute(text("SELECT * FROM scan_submissions")).all())


@pytest.mark.parametrize("kind", ["scan", "upload"])
def test_cli_recovers_lost_response_using_same_key_and_request(kind, monkeypatch, tmp_path):
    path = tmp_path / "source.zip"
    path.write_bytes(package())
    keys = []

    def handle(request):
        keys.append(request.headers.get("Idempotency-Key"))
        if kind == "upload":
            assert path.read_bytes() in request.read()
        if len(keys) == 1:
            raise httpx.ReadError("lost response", request=request)
        return httpx.Response(202, json={"id": "job", "status": "PENDING"})

    monkeypatch.setattr(
        cli,
        "client",
        lambda: httpx.Client(base_url="http://test", transport=httpx.MockTransport(handle)),
    )
    args = [kind, str(path) if kind == "upload" else "https://github.com/example/demo.git"]
    for _ in range(2):
        assert CliRunner().invoke(cli.app, args).exit_code == 0
    assert keys[0] and keys[0] == keys[1] != keys[2]


@pytest.mark.parametrize(
    "bad_response",
    [
        httpx.Response(504),
        httpx.Response(202, json={"id": {"bad": 1}}),
        httpx.Response(202, json={"id": "known"}),
    ],
)
def test_cli_recovers_ambiguous_receipts(bad_response, monkeypatch):
    keys = []

    def handle(request):
        keys.append(request.headers["Idempotency-Key"])
        if len(keys) == 1:
            return bad_response
        return httpx.Response(202, json={"id": "known", "status": "PENDING"})

    monkeypatch.setattr(
        cli,
        "client",
        lambda: httpx.Client(base_url="http://test", transport=httpx.MockTransport(handle)),
    )
    result = CliRunner().invoke(cli.app, ["scan", "https://github.com/example/repo.git"])
    assert result.exit_code == 0
    assert len(keys) == 2 and keys[0] == keys[1]


def test_cli_unconfirmed_gateway_response_prints_retry_key(monkeypatch):
    monkeypatch.setattr(
        cli,
        "client",
        lambda: httpx.Client(
            base_url="http://test", transport=httpx.MockTransport(lambda _: httpx.Response(502))
        ),
    )
    result = CliRunner().invoke(
        cli.app, ["scan", "https://github.com/example/repo.git", "--idempotency-key", "recover-me"]
    )
    assert result.exit_code == 1
    assert "--idempotency-key recover-me" in result.output


def test_cli_shows_original_key_if_recovery_request_is_rejected(monkeypatch):
    keys = []

    def handle(request):
        keys.append(request.headers["Idempotency-Key"])
        if len(keys) == 1:
            raise httpx.ReadError("receipt lost", request=request)
        return httpx.Response(429)

    monkeypatch.setattr(
        cli,
        "client",
        lambda: httpx.Client(base_url="http://test", transport=httpx.MockTransport(handle)),
    )
    result = CliRunner().invoke(cli.app, ["scan", "https://github.com/example/repo.git"])
    assert result.exit_code == 1
    assert keys[0] == keys[1]
    assert "--idempotency-key " + keys[0] in result.output
