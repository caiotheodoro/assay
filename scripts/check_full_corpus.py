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


REQUIRED_DETECTION_FIELDS = {"planted", "assay_detected", "missed", "unchecked", "spurious"}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _is_str_dict(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(key, str) and isinstance(val, str) for key, val in value.items())


def schema_errors(run: dict[str, Any], label: str) -> list[str]:
    """Type/schema validation for every field the structural checker interprets.

    A malformed type is refused structurally here so that no downstream set or
    mapping operation can raise an incidental exception or silently pass a
    type-mutated artifact that merely preserves the right names.
    """

    bad: list[str] = []

    def fail(message: str) -> None:
        bad.append(f"{label}: {message}")

    for key in ("per_env", "arms", "arm_detections", "runtime_availability", "unscored"):
        if key not in run:
            fail(f"missing {key}")
            return bad

    if not isinstance(run["per_env"], dict) or not all(isinstance(key, str) for key in run["per_env"]):
        fail("per_env must be an object keyed by environment name")
    else:
        for env, row in run["per_env"].items():
            if not isinstance(row, dict):
                fail(f"per_env[{env}] must be an object, got {type(row).__name__}")
                continue
            for field, value in row.items():
                if not _is_str_list(value):
                    fail(f"per_env[{env}][{field}] must be a list of strings, got {type(value).__name__}")

    if not isinstance(run["arms"], dict) or not all(
        isinstance(key, str) and isinstance(val, dict) for key, val in run["arms"].items()
    ):
        fail("arms must be an object mapping arm names to stat objects")

    if not isinstance(run["arm_detections"], dict) or not all(isinstance(key, str) for key in run["arm_detections"]):
        fail("arm_detections must be an object keyed by arm name")
    else:
        for arm, rows in run["arm_detections"].items():
            if not isinstance(rows, dict) or not all(isinstance(key, str) for key in rows):
                fail(f"arm_detections[{arm}] must be an object keyed by environment name")
                continue
            for env, detections in rows.items():
                if not _is_str_list(detections):
                    fail(f"arm_detections[{arm}][{env}] must be a list of strings, got {type(detections).__name__}")

    if not _is_str_dict(run["runtime_availability"]):
        fail("runtime_availability must be an object mapping provider names to status strings")
    if not _is_str_dict(run["unscored"]):
        fail("unscored must be an object mapping environment names to reason strings")
    if "unavailable" in run and not _is_str_dict(run["unavailable"]):
        fail("unavailable must be an object mapping provider names to reason strings")
    for key in ("corpus_size", "audited_size"):
        if key in run and not _is_int(run[key]):
            fail(f"{key} must be an integer, got {type(run[key]).__name__}")
    return bad


def validate_full_corpus(fresh: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    bad: list[str] = []
    bad.extend(schema_errors(fresh, "fresh run"))
    bad.extend(schema_errors(expected, "committed run"))
    if bad:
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
