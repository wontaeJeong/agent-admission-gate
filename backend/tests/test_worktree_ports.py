from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from runpy import run_path

import pytest

worktree = run_path(str(Path(__file__).resolve().parents[2] / "tools/worktree.py"))


def test_simultaneous_checkouts_resolve_hash_collisions_and_keep_ports(tmp_path):
    dirs = [tmp_path / "worktrees" / str(i) for i in range(4)]
    for path in dirs:
        path.mkdir(parents=True)
    allocate = worktree["port_slot"]
    with ThreadPoolExecutor(max_workers=4) as executor:
        slots = list(executor.map(lambda path: allocate(tmp_path, path, "ffff"), dirs))
    assert len(set(slots)) == len(dirs)
    assert slots == [allocate(tmp_path, path, "ffff") for path in dirs]


def test_invalid_e2e_port_is_rejected(monkeypatch):
    monkeypatch.setenv("AAG_E2E_PORT", "65536")
    with pytest.raises(SystemExit, match="AAG_E2E_PORT"):
        worktree["settings"]()
