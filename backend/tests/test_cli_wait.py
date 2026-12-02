import json

import httpx
import pytest
from aag import cli
from typer.testing import CliRunner


@pytest.mark.parametrize("command", ["scan", "upload", "wait"])
@pytest.mark.parametrize(
    ("status", "verdict", "exit_code"),
    [
        ("COMPLETED", "ALLOW", 0),
        ("COMPLETED", "REVIEW", 2),
        ("COMPLETED", "BLOCK", 2),
        ("FAILED", None, 1),
        ("CANCELLED", None, 1),
    ],
)
def test_wait_commands_poll_and_share_terminal_exit(
    command, status, verdict, exit_code, tmp_path, monkeypatch
):
    archive = tmp_path / "fixture.zip"
    archive.write_bytes(b"fixture")
    calls = []
    states = iter([("PENDING", None), ("RUNNING", None), (status, verdict)])

    def handle(request):
        calls.append((request.method, request.url.path))
        state, decision = next(states)
        return httpx.Response(
            200,
            json={
                "id": "known",
                "status": state,
                "verdict": "BLOCK",
                "effective_verdict": decision,
            },
        )

    monkeypatch.setattr(
        cli,
        "client",
        lambda: httpx.Client(base_url="http://test", transport=httpx.MockTransport(handle)),
    )
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    args = {
        "scan": ["scan", "https://example.org/a.git", "--wait"],
        "upload": ["upload", str(archive), "--wait"],
        "wait": ["wait", "known"],
    }[command]
    result = CliRunner().invoke(cli.app, args)
    assert result.exit_code == exit_code, result.output
    assert json.loads(result.output)["status"] == status
    get = ("GET", "/api/scans/known")
    first = {"scan": ("POST", "/api/scans"), "upload": ("POST", "/api/scans/upload"), "wait": get}[
        command
    ]
    assert calls == [first, get, get]


@pytest.mark.parametrize("command", ["scan", "upload"])
def test_submission_without_wait_prints_receipt_without_polling(command, tmp_path, monkeypatch):
    archive = tmp_path / "fixture.zip"
    archive.write_bytes(b"fixture")
    calls = []

    def handle(request):
        calls.append(request.method)
        return httpx.Response(202, json={"id": "known", "status": "PENDING"})

    monkeypatch.setattr(
        cli,
        "client",
        lambda: httpx.Client(base_url="http://test", transport=httpx.MockTransport(handle)),
    )
    result = CliRunner().invoke(
        cli.app, [command, str(archive) if command == "upload" else "https://example.org/a.git"]
    )
    assert result.exit_code == 0
    assert json.loads(result.output)["id"] == "known"
    assert calls == ["POST"]
