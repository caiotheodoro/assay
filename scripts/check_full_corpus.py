"""Fail-closed structural validation for a fresh full-corpus run.

This is not the exact stochastic-reproduction comparison. It checks the part CI
can honestly require: every provider was available, the committed environment
set was present, no environment was held out or silently reduced away, and the
bare model-free arm surface is complete. Detection content is left to
``scripts/repro_diff.py`` because exact equality with one stochastic realization
is probabilistic rather than a deterministic invariant.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import repro_diff

ROOT = Path(__file__).resolve().parents[1]


def read(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_full_corpus(fresh: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    bad: list[str] = []
    for key in ("per_env", "arms", "arm_detections", "runtime_availability", "unscored"):
        if key not in fresh:
            bad.append(f"fresh run is missing {key}")
            return bad
        if key not in expected:
            bad.append(f"committed run is missing {key}")
            return bad

    fresh_envs = set(fresh["per_env"])
    expected_envs = set(expected["per_env"])
    if fresh_envs != expected_envs:
        bad.append(
            "environment set differs: "
            f"missing={sorted(expected_envs - fresh_envs)} unexpected={sorted(fresh_envs - expected_envs)}"
        )
    if fresh.get("corpus_size") != len(fresh_envs):
        bad.append(f"corpus_size {fresh.get('corpus_size')} does not equal per_env size {len(fresh_envs)}")
    if fresh.get("audited_size") != len(fresh_envs):
        bad.append(f"audited_size {fresh.get('audited_size')} does not equal per_env size {len(fresh_envs)}")
    if fresh.get("unscored"):
        bad.append(f"environments held out of scoring: {sorted(fresh['unscored'])}")
    if fresh.get("unavailable"):
        bad.append(f"providers unavailable: {sorted(fresh['unavailable'])}")

    expected_runtime = set(expected["runtime_availability"])
    fresh_runtime = fresh["runtime_availability"]
    if set(fresh_runtime) != expected_runtime:
        missing = sorted(expected_runtime - set(fresh_runtime))
        unexpected = sorted(set(fresh_runtime) - expected_runtime)
        bad.append(f"runtime provider set differs: missing={missing} unexpected={unexpected}")
    not_ok = {name: state for name, state in fresh_runtime.items() if state != "ok"}
    if not_ok:
        bad.append(f"runtime providers not ok: {not_ok}")

    bare = set(repro_diff.BARE_MODEL_FREE_ARMS)
    if set(fresh["arms"]) != bare:
        bad.append(f"bare model-free arms differ: {sorted(set(fresh['arms']) ^ bare)}")
    if set(fresh["arm_detections"]) != bare:
        bad.append(f"bare model-free arm_detections differ: {sorted(set(fresh['arm_detections']) ^ bare)}")
    for arm in bare & set(fresh["arm_detections"]):
        missing = sorted(fresh_envs - set(fresh["arm_detections"][arm]))
        if missing:
            bad.append(f"{arm} has no detection row for environments: {missing}")

    required_detection_fields = {"planted", "assay_detected", "missed", "unchecked", "spurious"}
    for env in sorted(fresh_envs & expected_envs):
        row = fresh["per_env"][env]
        if set(row) != required_detection_fields:
            bad.append(f"{env} per_env fields differ: {sorted(set(row) ^ required_detection_fields)}")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh-run", required=True)
    ap.add_argument("--expected-run", default=str(ROOT / "results/full_run.json"))
    args = ap.parse_args(argv)
    try:
        fresh = read(args.fresh_run)
        expected = read(args.expected_run)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"full-corpus validation input refused: {exc}", file=sys.stderr)
        return 2
    if not isinstance(fresh, dict) or not isinstance(expected, dict):
        print("full-corpus validation input refused: both inputs must be JSON objects", file=sys.stderr)
        return 2
    bad = validate_full_corpus(fresh, expected)
    if bad:
        print("\n".join(bad), file=sys.stderr)
        return 1
    print("full-corpus structural validation passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
