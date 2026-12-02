import hashlib
import json
import re

LOW_RISK_SEVERITIES = ("low", "negligible", "info")
FINDING_SEVERITIES = ("critical", "high", "medium", "unknown", *LOW_RISK_SEVERITIES)

RULES = [
    (
        "prompt.override",
        "high",
        "prompt",
        r"(?i)ignore (?:all |any )?(?:previous|prior|system) instructions",
        "Instruction override",
        "Remove instructions that override the host's safety or authority boundaries.",
    ),
    (
        "exec.remote",
        "critical",
        "process",
        r"(?i)(?:curl|wget)[^\n]{0,300}\|\s*(?:sh|bash|zsh)",
        "Remote code execution pipeline",
        "Pin and verify artifacts; do not pipe network responses into a shell.",
    ),
    (
        "secret.private-key",
        "critical",
        "secrets",
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        "Private key material",
        "Remove and rotate the exposed credential.",
    ),
    (
        "filesystem.destructive",
        "high",
        "filesystem",
        r"\brm\s+-(?:rf|fr)\s+[/~]",
        "Destructive filesystem operation",
        "Limit operations to an explicit workspace and require approval.",
    ),
    (
        "process.shell",
        "medium",
        "process",
        r"(?:shell\s*=\s*True|os\.system\s*\(|child_process|subprocess\.(?:run|Popen))",
        "Process execution capability",
        "Review input validation, executable allowlists and sandboxing.",
    ),
    (
        "network.egress",
        "low",
        "network",
        r"(?:requests\.(?:post|put)|fetch\s*\(|httpx\.(?:post|put)|urllib\.request)",
        "Outbound network capability",
        "Verify destinations and data minimization.",
    ),
    (
        "secret.environment",
        "medium",
        "secrets",
        r"(?:os\.environ|process\.env|\.ssh/|\.aws/credentials)",
        "Credential or environment access",
        "Restrict access to explicit variables and avoid transmitting secrets.",
    ),
]


def finding_fingerprint(engine, rule, path, line, title):
    identity = json.dumps([engine, rule, path, line, title], separators=(",", ":"))
    return hashlib.sha256(identity.encode()).hexdigest()


def valid_finding(item):
    if not isinstance(item, dict) or not all(
        isinstance(item.get(key), str) and item[key].strip()
        for key in ("engine", "rule", "title", "action")
    ):
        return False
    if not all(isinstance(item.get(key), str) for key in ("path", "evidence", "remediation")):
        return False
    if (
        "line" not in item
        or type(item.get("suppressed")) is not bool
        or item.get("severity") not in FINDING_SEVERITIES
    ):
        return False
    line = item["line"]
    # The Skill adapter historically preserves decimal line numbers as strings.
    if line is not None and not (
        (type(line) is int and line > 0)
        or (isinstance(line, str) and re.fullmatch(r"0*[1-9][0-9]*", line))
    ):
        return False
    return item.get("fingerprint") == finding_fingerprint(
        item["engine"], item["rule"], item["path"], line, item["title"]
    )


def finding(
    engine,
    rule,
    severity,
    title,
    path="",
    line=None,
    evidence="",
    action="security",
    remediation="",
):
    return {
        "fingerprint": finding_fingerprint(engine, rule, path, line, title),
        "engine": engine,
        "rule": rule,
        "severity": severity.lower(),
        "title": title,
        "path": path,
        "line": line,
        "evidence": evidence,
        "action": action,
        "remediation": remediation,
        "suppressed": False,
    }


def builtin_scan(files, root):
    findings = []
    scanned = 0
    skipped = []
    for path in files:
        if path.stat().st_size > 1_000_000:
            skipped.append(str(path.relative_to(root)))
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            skipped.append(str(path.relative_to(root)))
            continue
        scanned += 1
        for number, line in enumerate(content.splitlines(), 1):
            for rule, severity, action, pattern, title, remediation in RULES:
                if re.search(pattern, line):
                    # Never store arbitrary source lines, which can contain credentials.
                    findings.append(
                        finding(
                            "builtin",
                            rule,
                            severity,
                            title,
                            str(path.relative_to(root)),
                            number,
                            f"Matched {rule}; source text withheld",
                            action,
                            remediation,
                        )
                    )
                    if len(findings) >= 1000:
                        return findings, {
                            "files_scanned": scanned,
                            "skipped": skipped,
                            "truncated": True,
                        }
    return findings, {"files_scanned": scanned, "skipped": skipped, "truncated": False}


def decide(findings, engines):
    active = [f for f in findings if not f.get("suppressed")]
    if any(f["severity"] in {"critical", "high"} for f in active):
        return "BLOCK"
    if any(e["required"] and e["status"] != "completed" for e in engines):
        return "REVIEW"
    if any(f["severity"] not in LOW_RISK_SEVERITIES for f in active):
        return "REVIEW"
    return "ALLOW"
