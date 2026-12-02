import json
import os
import re
import time
import uuid
from pathlib import Path

import httpx
import typer

app = typer.Typer(help="Agent Admission Gate REST client")


def client():
    token = os.environ.get("AAG_API_KEY", "")
    return httpx.Client(
        base_url=os.environ.get("AAG_URL", "http://localhost:8000").rstrip("/"),
        headers={"Authorization": "Bearer " + token},
        timeout=40,
        follow_redirects=False,
    )


def show(r):
    r.raise_for_status()
    typer.echo(json.dumps(r.json(), ensure_ascii=False, indent=2))


def scan_path(scan_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", scan_id):
        raise typer.BadParameter("Invalid scan ID")
    return "/api/scans/" + scan_id


def show_scan(c, response, wait):
    response.raise_for_status()
    result = response.json()
    if wait:
        path = scan_path(result["id"])
        while result["status"] in {"PENDING", "RUNNING"}:
            time.sleep(2)
            response = c.get(path)
            response.raise_for_status()
            result = response.json()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if wait and result["status"] != "COMPLETED":
        raise typer.Exit(1)
    if wait and result["effective_verdict"] != "ALLOW":
        raise typer.Exit(2)


def submit_with_key(post, key):
    key = key if key is not None else uuid.uuid4().hex
    if not re.fullmatch(r"[A-Za-z0-9._~-]{1,128}", key):
        raise typer.BadParameter("Invalid idempotency key")
    for attempt in range(2):
        try:
            response = post({"Idempotency-Key": key})
            if response.is_server_error:
                continue
            response.raise_for_status()
            receipt = response.json()
            if isinstance(receipt, dict) and isinstance(receipt.get("id"), str):
                if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", receipt["id"]) and receipt.get(
                    "status"
                ) in ("PENDING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"):
                    return response
        except httpx.HTTPStatusError:
            if attempt == 0:
                raise
            break
        except (httpx.TransportError, ValueError):
            continue
    typer.echo(f"Submission unconfirmed. Retry with --idempotency-key {key}", err=True)
    raise typer.Exit(1)


@app.command()
def scan(
    url: str,
    profile: str = "static",
    ref: str | None = None,
    wait: bool = False,
    force: bool = False,
    idempotency_key: str | None = None,
):
    """Scan an HTTPS Git repository. Exit 2 for REVIEW/BLOCK, 1 for failure."""
    with client() as c:
        body = {"url": url, "profile": profile, "ref": ref, "force_rescan": force}
        response = submit_with_key(
            lambda headers: c.post("/api/scans", json=body, headers=headers), idempotency_key
        )
        show_scan(c, response, wait)


@app.command()
def upload(
    path: Path, profile: str = "static", wait: bool = False, idempotency_key: str | None = None
):
    """Submit a ZIP archive and optionally wait for its verdict."""
    with client() as c:
        with path.open("rb") as f:

            def post(headers):
                f.seek(0)
                return c.post(
                    "/api/scans/upload",
                    files={"file": (path.name, f, "application/zip")},
                    data={"profile": profile},
                    headers=headers,
                )

            response = submit_with_key(post, idempotency_key)
        show_scan(c, response, wait)


@app.command()
def wait(scan_id: str):
    """Wait for an existing scan and print its terminal result."""
    with client() as c:
        show_scan(c, c.get(scan_path(scan_id)), True)


@app.command()
def get(scan_id: str):
    with client() as c:
        show(c.get("/api/scans/" + scan_id))


@app.command()
def device_login(client_id: str):
    """Print the issued token once; store it in your own secret manager."""
    with client() as c:
        r = c.post("/api/device/authorize", json={"client_id": client_id})
        r.raise_for_status()
        flow = r.json()
        typer.echo(f"Open {flow['verification_uri']} and enter {flow['user_code']}")
        deadline, interval = time.monotonic() + flow["expires_in"], flow["interval"]
        while time.monotonic() < deadline:
            time.sleep(interval)
            r = c.post(
                "/api/device/token",
                json={"client_id": client_id, "device_code": flow["device_code"]},
            )
            if r.status_code == 200:
                typer.echo(r.json()["access_token"])
                return
            error = r.json().get("error")
            if error == "slow_down":
                interval += 5
            elif error != "authorization_pending":
                raise typer.BadParameter(error or "Device authorization failed")
        raise typer.BadParameter("Authorization expired")


