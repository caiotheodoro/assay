"""The generated changelog must regenerate byte-for-byte."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_changelog_merge_reproduces():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/merge_changelog.py"), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
