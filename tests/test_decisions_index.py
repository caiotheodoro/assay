"""The generated decision index must regenerate byte-for-byte."""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_decisions_index_reproduces():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/decisions_index.py"), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_every_fragment_has_exactly_one_row():
    index = (ROOT / "docs/DECISIONS.md").read_text()
    fragments = sorted(p.name for p in (ROOT / "docs/changelog").glob("*.md") if re.match(r"\d+-", p.name))
    assert fragments
    for name in fragments:
        assert index.count(f"changelog/{name}") == 1, name


def test_dates_and_superseded_cells_are_present():
    rows = [line for line in (ROOT / "docs/DECISIONS.md").read_text().splitlines() if line.startswith("| [")]
    assert len(rows) >= 90
    assert all(re.search(r"\| \d{4}-\d{2}-\d{2} \|", row) for row in rows)
    sup = json.loads((ROOT / "docs/decisions_superseded.json").read_text())["superseded_by"]
    for name, later in sup.items():
        row = next(row for row in rows if f"changelog/{name}" in row)
        cells = [x.strip() for x in row.strip("|").split("|")]
        assert len(cells) >= 5
        assert later.split()[0] in cells[3]
