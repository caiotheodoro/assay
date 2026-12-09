"""Generate append-only post-freeze declarations for changed source paths.

The script is intentionally conservative: it prints entries rather than editing
the governed deviation logs. A human/agent then appends exactly those entries,
never altering existing entries. This avoids silently missing a path while
keeping the append-only rule visible.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2_TAG = "v2-heldout-freeze-20261203T124237Z"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()


def changed_since(tag: str, prefix: str) -> list[str]:
    out = git("diff", "--name-only", tag, "HEAD", "--", prefix)
    return sorted(x for x in out.splitlines() if x)


def entries(paths: list[str], date: str, what: str, why: str) -> list[dict[str, str]]:
    return [
        {
            "path": path,
            "date": date,
            "what": what,
            "why": why,
            "effect_on_registered_result": "none: run records were made at the tag commit and are not re-made",
        }
        for path in paths
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default=V2_TAG)
    ap.add_argument("--prefix", default="src/assay")
    ap.add_argument("--date", required=True)
    ap.add_argument("--what", default="lint and type fixes, no behaviour change")
    ap.add_argument("--why", required=True)
    args = ap.parse_args(argv)
    print(
        json.dumps(
            entries(changed_since(args.tag, args.prefix), args.date, args.what, args.why), indent=1, sort_keys=True
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
