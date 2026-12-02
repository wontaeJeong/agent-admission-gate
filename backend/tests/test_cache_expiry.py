from types import SimpleNamespace

import pytest
from aag import service
from aag.models import Job
from conftest import upload, wait_job


def test_cache_hits_expire_from_engine_start(app, client, monkeypatch):
    now = 1000
    monkeypatch.setattr(service, "time", SimpleNamespace(time=lambda: now))
    app.state.settings.cache_seconds = 60
    scan = service.builtin_scan

    def timed_scan(files, root):
        nonlocal now
        now += 10
        return scan(files, root)

    monkeypatch.setattr(service, "builtin_scan", timed_scan)
    first = wait_job(client, upload(client))
    assert first["completed_at"] == 1010
    for now in (1020, 1059):
        hit = wait_job(client, upload(client))
        assert hit["cached_from"] == first["id"]
        assert hit["completed_at"] == now

    now = 1060
    fresh = wait_job(client, upload(client))
    assert fresh["cached_from"] is None
    assert first["result"]["engine_started_at"] == 1000
    assert hit["result"]["engine_started_at"] == 1000
    assert fresh["result"]["engine_started_at"] == 1060


@pytest.mark.parametrize("legacy_copy", [False, True])
def test_cache_with_unknown_original_time_runs_engines(app, client, legacy_copy):
    first = wait_job(client, upload(client))
    with app.state.db.session.begin() as session:
        row = session.get(Job, first["id"])
        row.result = {k: v for k, v in row.result.items() if k != "engine_started_at"}
        if legacy_copy:
            row.cached_from = "unavailable-original"
    fresh = wait_job(client, upload(client))
    assert fresh["cached_from"] is None
    assert fresh["result"]["engine_started_at"] > 0


def test_cache_with_missing_engine_evidence_runs_a_new_scan(app, client):
    first = wait_job(client, upload(client))
    with app.state.db.session.begin() as session:
        row = session.get(Job, first["id"])
        row.result = {**row.result, "engines": []}
    fresh = wait_job(client, upload(client))
    assert fresh["cached_from"] is None
    assert fresh["result"]["engines"][0]["name"] == "builtin"
    assert not fresh["recovery"]["requires_rescan"]


@pytest.mark.parametrize("change", [{"severity": "undefined"}, {"fingerprint": None}])
def test_cache_with_unclassifiable_finding_runs_engines_again(app, client, change):
    files = {"run.py": "fetch('https://example.org')"}
    first = wait_job(client, upload(client, files))
    with app.state.db.session.begin() as session:
        row = session.get(Job, first["id"])
        row.result = {**row.result, "findings": [row.result["findings"][0] | change]}
    fresh = wait_job(client, upload(client, files))
    assert fresh["cached_from"] is None
    assert fresh["result"]["findings"] == first["result"]["findings"]
