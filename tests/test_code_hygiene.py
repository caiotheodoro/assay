"""Engineering hygiene gates that do not rewrite frozen measurement files."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_TOUCH = {
    "src/assay/sandbox.py",
    "src/assay/adapters/inspect_ai_adapter.py",
    "src/assay/contained.py",
    "pyproject.toml",
    "uv.lock",
    "scripts/run_v2_heldout.py",
    "scripts/freeze_v2_heldout.py",
    "scripts/r8_rebuild.py",
    "scripts/r9_rebuild_register.py",
}


def test_active_lane_and_frozen_files_are_not_diffed_in_this_worktree():
    proc = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=ROOT, text=True, capture_output=True)
    assert proc.returncode == 0
    assert not (set(proc.stdout.splitlines()) & FORBIDDEN_TOUCH)


def test_lint_config_preserves_byte_frozen_and_declared_files():
    ruff = (ROOT / "ruff.toml").read_text()
    mypy = (ROOT / "mypy.ini").read_text()
    for name in ("heldout.py", "rebuild.py", "sweep.py", "metrics.py", "sandbox.py", "inspect_ai_adapter.py"):
        assert name in ruff
        assert name.removesuffix(".py") in mypy


def test_lint_versions_are_exactly_locked():
    lock = (ROOT / "tools/lint/uv.lock").read_text()
    assert 'name = "ruff"\nversion = "0.14.8"' in lock
    assert 'name = "mypy"\nversion = "1.18.1"' in lock
