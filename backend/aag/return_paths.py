"""A narrow, shared-with-SPA allowlist for post-authentication destinations."""

import re
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from .scan_recovery import ENGINE_NAMES

_ROUTES = (
    (r"/", {"scope", "days", "tab"}),
    (r"/jobs", {"scope", "mine", "days", "status", "verdict", "q", "page", "profile", "ref"}),
    (r"/jobs/[A-Za-z0-9_-]+", {"tab", "severity", "engine", "q", "finding", "occurrence"}),
    (r"/jobs/[A-Za-z0-9_-]+/summary", set()),
    (r"/jobs/[A-Za-z0-9_-]+/compare", {"baseline"}),
    (r"/new", {"from", "mode"}),
    (r"/reviews", {"tab", "status", "workflow", "scope", "q", "page", "assignee", "stage", "sort"}),
    (r"/reviews/[A-Za-z0-9_-]+", {"tab"}),
    (r"/boards", {"kind", "q", "page"}),
    (r"/boards/[A-Za-z0-9_-]+", set()),
    (r"/api-keys", {"key"}),
    (r"/admin", {"tab", "exception", "key", "q", "page"}),
    (r"/notifications", {"view", "tab", "category", "page"}),
    (r"/notifications/open/[A-Za-z0-9_-]+", set()),
    (r"/search", {"q", "type", "scope", "cursor"}),
    (r"/(?:about|guide|device-clients|settings|coverage)", set()),
)


def normalize_return_to(value: str | None) -> str:
    if not value or len(value) > 2048 or not value.startswith("/"):
        return "/"
    try:
        decoded = unquote(value, errors="strict")
        if any(ord(c) < 32 or ord(c) == 127 for c in decoded) or "\\" in decoded:
            return "/"
        if "%" in decoded or decoded.startswith("//"):
            return "/"
        parsed = urlsplit(value)
        if parsed.scheme or parsed.netloc or unquote(parsed.path) != parsed.path:
            return "/"
        for pattern, allowed in _ROUTES:
            if re.fullmatch(pattern, parsed.path):
                pairs = parse_qsl(parsed.query, keep_blank_values=True)
                tabs = [v for k, v in pairs if k == "tab"]
                job_path = re.fullmatch(r"/jobs/[A-Za-z0-9_-]+", parsed.path)
                history = job_path and tabs == ["history"]
                request_context = (parsed.path == "/admin" and tabs == ["allowlist"]) or (
                    job_path and tabs == ["findings"] and _specific_finding(pairs)
                )
                request_target = request_context and sum(k == "request" for k, _ in pairs) == 1
                rerun_origins = [v for k, v in pairs if k == "from"]
                full_rerun = (
                    parsed.path == "/new"
                    and len(rerun_origins) == 1
                    and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", rerun_origins[0])
                    and [v for k, v in pairs if k == "mode"] in (["snapshot"], ["latest"])
                    and [v for k, v in pairs if k == "profile"] == ["full"]
                )
                query = urlencode(
                    [
                        (k, v)
                        for k, v in pairs
                        if v
                        if k in allowed
                        or (full_rerun and k == "profile")
                        or (history and _history_filter(k, v))
                        or (
                            request_target
                            and k == "request"
                            and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", v)
                        )
                        or (parsed.path == "/jobs" and k == "failed_engine" and v in ENGINE_NAMES)
                    ]
                )
                target = parsed.path + ("?" + query if query else "")
                return target if len(target) <= 2048 else "/"
    except (ValueError, UnicodeError):
        pass
    return "/"


def _history_filter(key, value):
    if key == "ref":
        return len(value) <= 200
    if key == "profile":
        return value in {"static", "full"}
    if key == "status":
        return value in {"PENDING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"}
    if key in {"page", "page_size"} and re.fullmatch(r"[1-9][0-9]{0,8}", value):
        return key == "page" or int(value) <= 100
    return False


def _specific_finding(pairs):
    findings = [v for k, v in pairs if k == "finding"]
    occurrences = [v for k, v in pairs if k == "occurrence"]
    return (
        len(findings) == 1
        and re.fullmatch(r"[a-f0-9]{64}", findings[0])
        and len(occurrences) == 1
        and re.fullmatch(r"0|[1-9][0-9]{0,9}", occurrences[0])
        and int(occurrences[0]) <= 2**31 - 1
    )
