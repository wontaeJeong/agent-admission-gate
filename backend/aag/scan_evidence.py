"""Derive expected scan work and validate the engine evidence stored for admission."""

from collections import Counter

from .llm import advisory_findings, systemone_probability
from .policy import valid_finding
from .scan_recovery import PROFILE_ENGINES, scan_recovery
from .scanners import ScannerContractError, normalize, report_versions, valid_grant_targets


def required_engine_runs(files, profile, osv_enabled):
    runs = Counter({name: 1 for name in PROFILE_ENGINES[profile]})
    if profile == "full" and osv_enabled:
        runs["osv"] = 1
    targets = {"SKILL.md": "skill", "tools.json": "mcp"}
    runs.update(targets[file.name] for file in files if file.name in targets)
    return dict(runs)


def matches_manifest(result):
    """Call after scan_recovery has validated engine records and finding structure."""
    expected = result.get("required_engine_runs")
    if not isinstance(expected, dict) or not all(
        type(n) is int and n > 0 for n in expected.values()
    ):
        return False
    engines = result["engines"]
    if expected != dict(Counter(e["name"] for e in engines)):
        return False
    by_engine = Counter()
    for engine in engines:
        count = engine.get("finding_count")
        if type(count) is not int or count < 0 or (engine.get("exit_code") == 1 and count == 0):
            return False
        by_engine[engine["name"]] += count
    findings = result["findings"]
    return all(isinstance(f.get("engine"), str) for f in findings) and by_engine == Counter(
        f["engine"] for f in findings
    )


def complete_sbom(result):
    sbom = result.get("sbom")
    packages = sbom.get("packages") if isinstance(sbom, dict) else None
    if not isinstance(packages, list):
        return False
    for pkg in packages:
        if (
            not isinstance(pkg, dict)
            or not nonempty(pkg.get("name"))
            or not isinstance(pkg.get("version"), str)
            or (pkg.get("purl") is not None and not isinstance(pkg["purl"], str))
            or not isinstance(pkg.get("licenses"), list)
        ):
            return False
        for license in pkg["licenses"]:
            if not isinstance(license, dict) or not isinstance(
                license.get("spdxExpression", license.get("value")), str
            ):
                return False
    for engine in result["engines"]:
        if engine["name"] in ("syft", "grant"):
            if type(engine.get("packages")) is not int or engine["packages"] != len(packages):
                return False
    # Syft derives license findings from this same package projection.
    expected = normalize("syft", {"artifacts": packages})
    actual = [f for f in result["findings"] if f["engine"] == "syft"]
    return Counter((f["fingerprint"], f["severity"]) for f in expected) == Counter(
        (f["fingerprint"], f["severity"]) for f in actual
    )


def valid_systemone_advice(advice, settings):
    try:
        probability = systemone_probability(advice.get("answers"))
    except ValueError:
        return False
    return (
        advice.get("runtime") == settings.systemone_runtime
        and type(advice.get("threshold")) in (int, float)
        and advice["threshold"] == settings.systemone_review_threshold
        and type(advice.get("probability")) in (int, float)
        and advice["probability"] == probability
        and advice["needs_review"] == (probability >= settings.systemone_review_threshold)
    )


def engine_evidence(job, settings):
    if scan_recovery(job)["requires_rescan"] or not matches_manifest(job.result):
        return False
    findings, engines = job.result["findings"], job.result["engines"]
    required = job.result["required_engine_runs"]
    unconditional = {name: n for name, n in required.items() if name not in ("skill", "mcp")}
    if unconditional != required_engine_runs([], job.profile, settings.osv_enabled):
        return False
    observed = {e["name"] for e in engines}
    if not all(valid_finding(f) and f["engine"] in observed for f in findings):
        return False
    for engine in engines:
        name = engine["name"]
        if engine["required"] is not True or engine["status"] != "completed":
            return False
        db_applicable = name in ("grype", "osv")
        if engine.get("database_applicable") is not db_applicable:
            return False
        if name == "builtin":
            if (
                type(engine.get("files_scanned")) is not int
                or engine["files_scanned"] < 1
                or engine.get("truncated") is not False
                or engine.get("skipped") != []
            ):
                return False
        if name not in ("llm", "builtin"):
            if type(engine.get("exit_code")) is not int or engine["exit_code"] not in (0, 1):
                return False
        if name == "grant" and not valid_grant_targets(
            engine.get("targets"), engine.get("packages"), findings
        ):
            return False
        if name == "grype":
            try:
                versions = report_versions("grype", {"descriptor": {"db": engine.get("database")}})
            except ScannerContractError:
                return False
            if not versions["database_version"] or versions["database_version"] != engine.get(
                "database_version"
            ):
                return False
        # Cisco can run outside a versioned distribution and OSV reports no DB/build version.
        # The scanner_revision binds these tools; a missing engine run is still incomplete.
        if name not in ("llm", "skill", "mcp", "osv") and not nonempty(
            engine.get("engine_version")
        ):
            return False
    if job.profile == "static":
        return True
    advice = job.result.get("llm")
    model_findings = [f | {"suppressed": False} for f in findings if f["engine"] == "llm"]
    return (
        complete_sbom(job.result)
        and settings.llm_provider != "disabled"
        and isinstance(advice, dict)
        and type(advice.get("needs_review")) is bool
        and isinstance(advice.get("reason"), str)
        and model_findings == advisory_findings(advice)
        and (settings.llm_provider != "systemone" or valid_systemone_advice(advice, settings))
    )


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())
