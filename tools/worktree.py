"""Local development settings for the checkout that contains this file."""

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT_GROUPS = 8000


def git_path(option):
    value = subprocess.check_output(
        ["git", "rev-parse", "--path-format=absolute", option], cwd=ROOT, text=True
    )
    return Path(value.strip()).resolve()


def port_slot(common, gitdir, digest):
    # Git removes each reservation when it removes/prunes the linked worktree.
    marker = gitdir / "aag-port-slot"
    with (common / "aag-port-slots.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if marker.exists():
            return int(marker.read_text())
        occupied = {
            int(path.read_text()) for path in (common / "worktrees").glob("*/aag-port-slot")
        }
        for offset in range(PORT_GROUPS):
            slot = (int(digest, 16) + offset) % PORT_GROUPS
            if slot not in occupied:
                temp = marker.with_suffix(".tmp")
                temp.write_text(str(slot))
                temp.replace(marker)
                return slot
    raise SystemExit("No free worktree port groups")


def settings():
    # Source archives still support the conventional single-checkout ports.
    linked = False
    if (ROOT / ".git").exists():
        common, gitdir = git_path("--git-common-dir"), git_path("--git-dir")
        linked = common != gitdir
    project = re.sub("[^a-z0-9_-]", "", ROOT.name.lower()).lstrip("-_") or "aag"
    api, web, e2e, compose = 8000, 5173, 8001, 8000
    if linked:
        digest = hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:16]
        base = 16000 + 4 * port_slot(common, gitdir, digest)
        api, web, e2e, compose = range(base, base + 4)
        project = f"aag-{digest}"

    ports = {}
    for name, default in (
        ("AAG_API_PORT", api),
        ("AAG_WEB_PORT", web),
        ("AAG_E2E_PORT", e2e),
        ("AAG_COMPOSE_PORT", compose),
    ):
        value = os.environ.get(name, str(default))
        if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= 65535:
            raise SystemExit(f"{name} must be a valid TCP port")
        ports[name] = str(int(value))
    if len({ports[k] for k in ("AAG_API_PORT", "AAG_WEB_PORT", "AAG_E2E_PORT")}) != 3:
        raise SystemExit("API, web and E2E ports must be distinct")
    return {**ports, "AAG_COMPOSE_PROJECT": project}


def main():
    config = settings()
    action, *args = sys.argv[1:]
    if action == "info":
        print(json.dumps(config, indent=2))
        return
    os.environ.update(config)
    os.chdir(ROOT)
    if action in ("api", "dev-api"):
        api = config["AAG_API_PORT"]
        public = config["AAG_WEB_PORT"] if action == "dev-api" else api
        os.environ.setdefault("AAG_PUBLIC_URL", f"http://localhost:{public}")
        command = [
            "uv",
            "run",
            "uvicorn",
            "aag.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            api,
            "--no-access-log",
        ]
    elif action == "compose":
        command = ["docker", "compose", "-p", config["AAG_COMPOSE_PROJECT"], *args]
    else:
        raise SystemExit("Expected info, api, dev-api or compose")
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
