"""Compare a fresh headline run with the committed one. Exit 1 on any difference."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Provenance/timing keys only. This list is deliberately short: environment
# detection sets, provider availability, and every interval arm are compared.
VOLATILE = {"assay_revision", "seconds", "wall_seconds", "generated_at", "host"}


def read(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def strip(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def compare(fresh_run: dict, committed_run: dict, fresh_intervals: dict, committed_intervals: dict) -> list[str]:
    bad: list[str] = []
    fresh = fresh_run
    committed = committed_run
    if set(fresh["per_env"]) != set(committed["per_env"]):
        bad.append(f"environments differ: {sorted(set(fresh['per_env']) ^ set(committed['per_env']))}")
    for env in sorted(set(fresh["per_env"]) & set(committed["per_env"])):
        for key in ("assay_detected", "missed", "spurious", "unchecked", "planted"):
            fresh_values = sorted(fresh["per_env"][env][key])
            committed_values = sorted(committed["per_env"][env][key])
            if fresh_values != committed_values:
                bad.append(f"{env}.{key}: committed={committed_values} fresh={fresh_values}")
    if fresh.get("unavailable"):
        bad.append(f"providers unavailable: {sorted(fresh['unavailable'])}")
    if strip(fresh_intervals["arms"]) != strip(committed_intervals["arms"]):
        bad.append("intervals.json arms differ")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh-run", required=True)
    ap.add_argument("--fresh-intervals", required=True)
    ap.add_argument("--committed-run", default=str(ROOT / "results/full_run.json"))
    ap.add_argument("--committed-intervals", default=str(ROOT / "results/intervals.json"))
    args = ap.parse_args(argv)
    bad = compare(
        read(args.fresh_run), read(args.committed_run), read(args.fresh_intervals), read(args.committed_intervals)
    )
    if bad:
        print("\n".join(bad), file=sys.stderr)
    else:
        print("headline reproduced")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
