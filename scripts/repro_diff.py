"""Compare a fresh headline run with one committed realization exactly.

Exit 1 on any difference. A difference is evidence that two stochastic
realizations diverged or that deterministic content drifted; exact equality is
probabilistic, so this comparator is a diagnostic rather than a deterministic
reproduction invariant.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Keys whose values may be ignored only because a same-commit volatility probe
# showed them moving while measurement content stayed fixed. The probe artifact
# is results/repro_volatility.json, and tests/test_repro_diff.py requires this
# set to equal it exactly. The probe of the current producers found no moving
# keys: the published full_run/intervals schemas do not write commit, timing,
# generation-time, or host metadata. Consequently this set is empty. Do not add
# a key because it looks harmless; regenerate the probe on two real same-commit
# runs and commit the resulting manifest.
VOLATILE = frozenset()

# The bare reproduction command uses no model. These six arms are model-free
# programs, but their behavioural nondeterminism probes are stochastic
# measurements: exact equality with one committed realization is probabilistic,
# not a deterministic invariant. This set is a scope definition, not an
# exactness claim. It is not a projection that hides the rest of a fresh
# artifact: a fresh bare run must contain exactly these arms.
BARE_MODEL_FREE_ARMS = (
    "assay",
    "check_env",
    "flag_everything",
    "flag_nothing",
    "always_modal_defect",
    "stratified_random",
)

# Rows present in the committed historical artifact because it was assembled
# with optional model arms, but not produced by the bare model-free command.
# This list is closed for the same reason VOLATILE is closed: an unknown row is
# compared, not silently discarded.
OUT_OF_SCOPE_COMMITTED_ARMS = frozenset({"agent_with_tools", "direct_prompt", "assay+auditor"})
BARE_MODEL_FREE_SET = frozenset(BARE_MODEL_FREE_ARMS)


def read(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def strip(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def _require_exact_arm_names(row: dict[str, Any], *, where: str) -> None:
    names = set(row)
    if names != BARE_MODEL_FREE_SET:
        raise KeyError(
            f"{where} arms differ from the bare model-free reproduction set: {sorted(names ^ BARE_MODEL_FREE_SET)}"
        )


def _bare_model_free_arm_subset(row: dict[str, Any], *, where: str, committed: bool) -> dict[str, Any]:
    names = set(row)
    missing = sorted(BARE_MODEL_FREE_SET - names)
    if missing:
        raise KeyError(f"{where} is missing bare model-free arms: {missing}")
    if not committed:
        _require_exact_arm_names(row, where=where)
    unknown = sorted(names - BARE_MODEL_FREE_SET - OUT_OF_SCOPE_COMMITTED_ARMS)
    if unknown:
        raise KeyError(f"{where} has unclassified non-bare arms: {unknown}")
    return {arm: row[arm] for arm in BARE_MODEL_FREE_ARMS}


def normalized_run(run: dict, *, committed: bool) -> dict[str, Any]:
    """The exact bare-run artifact, with only the closed historical model rows removed.

    This is deliberately not a whitelist projection of a few fields. Every
    top-level key and every bare-run nested value survives normalization,
    so new unproven metadata or an unexpected detection surface is a difference.
    """

    out = copy.deepcopy(run)
    where = "committed full_run" if committed else "fresh full_run"
    out["arms"] = _bare_model_free_arm_subset(out.get("arms", {}), where=where, committed=committed)
    out["arm_detections"] = _bare_model_free_arm_subset(
        out.get("arm_detections", {}), where=f"{where} arm_detections", committed=committed
    )

    logs = out.get("arm_logs", {})
    if not isinstance(logs, dict):
        raise KeyError(f"{where} arm_logs is not an object")
    allowed_logs = {"check_env"} | (OUT_OF_SCOPE_COMMITTED_ARMS if committed else frozenset())
    unknown_logs = sorted(set(logs) - allowed_logs)
    if unknown_logs:
        raise KeyError(f"{where} arm_logs has unclassified non-bare arms: {unknown_logs}")
    out["arm_logs"] = {"check_env": logs["check_env"]} if "check_env" in logs else {}

    ecosystems = out.get("by_ecosystem", {})
    if not isinstance(ecosystems, dict):
        raise KeyError(f"{where} by_ecosystem is not an object")
    for ecosystem, row in ecosystems.items():
        if not isinstance(row, dict) or not isinstance(row.get("arms"), dict):
            raise KeyError(f"{where} by_ecosystem.{ecosystem}.arms is not an object")
        row["arms"] = _bare_model_free_arm_subset(
            row["arms"], where=f"{where} by_ecosystem.{ecosystem}", committed=committed
        )
    return out


def normalized_intervals(intervals: dict, *, committed: bool) -> dict[str, Any]:
    """The exact seeded-interval artifact, limited only to the bare model-free arms."""

    out = copy.deepcopy(intervals)
    where = "committed intervals" if committed else "fresh intervals"
    arms = _bare_model_free_arm_subset(out.get("arms", {}), where=where, committed=committed)
    for row in arms.values():
        paired = row.get("loss_saved_vs", {})
        if not isinstance(paired, dict):
            raise KeyError(f"{where} loss_saved_vs is not an object")
        unknown_paired = sorted(set(paired) - BARE_MODEL_FREE_SET - OUT_OF_SCOPE_COMMITTED_ARMS)
        if unknown_paired:
            raise KeyError(f"{where} loss_saved_vs has unclassified non-bare arms: {unknown_paired}")
        if not committed and not set(paired) <= BARE_MODEL_FREE_SET:
            raise KeyError(
                f"{where} loss_saved_vs names arms outside the bare run: {sorted(set(paired) - BARE_MODEL_FREE_SET)}"
            )
        row["loss_saved_vs"] = {arm: paired[arm] for arm in BARE_MODEL_FREE_ARMS if arm in paired}
    out["arms"] = arms
    return out


def compact(value: Any, limit: int = 500) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def diff_values(prefix: str, fresh: Any, committed: Any, bad: list[str]) -> None:
    if type(fresh) is not type(committed):
        bad.append(f"{prefix}: type committed={type(committed).__name__} fresh={type(fresh).__name__}")
        return
    if isinstance(fresh, dict):
        for key in sorted(set(fresh) | set(committed)):
            if key not in committed:
                bad.append(f"{prefix}.{key}: only in fresh: {compact(fresh[key])}")
            elif key not in fresh:
                bad.append(f"{prefix}.{key}: only in committed: {compact(committed[key])}")
            else:
                diff_values(f"{prefix}.{key}", fresh[key], committed[key], bad)
        return
    if isinstance(fresh, list):
        if len(fresh) != len(committed):
            bad.append(
                f"{prefix}: length committed={len(committed)} fresh={len(fresh)}; "
                f"committed={compact(committed)} fresh={compact(fresh)}"
            )
            return
        for index, (fresh_item, committed_item) in enumerate(zip(fresh, committed, strict=True)):
            diff_values(f"{prefix}[{index}]", fresh_item, committed_item, bad)
        return
    if fresh != committed:
        bad.append(f"{prefix}: committed={compact(committed)} fresh={compact(fresh)}")


def compare(fresh_run: dict, committed_run: dict, fresh_intervals: dict, committed_intervals: dict) -> list[str]:
    bad: list[str] = []
    try:
        fresh_run_normalized = normalized_run(fresh_run, committed=False)
    except KeyError as exc:
        return [str(exc)]
    try:
        fresh_intervals_normalized = normalized_intervals(fresh_intervals, committed=False)
    except KeyError as exc:
        return [str(exc)]
    try:
        committed_run_normalized = normalized_run(committed_run, committed=True)
        committed_intervals_normalized = normalized_intervals(committed_intervals, committed=True)
    except KeyError as exc:
        return [str(exc)]

    diff_values("full_run", strip(fresh_run_normalized), strip(committed_run_normalized), bad)
    diff_values("intervals", strip(fresh_intervals_normalized), strip(committed_intervals_normalized), bad)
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
        print("bare model-free headline comparison matched")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
