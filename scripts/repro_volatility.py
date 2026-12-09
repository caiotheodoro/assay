#!/usr/bin/env python3
"""Write the committed provenance manifest for reproduction-volatile keys.

The input is four real artifacts: two `full_run.py` outputs and two seeded
`intervals.py` outputs produced in the same clean checkout. The manifest is a
cache of that comparison so archive exports and shallow checkouts do not need
git history to know why a key is allowed to move. It is not a headline
reproduction measurement; the fixture-only commands in the manifest are a
schema/volatility control.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay.runconfig import git_revision  # noqa: E402

FULL_RUN_COMMAND = (
    'ASSAY_APPROVE_ALL="reproduction volatility probe" uv run --extra adapters --extra openenv '
    "--extra tau2 --extra sweep python scripts/full_run.py --only fixture --allow-reduced --out <probe-run.json>"
)
INTERVALS_COMMAND = (
    "uv run --extra adapters --extra openenv --extra tau2 --extra sweep python scripts/intervals.py "
    "--results <probe-run.json> --resamples 10000 --seed 11 --out <probe-intervals.json>"
)


def read(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def differing_leaf_values(left: Any, right: Any, path: tuple[str, ...] = ()) -> list[dict[str, str]]:
    """Scalar leaf differences, with enough context to audit the key name."""

    if type(left) is not type(right):
        return [{"path": "/".join(path) or "$", "key": path[-1] if path else "$", "why": "type changed"}]
    if isinstance(left, dict):
        out = []
        for key in sorted(set(left) & set(right)):
            out.extend(differing_leaf_values(left[key], right[key], (*path, str(key))))
        # A key present in one artifact only is structural drift, never a
        # volatile scalar value. It is reported as a path but cannot join the
        # volatile-key allowlist through this mechanism.
        for key in sorted(set(left) ^ set(right)):
            out.append({"path": "/".join((*path, str(key))) or "$", "key": str(key), "why": "key presence changed"})
        return out
    if isinstance(left, list):
        out = []
        if len(left) != len(right):
            return [{"path": "/".join(path) or "$", "key": path[-1] if path else "$", "why": "list length changed"}]
        for index, (left_item, right_item) in enumerate(zip(left, right, strict=True)):
            out.extend(differing_leaf_values(left_item, right_item, (*path, str(index))))
        return out
    if left != right:
        return [{"path": "/".join(path) or "$", "key": path[-1] if path else "$", "why": "scalar value changed"}]
    return []


def artifact_descriptor(path: str, payload: Any) -> dict[str, Any]:
    return {
        "path": path,
        "sha256": sha256(path),
        "bytes": Path(path).stat().st_size,
        "top_level_keys": sorted(payload),
        "corpus_size": payload.get("corpus_size"),
        "resamples": payload.get("resamples"),
        "seed": payload.get("seed"),
    }


def build(run_a: str, run_b: str, intervals_a: str, intervals_b: str) -> dict[str, Any]:
    run_left, run_right = read(run_a), read(run_b)
    intervals_left, intervals_right = read(intervals_a), read(intervals_b)
    run_diffs = differing_leaf_values(run_left, run_right, ("full_run",))
    interval_diffs = differing_leaf_values(intervals_left, intervals_right, ("intervals",))
    differences = run_diffs + interval_diffs
    volatile = sorted({row["key"] for row in differences if row["why"] == "scalar value changed" and row["key"] != "$"})
    return {
        "measurement": "same-commit producer-output volatility probe for scripts/repro_diff.py",
        "scope": (
            "fixture-only reduced producer probe; it establishes which metadata keys move in this producer schema, "
            "and is not a headline corpus reproduction"
        ),
        "why_fixture_scope": (
            "the volatility question is about producer metadata, not detection content; the fixture ecosystem is "
            "local and deterministic, so two same-commit producer invocations can be compared without external "
            "resources"
        ),
        "producer_revision": git_revision(),
        "commands": {"full_run_each_side": FULL_RUN_COMMAND, "intervals_each_side": INTERVALS_COMMAND},
        "inputs": {
            "run_a": artifact_descriptor(run_a, run_left),
            "run_b": artifact_descriptor(run_b, run_right),
            "intervals_a": artifact_descriptor(intervals_a, intervals_left),
            "intervals_b": artifact_descriptor(intervals_b, intervals_right),
        },
        "differences": differences,
        "volatile_keys": volatile,
        "rule": (
            "scripts/repro_diff.py VOLATILE must equal volatile_keys exactly; keys absent from this list fail the "
            "headline comparison until a fresh same-commit probe proves them"
        ),
        "archive_note": (
            "this committed manifest is the provenance cache; reading it does not require .git, so archive exports "
            "and shallow checkouts test the same pinned evidence"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-a", required=True)
    parser.add_argument("--run-b", required=True)
    parser.add_argument("--intervals-a", required=True)
    parser.add_argument("--intervals-b", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    payload = build(args.run_a, args.run_b, args.intervals_a, args.intervals_b)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out}: volatile_keys={payload['volatile_keys']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
