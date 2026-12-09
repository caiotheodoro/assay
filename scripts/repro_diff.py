"""Compare a fresh headline run with the committed one. Exit 1 on any difference."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Metadata whose value is allowed to differ between two content-identical runs:
# provenance of the producing checkout, wall/CPU time, generation time, and host.
# This is a closed list on purpose. tests/test_repro_diff.py pins it exactly, and
# a new key may join it only with a same-commit comparison showing that the key
# moves while the measurement content does not. No timing/host key is currently
# present in the committed headline artifacts; the list exists so their presence
# cannot make an otherwise exact reproduction fail.
VOLATILE = frozenset({"assay_revision", "seconds", "wall_seconds", "generated_at", "host"})

# The bare reproduction command uses no model. These six arms are deterministic
# given the same pinned inputs, and docs/REPRODUCTION.md limits the byte-exact
# claim to exactly this set. Model-derived rows in the committed artifact are
# separate replay measurements, not something this comparison may silently
# either require or ignore.
DETERMINISTIC_ARMS = (
    "assay",
    "check_env",
    "flag_everything",
    "flag_nothing",
    "always_modal_defect",
    "stratified_random",
)


def read(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def strip(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def run_projection(run: dict) -> dict[str, Any]:
    """The deterministic headline content, and nothing else."""
    missing = [arm for arm in DETERMINISTIC_ARMS if arm not in run.get("arms", {})]
    if missing:
        raise KeyError(f"fresh run is missing deterministic arms: {missing}")
    recorded = run.get("arm_detections", {})
    by_ecosystem = {}
    for ecosystem, row in (run.get("by_ecosystem") or {}).items():
        by_ecosystem[ecosystem] = {
            **{key: value for key, value in row.items() if key != "arms"},
            "arms": {arm: row.get("arms", {}).get(arm) for arm in DETERMINISTIC_ARMS if arm in row.get("arms", {})},
        }
    return {
        "corpus_size": run.get("corpus_size"),
        "audited_size": run.get("audited_size"),
        "total_planted_defects": run.get("total_planted_defects"),
        "cost_profile": run.get("cost_profile"),
        "assay_arm_label": run.get("assay_arm_label"),
        "per_env": run.get("per_env"),
        "unavailable": run.get("unavailable"),
        "unscored": run.get("unscored"),
        "by_ecosystem": by_ecosystem,
        "runtime_availability": run.get("runtime_availability"),
        "arms": {arm: run["arms"][arm] for arm in DETERMINISTIC_ARMS},
        "arm_detections": {arm: recorded.get(arm) for arm in DETERMINISTIC_ARMS if arm in recorded},
    }


def intervals_projection(intervals: dict) -> dict[str, Any]:
    missing = [arm for arm in DETERMINISTIC_ARMS if arm not in intervals.get("arms", {})]
    if missing:
        raise KeyError(f"fresh intervals are missing deterministic arms: {missing}")
    arms = {}
    for arm in DETERMINISTIC_ARMS:
        row = dict(intervals["arms"][arm])
        paired = row.get("loss_saved_vs", {})
        row["loss_saved_vs"] = {other: paired[other] for other in DETERMINISTIC_ARMS if other in paired}
        arms[arm] = row
    return {
        "arms": arms,
        "cost_profile": intervals.get("cost_profile"),
        "n_environments": intervals.get("n_environments"),
        "resamples": intervals.get("resamples"),
        "resampling_unit": intervals.get("resampling_unit"),
        "seed": intervals.get("seed"),
    }


def compact(value: Any, limit: int = 500) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def diff_values(prefix: str, fresh: Any, committed: Any, bad: list[str]) -> None:
    if fresh != committed:
        bad.append(f"{prefix}: committed={compact(committed)} fresh={compact(fresh)}")


def compare(fresh_run: dict, committed_run: dict, fresh_intervals: dict, committed_intervals: dict) -> list[str]:
    bad: list[str] = []
    try:
        fresh_run_projection = run_projection(fresh_run)
    except KeyError as exc:
        return [str(exc)]
    try:
        fresh_interval_projection = intervals_projection(fresh_intervals)
    except KeyError as exc:
        return [str(exc)]

    committed_run_projection = run_projection(committed_run)
    committed_interval_projection = intervals_projection(committed_intervals)
    for key in sorted(fresh_run_projection):
        diff_values(f"full_run.{key}", strip(fresh_run_projection[key]), strip(committed_run_projection[key]), bad)
    for key in sorted(fresh_interval_projection):
        diff_values(
            f"intervals.{key}", strip(fresh_interval_projection[key]), strip(committed_interval_projection[key]), bad
        )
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
        print("deterministic headline reproduced")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
