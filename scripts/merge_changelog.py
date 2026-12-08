#!/usr/bin/env python3
"""Merge changelog fragments into docs/CHANGELOG.md.

Fragments live in docs/changelog/NN-slug.md and are concatenated in numeric NN
order under the existing table. Keeping them separate is what lets several
workstreams record findings at once without fighting over one file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAGMENTS = ROOT / "docs" / "changelog"
TARGET = ROOT / "docs" / "CHANGELOG.md"
MARKER = "<!-- fragments below; edit docs/changelog/, not here -->"


def fragment_key(path: Path) -> tuple[int, str]:
    """Numeric NN order, not lexical order: 10 sorts before 11, not before 100."""
    prefix, sep, _ = path.name.partition("-")
    if not sep or not prefix.isdigit():
        raise ValueError(f"changelog fragment is not named NN-slug.md: {path.name}")
    return int(prefix), path.name


def merged_text(current: str, fragment_dir: Path = FRAGMENTS) -> str:
    rows: list[str] = []
    for path in sorted(fragment_dir.glob("[0-9]*.md"), key=fragment_key):
        body = path.read_text().strip()
        if body:
            rows.append(f"<!-- from {path.name} -->\n{body}")

    head = current.split(MARKER)[0].rstrip()
    if not rows:
        return head + "\n"
    return head + "\n\n" + MARKER + "\n" + "\n".join(rows) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if the merge is stale")
    args = ap.parse_args(argv)

    current = TARGET.read_text()
    merged = merged_text(current)

    if args.check:
        if merged != current:
            print("CHANGELOG.md is stale; run scripts/merge_changelog.py", file=sys.stderr)
            return 1
        print("changelog up to date")
        return 0

    TARGET.write_text(merged)
    print(f"merged {sum(1 for p in FRAGMENTS.glob('[0-9]*.md') if p.read_text().strip())} fragment(s) into {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
