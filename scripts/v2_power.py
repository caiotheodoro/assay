"""Draft v2 power inputs, computed only from committed measurement artifacts.

This script never writes `results/v2/frozen/power.json`.  Its output is a draft
registration input: owner decisions, owner predictions, a signed detector tag,
and an external deposit are still absent.  The 76.0/417.0 faithfulness checks
must pass before anything is written; if either fails the script exits nonzero.
"""

from __future__ import annotations

import argparse
import math
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from _harness import read_json, write_json  # noqa: E402

from assay.costs import load  # noqa: E402
from assay.types import DEFAULT_SEVERITY, DefectClass  # noqa: E402

ALPHA_ONE_SIDED = 0.025
POWER = 0.80
Z_ALPHA = 1.96
Z_POWER = 0.8416
SIMULATION_N = (30, 40, 55, 70, 90)
SIMULATIONS = 2_000
BOOTSTRAP_RESAMPLES = 2_000
SIMULATION_SEED = 20261209


def env_diffs(floor_classes: set[str], envs: list[str], root: Path = ROOT) -> list[float]:
    """Per-environment floor-minus-assay research-run loss differences."""
    run = read_json(root / "results/full_run.json")["per_env"]
    prof = load("research-run")
    out: list[float] = []
    for env in envs:
        row = run[env]
        assay = sum(
            prof.cost_of_miss(DEFAULT_SEVERITY[DefectClass(d)]) for d in set(row["missed"]) | set(row["unchecked"])
        ) + prof.false_alarm * len(row["spurious"])
        planted = set(row["planted"])
        floor = sum(
            prof.cost_of_miss(DEFAULT_SEVERITY[DefectClass(d)]) for d in planted - floor_classes
        ) + prof.false_alarm * len(floor_classes - planted)
        out.append(floor - assay)
    return out


def mean_sd(values: list[float]) -> tuple[float, float]:
    if len(values) < 2:
        return (sum(values) / len(values) if values else 0.0, 0.0)
    return statistics.mean(values), statistics.stdev(values)


def normal_n(delta: float, sd: float) -> float | None:
    if delta <= 0 or sd == 0:
        return None
    return ((Z_ALPHA + Z_POWER) * sd / delta) ** 2


def normal_power(n: int, delta: float, sd: float) -> float | None:
    if sd == 0:
        return None
    # Standard normal CDF through erf; z alpha is the registered one-sided cutoff.
    z = math.sqrt(n) * delta / sd - Z_ALPHA
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def power_inputs(root: Path = ROOT) -> dict[str, Any]:
    full = read_json(root / "results/full_run.json")
    splits = read_json(root / "results/corpus_splits.json")
    intervals = read_json(root / "results/intervals.json")
    floor = read_json(root / "results/v2_heldout/frozen/floor.json")
    prevalence = read_json(root / "results/prevalence_floor.json")
    v2h = read_json(root / "results/v2_heldout/score.json")

    external = list(splits["splits"]["external-envs"]["environments"])
    all_envs = sorted(full["per_env"])
    everything = {c.value for c in DefectClass}
    transferred = set(floor["flagged_classes"])
    present = set(prevalence["splits"]["all"]["profiles"]["research-run"]["present_classes"])

    rows = {
        "flag_everything": env_diffs(everything, external, root),
        "transferred_constant_floor": env_diffs(transferred, external, root),
        "transferred_flag_present": env_diffs(present, external, root),
    }
    ext_sum = sum(rows["flag_everything"])
    corpus_sum = sum(env_diffs(everything, all_envs, root))
    expected_ext = splits["splits"]["external-envs"]["paired_vs_flag_everything"]["assay"]["loss_saved_vs"][
        "flag_everything"
    ]["point"]
    expected_all = intervals["arms"]["assay"]["loss_saved_vs"]["flag_everything"]["point"]
    checks = {
        "external_8_sum": {
            "computed": round(ext_sum, 4),
            "artifact": expected_ext,
            "equal": abs(ext_sum - expected_ext) < 1e-9,
        },
        "corpus_33_sum": {
            "computed": round(corpus_sum, 4),
            "artifact": expected_all,
            "equal": abs(corpus_sum - expected_all) < 1e-9,
        },
    }
    if not all(c["equal"] for c in checks.values()):
        raise SystemExit(f"power input faithfulness check failed: {checks}")

    floors: dict[str, Any] = {}
    for name, diffs in rows.items():
        mean, sd = mean_sd(diffs)
        needed = normal_n(mean, sd)
        floors[name] = {
            "differences": diffs,
            "mean": round(mean, 4),
            "sample_sd": round(sd, 4),
            "formula": "n = ((1.96 + 0.8416) * sample_sd / mean)^2; one-sided alpha 0.025, power 0.80",
            "required_n_exact": None if needed is None else round(needed, 4),
            "required_n_ceiling": None if needed is None else math.ceil(needed),
            "power_at_n": {str(n): round(normal_power(n, mean, sd), 4) for n in SIMULATION_N},
        }

    ita = v2h["intention_to_audit"]["profiles"]["research-run"]["assay_saved_vs"]["transferred_constant_floor"]
    pessimistic_mean = ita["point"] / v2h["frame_size"]
    return {
        "status": "draft",
        "draft": True,
        "post_hoc": True,
        "registration_input_only": True,
        "not_a_registration": "owner decisions, owner predictions, signed tags, deposit and a real frame are absent",
        "inputs": {
            "external_environments": external,
            "external_source": "results/corpus_splits.json splits.external-envs.environments",
            "assay_loss_source": "results/full_run.json per_env.missed, unchecked and spurious",
            "cost_profile": "src/assay/costs/profiles/research-run.yaml",
            "severity_source": "src/assay/types.py DEFAULT_SEVERITY",
            "transferred_floor_source": "results/v2_heldout/frozen/floor.json flagged_classes",
            "transferred_present_source": (
                "results/prevalence_floor.json splits.all.profiles.research-run.present_classes"
            ),
        },
        "faithfulness_checks": checks,
        "floors": floors,
        "binding_floor": "transferred_constant_floor",
        "minimum_admitted": math.ceil(floors["transferred_constant_floor"]["required_n_exact"]),
        "pessimistic_input": {
            "source": (
                "results/v2_heldout/score.json "
                "intention_to_audit.profiles.research-run.assay_saved_vs.transferred_constant_floor"
            ),
            "point": ita["point"],
            "frame_size": v2h["frame_size"],
            "mean_per_task": round(pessimistic_mean, 4),
            "reading": (
                "if the v2 frame behaves like this held-out intention-to-audit stratum, "
                "no n gives positive power and the predicted verdict is NOT_SUPPORTED"
            ),
        },
        "small_input_warning": (
            "the external input has only 8 environments; inspect_evals/boolq contributes "
            "a -25.0 difference dominated by its unchecked SHORTCUT_LEAK and drives the variance"
        ),
        "simulation": {
            "implemented": True,
            "command": "uv run python scripts/v2_power.py --simulate --simulation-out <path>",
            "n_values": list(SIMULATION_N),
            "simulations": SIMULATIONS,
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "seed": SIMULATION_SEED,
            "not_run_for_this_draft": (
                "the input artifact is preparatory; run the simulation only when the owner "
                "is ready to freeze the registration power table"
            ),
        },
    }


