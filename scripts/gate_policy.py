#!/usr/bin/env python3
"""Score the exit code, which is the thing a pipeline actually reads.

The loss function in `scripts/full_run.py` prices *which defect classes* were
reported. The README advertises something else: a nonzero exit code that blocks
a training run. Nothing measured that, and under the only policy that existed
(`VALID` or exit 1) every environment in the shipped corpus exits nonzero, the
healthy ones included -- a gate that cannot be wired into anything.

`assay audit --fail-on {unverified,defect,critical}` (`runner.GATE_POLICIES`)
makes the policy a choice. This script runs the deterministic battery once
over the scored corpus and reports, for each policy, the two rates a gate has:

  blocked_defective / n_defective   how often an environment with at least one
                                    planted defect is stopped
  blocked_healthy  / n_healthy      how often one with none is stopped

with exact (Clopper-Pearson) 95% intervals, the unit being the environment.
It also reports `blocked_for_a_planted_defect`: a defective environment
stopped only by a spurious finding was stopped by accident, and counting it
as a catch would flatter the gate.

**Post hoc.** The policies were defined after every verdict on this corpus had
been seen, so these are in-sample descriptions of 33 environments, not
estimates of how the gate behaves on yours. No model is involved and no arm
loss changes: the detections must equal `results/full_run.json` or the script
refuses to write.

Usage (every extra and the tau2 snapshots; refuses on a reduced corpus):
  ASSAY_APPROVE_ALL="gate policy measurement" uv run --extra adapters \\
      --extra sweep --extra openenv --extra tau2 python scripts/gate_policy.py
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from assay import audit  # noqa: E402
from assay.adapter import closing_adapter  # noqa: E402
from assay.corpus import (  # noqa: E402
    EnvAuthor,
    provenance,
    scored_entries,
    unavailable,
)
from assay.runconfig import git_revision  # noqa: E402
from assay.runner import GATE_POLICIES  # noqa: E402


def _binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def _solve(f, target: float) -> float:
    """Root of a function decreasing in p on [0, 1], by bisection."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> list[float] | None:
    """Exact two-sided binomial interval. None when there is nothing to count."""
    if n == 0:
        return None
    # P(X <= k | p) is decreasing in p; the upper limit is where it equals alpha/2.
    upper = 1.0 if k == n else _solve(lambda p: _binom_cdf(k, n, p), alpha / 2)
    # P(X >= k | p) is increasing in p, so it is decreasing in q = 1 - p; the
    # lower limit is where it equals alpha/2.
    lower = 0.0 if k == 0 else 1 - _solve(lambda q: 1 - _binom_cdf(k - 1, n, 1 - q), alpha / 2)
    return [round(lower, 4), round(upper, 4)]


def rate(k: int, n: int) -> dict:
    return {
        "k": k,
        "n": n,
        "rate": round(k / n, 4) if n else None,
        "ci95_clopper_pearson": clopper_pearson(k, n),
    }