@app.command()
def create_local_user(username: str, reviewer: bool = False, admin: bool = False):
    """Create a development user with a prompted password; disabled in OIDC/stg/prod."""
    from sqlalchemy import select

    from .auth import password_hash
    from .config import get_settings
    from .db import Database, audit
    from .models import User

    settings = get_settings()
    if settings.auth_mode != "local" or settings.environment not in {"development", "test"}:
        raise typer.BadParameter("Local users are only supported in development")
    if not username.strip() or len(username) > 120:
        raise typer.BadParameter("Username must contain 1–120 characters")
    password = typer.prompt("Password", hide_input=True, confirmation_prompt=True)
    if len(password) < 12:
        raise typer.BadParameter("Password must contain at least 12 characters")
    db = Database(settings.database_url)
    db.create()
    with db.session.begin() as s:
        if s.scalar(select(User).where(User.subject == "local:" + username)):
            raise typer.BadParameter("User already exists")
        user = User(
            subject="local:" + username,
            name=username,
            role="admin" if admin else "user",
            reviewer=reviewer,
            password_hash=password_hash(password),
        )
        s.add(user)
        s.flush()
        audit(s, None, "user.local_create", user.id, role=user.role, reviewer=reviewer)
    typer.echo("Created " + username)


@app.command()
def prune_notifications(batch_size: int = typer.Option(5000, min=1, max=50000)):
    """Delete one bounded batch of inbox records older than 90 days (operator DB access)."""
    from .config import get_settings
    from .db import Database
    from .notifications import prune_notifications as prune

    db = Database(get_settings().database_url)
    try:
        with db.session.begin() as s:
            deleted = prune(s, batch_size=batch_size)
        typer.echo(f"Deleted {deleted} expired notifications")
    finally:
        db.engine.dispose()


@app.command()
def reindex_findings(batch_size: int = typer.Option(100, min=1, max=1000)):
    """Backfill safe finding search projections (operator DB access)."""
    from .config import get_settings
    from .db import Database
    from .search_index import reindex_findings as reindex

    db = Database(get_settings().database_url)
    try:
        count = sum(reindex(db, batch_size=batch_size))
        typer.echo(f"Indexed {count} completed scans")
    finally:
        db.engine.dispose()


@app.command()
def remind_expirations(
    batch_size: int = typer.Option(500, min=1, max=500),
    max_batches: int = typer.Option(20, min=1, max=20),
    dry_run: bool = False,
):
    """Store bounded in-app reminders; dry-run previews candidates without any writes."""
    from dataclasses import asdict

    from .config import get_settings
    from .db import Database
    from .expiration_reminders import emit_due_expirations

    try:
        settings = get_settings()
    except Exception:
        typer.echo(json.dumps({"status": "failed", "error_code": "run_failed"}))
        raise typer.Exit(1) from None
    if not settings.expiry_reminders_enabled and not dry_run:
        typer.echo(json.dumps({"status": "disabled", "scanned": 0, "emitted": 0, "skipped": 0}))
        return
    db = None
    try:
        db = Database(settings.database_url, read_only=dry_run)
        result = emit_due_expirations(
            db, batch_size=batch_size, max_batches=max_batches, dry_run=dry_run
        )
    except Exception:
        # SQL/driver exceptions can include credentials, statements and parameters.
        typer.echo(json.dumps({"status": "failed", "error_code": "database_failed"}))
        raise typer.Exit(1) from None
    finally:
        if db is not None:
            db.engine.dispose()
    typer.echo(json.dumps({**asdict(result), "dry_run": dry_run}))
    if result.status == "failed":
        raise typer.Exit(1)
