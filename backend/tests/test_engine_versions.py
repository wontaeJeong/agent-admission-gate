import json

import pytest
from aag import scanners
from conftest import upload, wait_job


def test_grype_report_versions_reach_detail_and_comparison(client, monkeypatch):
    built = "2026-11-01T12:00:00Z"
    version = "0.120.1"

    async def command(argv, **kwargs):
        reports = {
            "grype": {
                "matches": [],
                "descriptor": {
                    "version": version,
                    "db": {
                        "status": {"schemaVersion": "6", "built": built, "valid": True},
                        "providers": {},
                    },
                },
            },
            "syft": {"descriptor": {"version": "1.54.1"}, "artifacts": []},
            "grant": {
                "version": "0.6.8",
                "run": {
                    "targets": [
                        {
                            "evaluation": {
                                "status": "compliant",
                                "findings": {"packages": []},
                                "summary": {"packages": {"total": 0}},
                            }
                        }
                    ]
                },
            },
        }
        return 0, json.dumps(reports[argv[0]]), ""

    monkeypatch.setattr(scanners.shutil, "which", lambda name: name)
    monkeypatch.setattr(scanners, "command", command)
    old = wait_job(client, upload(client, profile="full"))
    version, built = "0.120.2", "2026-11-02T12:00:00Z"
    new = wait_job(client, upload(client, profile="full"))
    engines = {e["name"]: e for e in new["result"]["engines"]}
    assert engines["grype"]["engine_version"] == version
    assert built in engines["grype"]["database_version"]
    assert engines["syft"]["database_applicable"] is False
    assert engines["grant"]["engine_version"] == "0.6.8"
    assert engines["builtin"]["engine_version"]

    comparison = client.get(
        f"/api/scans/{new['id']}/compare",
        params={"baseline_id": old["id"], "allow_unlinked": "true"},
    ).json()
    grype = next(e for e in comparison["current"]["engines"] if e["name"] == "grype")
    for field in ("engine_version", "database_version", "database_applicable"):
        assert grype[field] == engines["grype"][field]
    assert comparison["comparability"]["version_changes"] == {
        "grype": ["engine_version", "database_version"]
    }


def test_unavailable_historical_versions_are_unknown():
    from test_scan_comparison import compare, job

    old = job()
    new = job("new")
    new.result["engines"][0].update(engine_version="0.1.0", database_applicable=False)
    comparison = compare(old, new)
    assert comparison["baseline"]["engines"][0]["database_applicable"] is None
    assert not comparison["comparability"]["provenance_known"]
    assert comparison["comparability"]["version_changes"] == {}
    old.result["engines"][0].update(engine_version="0.1.0", database_applicable=False)
    assert compare(old, new)["comparability"]["provenance_known"]


@pytest.mark.parametrize("status", [None, [], {"valid": False}, {"error": "unavailable"}])
def test_invalid_grype_db_status_cannot_complete(status):
    with pytest.raises(scanners.ScannerContractError):
        scanners.normalize("grype", {"matches": [], "descriptor": {"db": {"status": status}}})


def test_installed_cisco_version_uses_the_executable_environment(tmp_path):
    env = tmp_path / "tools" / "cisco-ai-mcp-scanner"
    (env / "bin").mkdir(parents=True)
    (env / "pyvenv.cfg").touch()
    binary = env / "bin" / "mcp-scanner"
    binary.touch()
    link = tmp_path / "mcp-scanner"
    link.symlink_to(binary)
    metadata = env / "lib/python3.12/site-packages/cisco_ai_mcp_scanner-4.8.2.dist-info"
    metadata.mkdir(parents=True)
    (metadata / "METADATA").write_text("Name: cisco-ai-mcp-scanner\nVersion: 4.8.2\n")
    assert scanners.cisco_version("mcp", str(link)) == "4.8.2"
    assert scanners.cisco_version("skill", str(link)) is None


@pytest.mark.parametrize(
    "descriptor",
    [
        {},
        {"db": {}},
        {"db": {"status": {}}},
        {"db": {"error": "failed", "status": {"valid": True}}},
        {"db": {"valid": False, "status": {"valid": True}}},
    ],
)
def test_grype_requires_positive_uncontradicted_database_health(descriptor):
    with pytest.raises(scanners.ScannerContractError):
        scanners.normalize("grype", {"matches": [], "descriptor": descriptor})


@pytest.mark.parametrize(
    "built", ["2026-99-99T99:88:77Z", "2026-12-02X10:00:00+00:00", "2026-12-02T10:00:00", "unknown"]
)
def test_invalid_grype_build_date_is_unreported(built):
    fields = scanners.report_versions(
        "grype", {"descriptor": {"db": {"status": {"valid": True, "built": built}}}}
    )
    assert fields["database_version"] is None


@pytest.mark.parametrize(
    "severities,verdict", [(["unrated-value"], "REVIEW"), (["HIGH", "  "], "BLOCK")]
)
def test_unclassifiable_scanner_severity_preserves_other_risks_and_requires_rescan(
    client, monkeypatch, severities, verdict
):
    async def command(argv, **kwargs):
        payload = {
            "findings": [{"severity": value, "title": "Synthetic finding"} for value in severities],
            "is_safe": False,
        }
        return 0, json.dumps(payload), ""

    monkeypatch.setattr(scanners.shutil, "which", lambda name: name)
    monkeypatch.setattr(scanners, "command", command)
    job = wait_job(client, upload(client, {"SKILL.md": "Synthetic scanner input"}))
    assert job["verdict"] == verdict
    assert job["result"]["coverage_complete"] is False
    assert job["recovery"] == {
        "failed_engines": [{"name": "skill", "status": "partial"}],
        "requires_rescan": True,
        "risk_count": len(severities),
    }
    assert job["result"]["findings"][-1]["severity"] == "unknown"