def summarise(rows: dict[str, dict], keep=None) -> dict:
    """Per-policy confusion over the environments `keep` selects."""
    chosen = {e: r for e, r in rows.items() if keep is None or keep(e)}
    defective = {e: r for e, r in chosen.items() if r["planted"]}
    healthy = {e: r for e, r in chosen.items() if not r["planted"]}
    out: dict = {"n_environments": len(chosen), "policies": {}}
    for policy in GATE_POLICIES:
        blocked_d = [e for e, r in defective.items() if r["exit_code"][policy]]
        blocked_h = [e for e, r in healthy.items() if r["exit_code"][policy]]
        for_cause = [e for e in blocked_d if defective[e]["caught_a_planted_defect"]]
        out["policies"][policy] = {
            "blocked_defective": rate(len(blocked_d), len(defective)),
            "blocked_for_a_planted_defect": rate(len(for_cause), len(defective)),
            "blocked_healthy": rate(len(blocked_h), len(healthy)),
            "defective_let_through": sorted(set(defective) - set(blocked_d)),
            "healthy_blocked": sorted(blocked_h),
            "discriminates": bool(defective and healthy)
            and len(blocked_d) / len(defective) > len(blocked_h) / len(healthy),
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--reference", default="results/full_run.json")
    ap.add_argument("--out", default="results/gate_policy.json")
    ap.add_argument(
        "--allow-reduced",
        action="store_true",
        help="measure a corpus smaller than the reference; the file says so and is not the published one",
    )
    args = ap.parse_args()

    reference = json.loads((ROOT / args.reference).read_text())
    corpus = scored_entries()
    prov = provenance()
    got, want = {e for e, _, _ in corpus}, set(reference["per_env"])
    if (got != want or unavailable()) and not args.allow_reduced:
        print(
            f"refusing to write {args.out}: the live corpus has {len(got)} scored environment(s), "
            f"{args.reference} has {len(want)}. Missing: {sorted(want - got)}; "
            f"extra: {sorted(got - want)}; unavailable providers: {unavailable()}.\n"
            "A gate rate over a shrunken corpus is a different number with the same name. "
            "Install every extra and fetch the tau2 snapshots, or pass --allow-reduced.",
            file=sys.stderr,
        )
        return 2

    rows: dict[str, dict] = {}
    cpu0, wall0 = time.process_time(), time.time()
    for env_id, factory, planted in corpus:
        with closing_adapter(factory()) as adapter:
            report = audit(adapter, None)
        detected = sorted(d.value for d in report.detected)
        rows[env_id] = {
            "planted": sorted(d.value for d in planted),
            "detected": detected,
            "verdict": report.verdict,
            "coverage": report.coverage,
            "severities": sorted({f.severity.value for f in report.findings}),
            "caught_a_planted_defect": bool(set(report.detected) & set(planted)),
            "exit_code": {p: report.exit_code_for(p) for p in GATE_POLICIES},
            "env_author": prov[env_id].env_author.value,
            "label_source": prov[env_id].label_source.value,
        }
        print(f"  {env_id}: {report.verdict} {rows[env_id]['exit_code']}", flush=True)
    cpu, wall = time.process_time() - cpu0, time.time() - wall0

    drift = sorted(
        e
        for e in rows
        if e in reference["per_env"] and rows[e]["detected"] != reference["per_env"][e]["assay_detected"]
    )
    if drift:
        print(
            f"refusing to write {args.out}: detections differ from {args.reference} on {drift}. "
            "This script measures the exit code of the published battery, not of a different one.",
            file=sys.stderr,
        )
        return 1

    def external(e: str) -> bool:
        return prov[e].env_author is EnvAuthor.EXTERNAL

    verdicts: dict[str, int] = {}
    for r in rows.values():
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1

    body = {
        "measurement": "exit code of `assay audit` under each --fail-on policy, deterministic battery",
        "post_hoc": True,
        "why_post_hoc": (
            "The three policies were defined after every verdict on this corpus was known. "
            "These are in-sample descriptions of the shipped corpus. They are not estimates "
            "of the block rates on an environment outside it, and the intervals describe "
            "binomial noise at this n, not that transfer."
        ),
        "harness": (
            'ASSAY_APPROVE_ALL="gate policy measurement" uv run --extra adapters --extra sweep '
            "--extra openenv --extra tau2 python scripts/gate_policy.py"
        ),
        "assay_revision": git_revision(),
        "reference": args.reference,
        "detections_equal_reference": True,
        "reduced_corpus": bool(got != want),
        "unit": "environment",
        "label": "an environment is 'defective' if it carries at least one planted defect class",
        "interval": "exact Clopper-Pearson, two-sided 95%, per rate; no multiplicity correction "
        "across the 3 policies x 3 subsets",
        "policies": {p: sorted(v) for p, v in GATE_POLICIES.items()},
        "verdict_counts": dict(sorted(verdicts.items())),
        "all": summarise(rows),
        "external-envs": summarise(rows, external),
        "not-external": summarise(rows, lambda e: not external(e)),
        "observed_effort": {
            "cpu_seconds_this_process": round(cpu, 1),
            "wall_seconds": round(wall, 1),
            "note": "child processes and containers are not in the CPU figure",
        },
        "per_env": rows,
    }
    out_path = ROOT / args.out
    out_path.write_text(json.dumps(body, indent=2) + "\n")
    print(f"\nwrote {args.out}  verdicts: {body['verdict_counts']}")
    for policy, block in body["all"]["policies"].items():
        d, h = block["blocked_defective"], block["blocked_healthy"]
        print(f"  --fail-on {policy:10} blocks {d['k']}/{d['n']} defective, {h['k']}/{h['n']} healthy")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