def simulate_power(
    differences: list[float],
    n_values=SIMULATION_N,
    simulations=SIMULATIONS,
    bootstrap_resamples=BOOTSTRAP_RESAMPLES,
    seed=SIMULATION_SEED,
) -> dict[str, Any]:
    """Monte-Carlo probability that a paired bootstrap lower bound exceeds zero.

    Uses NumPy when available because the registered design asks for
    2000 x 2000 draws at five sample sizes.  The RNG is explicitly seeded and
    the percentile interpolation matches `assay.heldout.percentile` (linear).
    """
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - exercised only on minimal installs
        raise RuntimeError("v2 power simulation requires numpy in the execution environment") from exc
    rng = np.random.default_rng(seed)
    vals = np.asarray(differences, dtype=float)
    out: dict[str, Any] = {
        "seed": seed,
        "simulations": simulations,
        "bootstrap_resamples": bootstrap_resamples,
        "cells": {},
    }
    for n in n_values:
        support = 0
        pilot_draws = rng.integers(0, len(vals), size=(simulations, n))
        for start in range(0, simulations, 100):
            stop = min(start + 100, simulations)
            chunk = vals[pilot_draws[start:stop]]  # (sims, n)
            for row in chunk:
                boot = rng.integers(0, n, size=(bootstrap_resamples, n))
                sums = row[boot].sum(axis=1)
                if np.quantile(sums, 0.025, method="linear") > 0:
                    support += 1
        out["cells"][str(n)] = {"n": n, "p_supported": round(support / simulations, 4)}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "results/v2_preparation/power_inputs_draft.json"))
    ap.add_argument("--draft", default=None, help="accepted for issue-specified invocation; same meaning as --out")
    ap.add_argument("--check", action="store_true", help="recompute and compare the named draft exactly")
    ap.add_argument(
        "--simulate", action="store_true", help="run the simulation utility instead of writing power inputs"
    )
    ap.add_argument("--simulation-out", default=None)
    ap.add_argument("--simulations", type=int, default=SIMULATIONS)
    ap.add_argument("--bootstrap-resamples", type=int, default=BOOTSTRAP_RESAMPLES)
    args = ap.parse_args(argv)
    out_path = Path(args.draft or args.out)

    if args.simulate:
        data = power_inputs(ROOT)
        diffs = data["floors"]["transferred_constant_floor"]["differences"]
        sim = simulate_power(diffs, simulations=args.simulations, bootstrap_resamples=args.bootstrap_resamples)
        sim["input_floor"] = "transferred_constant_floor"
        sim["status"] = "draft simulation output; not a registered power table"
        target = Path(args.simulation_out or out_path)
        write_json(target, sim)
        print(target)
        return 0

    data = power_inputs(ROOT)
    if args.check:
        existing = read_json(out_path)
        if existing != data:
            print(f"draft power inputs differ from {out_path}", file=sys.stderr)
            return 1
        print("draft power inputs reproduce")
        return 0
    write_json(out_path, data)
    print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
