#!/usr/bin/env python3
"""Post hoc: the headline intervals at the unit that actually varies.

`scripts/intervals.py` resamples ENVIRONMENTS, and says why: defects inside one
environment are not independent. The same argument applies one level up.
Environments inside one ecosystem share an author, a template and an adapter --
twelve of the 33 are this repository's own fixtures -- so they are not 33
independent draws either, and an interval that treats them as such is narrower
than the data supports.

This script reads the unchanged `results/full_run.json` and publishes, for
Assay's loss saved over each input-ignoring floor:

1. `ci95_environment` -- the published interval, recomputed here with the same
   resampling stream as `scripts/intervals.py` (same seed, same draw order), so
   a test can hold the two byte-for-byte. Nothing new.
2. `ci95_ecosystem_cluster` -- a percentile bootstrap that resamples whole
   ecosystems (the environment-id prefix before `/`). Reported two ways,
   because a cluster resample changes the number of environments drawn and the
   headline is a SUM: `total` is the raw summed saving of each resample (its
   width includes "how big was the corpus"), and `rescaled_to_corpus` is the
   resample's mean saving per environment times the real corpus size.
3. `leave_one_ecosystem_out` -- the saving with each ecosystem removed, the
   floor refitted on what remains. With eight clusters a percentile cluster
   bootstrap is not trustworthy to the digit (the usual guidance wants dozens),
   so the jackknife range is published beside it and is the one to read.
4. `ci_bonferroni_environment` -- the environment-unit interval at
   1 - 0.05/m, where m is the number of paired "Assay versus arm" comparisons
   this repository publishes (arms in `results/intervals.json` times cost
   profiles). `separated_bonferroni` is whether that interval excludes zero.

Every figure here is post hoc. It replaces no pre-registered result and no
published interval; `results/intervals.json` is not rewritten.

Usage:
  uv run --extra adapters --extra sweep --extra openenv --extra tau2 \
      python scripts/cluster_intervals.py
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from intervals import _percentile, load_arms  # noqa: E402
from prevalence_floor import build_floor_arms  # noqa: E402

from assay.costs import CostProfile, load  # noqa: E402
from assay.metrics import ArmResult  # noqa: E402
from assay.runconfig import git_revision  # noqa: E402

PROFILES = ["research-run", "production-training", "benchmark-publication", "flat"]
FLOORS = ("flag_everything", "flag_present", "prevalence_floor")

#: Below this many clusters the cluster bootstrap is not reported at all. With
#: three ecosystems there are ten distinct resamples, and on the external
#: subset the resulting "interval" comes out NARROWER than the environment one
#: and excludes zero where the environment interval does not -- an artefact of
#: having almost nothing to resample, and exactly the kind of number that gets
#: quoted. The threshold is a judgement; the refusal is the point.
MIN_CLUSTERS_FOR_BOOTSTRAP = 6


def ecosystem(env_id: str) -> str:
    """The cluster key: everything before the first `/`."""
    return env_id.split("/", 1)[0]


def per_env_loss(arm: ArmResult, profile: CostProfile) -> dict[str, float]:
    """`ArmResult.expected_loss` is a sum over outcomes; this is its summands.

    Scored by the same method one outcome at a time rather than reimplemented,
    so the additivity this script relies on is the scorer's, not a copy of it.
    """
    return {o.env_id: ArmResult(arm.arm, [o]).expected_loss(profile) for o in arm.outcomes}


def saved_by_env(payload: dict, profile: CostProfile, keep=None) -> tuple[list[str], dict[str, list[float]]]:
    """Per-environment loss saved by Assay over each floor, floors fitted on `keep`."""
    arms, truth = load_arms(payload, keep)
    envs = list(truth)  # payload order: the order scripts/intervals.py resamples in
    floor_arms, _ = build_floor_arms(truth, profile)
    assay = per_env_loss(arms["assay"], profile)
    out: dict[str, list[float]] = {}
    for name in FLOORS:
        floor = per_env_loss(floor_arms[name], profile)
        out[name] = [floor[e] - assay[e] for e in envs]
    return envs, out


def environment_draws(diffs: list[float], resamples: int, seed: int) -> list[float]:
    """Identical index stream to `intervals.bootstrap`: n `randrange(n)` per resample."""
    rng = random.Random(seed)
    n = len(diffs)
    return [sum(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(resamples)]


def cluster_draws(envs: list[str], diffs: list[float], resamples: int, seed: int) -> tuple[list[float], list[float]]:
    """Resample whole ecosystems. Returns (summed saving, saving rescaled to n)."""
    clusters: dict[str, list[float]] = {}
    for env, d in zip(envs, diffs, strict=True):
        clusters.setdefault(ecosystem(env), []).append(d)
    blocks = [clusters[k] for k in sorted(clusters)]
    sums = [sum(b) for b in blocks]
    sizes = [len(b) for b in blocks]
    c, n = len(blocks), len(diffs)
    rng = random.Random(seed)
    totals, rescaled = [], []
    for _ in range(resamples):
        idx = [rng.randrange(c) for _ in range(c)]
        s = sum(sums[i] for i in idx)
        m = sum(sizes[i] for i in idx)
        totals.append(s)
        rescaled.append(s / m * n)
    return totals, rescaled


def _ci(values: list[float], alpha: float) -> list[float]:
    return [round(_percentile(values, alpha / 2), 4), round(_percentile(values, 1 - alpha / 2), 4)]


def _separated(ci: list[float]) -> bool:
    return ci[0] > 0 or ci[1] < 0


def analyse(
    payload: dict,
    profile: CostProfile,
    keep,
    resamples: int,
    bonferroni_resamples: int,
    seed: int,
    m: int,
) -> dict:
    envs, saved = saved_by_env(payload, profile, keep)
    names = sorted({ecosystem(e) for e in envs})
    block: dict = {
        "n_environments": len(envs),
        "n_clusters": len(names),
        "cluster_bootstrap_reported": len(names) >= MIN_CLUSTERS_FOR_BOOTSTRAP,
        "clusters": {k: sum(1 for e in envs if ecosystem(e) == k) for k in names},
        "assay_saved_vs": {},
    }
    for floor, diffs in saved.items():
        env_ci = _ci(environment_draws(diffs, resamples, seed), 0.05)
        if len(names) >= MIN_CLUSTERS_FOR_BOOTSTRAP:
            totals, rescaled = cluster_draws(envs, diffs, resamples, seed)
            cluster_ci: dict | None = {
                "total": _ci(totals, 0.05),
                "rescaled_to_corpus": _ci(rescaled, 0.05),
            }
            cluster_sep: bool | None = all(_separated(v) for v in cluster_ci.values())
        else:
            cluster_ci, cluster_sep = None, None
        bonf = _ci(environment_draws(diffs, bonferroni_resamples, seed), 0.05 / m)

        # Jackknife over ecosystems: drop one, REFIT the floor on the rest. A
        # floor fitted with the dropped ecosystem still in it would be a floor
        # that had seen the data it is being compared on.
        loo = {}
        for k in names:

            def rest(e, k=k):
                return ecosystem(e) != k and (keep is None or keep(e))

            kept, s = saved_by_env(payload, profile, rest)
            loo[k] = {"n_environments_kept": len(kept), "saved": round(sum(s[floor]), 4)}
        loo_values = [v["saved"] for v in loo.values()]

        block["assay_saved_vs"][floor] = {
            "point": round(sum(diffs), 4),
            "ci95_environment": env_ci,
            "separated_environment": _separated(env_ci),
            "ci95_ecosystem_cluster": cluster_ci,
            "separated_ecosystem_cluster": cluster_sep,
            "leave_one_ecosystem_out": {
                "by_dropped_ecosystem": loo,
                "min": min(loo_values),
                "max": max(loo_values),
                "all_positive": all(v > 0 for v in loo_values),
            },
            "ci_bonferroni_environment": bonf,
            "separated_bonferroni": _separated(bonf),
        }
    return block


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", default="results/full_run.json")
    ap.add_argument("--resamples", type=int, default=10000)
    ap.add_argument("--bonferroni-resamples", type=int, default=100000)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", default="results/intervals_cluster.json")
    ap.add_argument(
        "--allow-unresolved",
        action="store_true",
        help="compute even when some environments cannot be resolved against the live registry",
    )
    args = ap.parse_args()

    payload = json.loads((ROOT / args.results).read_text())
    published = json.loads((ROOT / "results" / "intervals.json").read_text())
    n_arms = len(published["arms"]["assay"]["loss_saved_vs"])
    m = n_arms * len(PROFILES)

    from assay.corpus import EnvAuthor, provenance

    prov = provenance()
    # With a provider missing, `provenance()` simply has no entry for its
    # environments, the `external` filter below returns False for them, and
    # the "external" block is computed on the wrong subset with exit 0.
    # `scripts/corpus_splits.py` already refuses for this reason; so does this.
    missing = sorted(e for e in payload["per_env"] if e not in prov)
    if missing and not args.allow_unresolved:
        print(
            f"refusing to write {args.out}: {len(missing)} environment(s) in {args.results} are "
            "not in the live registry, so their provenance is unknown and the external subset "
            f"would be wrong: {missing}\nInstall the extras their providers need and fetch the "
            "tau2 snapshots (uv run --extra tau2 python scripts/tau2_fetch.py), or pass "
            "--allow-unresolved.",
            file=sys.stderr,
        )
        return 2

    def external(e: str) -> bool:
        return e in prov and prov[e].env_author is EnvAuthor.EXTERNAL

    subsets = {"all": None, "external": external}
    out: dict = {}
    for sname, keep in subsets.items():
        out[sname] = {
            pname: analyse(
                payload,
                load(pname),
                keep,
                args.resamples,
                args.bonferroni_resamples,
                args.seed,
                m,
            )
            for pname in PROFILES
        }

    body = {
        "measurement": "post hoc ecosystem-clustered and multiplicity-adjusted intervals",
        "post_hoc": True,
        "harness": (
            "uv run --extra adapters --extra sweep --extra openenv --extra tau2 python scripts/cluster_intervals.py"
        ),
        "assay_revision": git_revision(),
        "source": args.results,
        "resamples": args.resamples,
        "bonferroni_resamples": args.bonferroni_resamples,
        "seed": args.seed,
        "n_environments": payload["corpus_size"],
        "cluster_key": "environment-id prefix before '/'",
        "bonferroni": {
            "m": m,
            "family": (
                f"{n_arms} paired 'assay versus arm' comparisons in results/intervals.json "
                f"times {len(PROFILES)} cost profiles"
            ),
            "level": round(1 - 0.05 / m, 6),
        },
        "min_clusters_for_bootstrap": MIN_CLUSTERS_FOR_BOOTSTRAP,
        "read_this_first": (
            "With 8 ecosystems a percentile cluster bootstrap is too coarse to trust to "
            "the digit; leave_one_ecosystem_out is the more defensible summary. 'total' "
            "includes variation in how many environments a cluster resample draws; "
            "'rescaled_to_corpus' removes it. The external subset has 3 ecosystems, so "
            "its cluster bootstrap is withheld (null) rather than published: it would "
            "be narrower than the environment interval for want of anything to resample."
        ),
        "subsets": out,
    }
    path = ROOT / args.out
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2) + "\n")

    for sname in subsets:
        row = out[sname]["research-run"]
        print(f"\n{sname}: n={row['n_environments']}, clusters={row['n_clusters']} (research-run)")
        for floor, d in row["assay_saved_vs"].items():
            c = d["ci95_ecosystem_cluster"]
            j = d["leave_one_ecosystem_out"]
            shown = f"total {c['total']} rescaled {c['rescaled_to_corpus']}" if c else "withheld"
            print(
                f"  vs {floor:17} {d['point']:>7.1f}  env {d['ci95_environment']}  "
                f"cluster {shown}  "
                f"LOEO [{j['min']}, {j['max']}]  bonferroni(m={m}) "
                f"{d['ci_bonferroni_environment']}"
            )
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
