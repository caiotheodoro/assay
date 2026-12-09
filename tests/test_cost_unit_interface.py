"""Scratch-safe producer interface for the missed-CRITICAL cost bound."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "cost_unit.py"
CANONICAL = ROOT / "results" / "cost_unit.json"


def invoke(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_out_writes_a_byte_identical_scratch_copy(tmp_path):
    out = tmp_path / "cost_unit.json"
    proc = invoke("--out", str(out))
    assert proc.returncode == 0, proc.stderr
    assert out.read_bytes() == CANONICAL.read_bytes()


def test_check_compares_canonical_bytes_without_rewriting_them():
    before_bytes = CANONICAL.read_bytes()
    before_stat = CANONICAL.stat()
    proc = invoke("--check")
    assert proc.returncode == 0, proc.stderr
    assert "reproduces byte-for-byte" in proc.stdout
    after_stat = CANONICAL.stat()
    assert CANONICAL.read_bytes() == before_bytes
    assert (after_stat.st_mtime_ns, after_stat.st_size) == (before_stat.st_mtime_ns, before_stat.st_size)


def test_check_rejects_a_mismatch_without_rewriting_the_target(tmp_path):
    out = tmp_path / "cost_unit.json"
    mutated = CANONICAL.read_bytes() + b"\n"
    out.write_bytes(mutated)
    proc = invoke("--out", str(out), "--check")
    assert proc.returncode == 1
    assert "cost unit differs" in proc.stderr
    assert out.read_bytes() == mutated
