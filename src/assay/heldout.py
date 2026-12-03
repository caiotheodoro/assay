"""DESIGN-V2 held-out measurement: frame, labels, floors, and the one score.

Everything here is arithmetic over frozen inputs and per-task run records. No
probe is defined, tuned, or thresholded in this module, and nothing in it is
imported by the probe battery. The corpus registry discovers `_*_corpus.py`
files; this file is deliberately not one, so the held-out environments can
never enter the 33-environment headline corpus by import.

The protocol this implements is `docs/PRE-REGISTRATION-V2-HELDOUT.md`. The
order is: frozen inputs committed -> annotated tag pushed -> `run` once per
frame task -> `score` once. `scripts/v2_heldout.py` is the only entry point.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .costs import CostProfile
from .metrics import ArmResult, Outcome
from .types import DefectClass

FROZEN_DIR = Path("results/v2_heldout/frozen")
RUNS_DIR = Path("results/v2_heldout/runs")

#: The sweep's package-granular static gate excluded these tasks for a token in
#: a sibling file. Only that family of exclusions forms the frame: the tasks
#: were registered at the pinned release and never materialised, scored, or
#: probed by this repository.
FRAME_RULE_PREFIX = "risk_token:"

#: Releases whose changelog is the label source: strictly after the pinned,
#: audited release and up to the last one published before the freeze.
AUDITED_RELEASE = "0.18.0"
LABEL_RELEASES = (
    "0.19.0", "0.20.0", "0.21.0", "0.22.0", "0.23.0", "0.24.0",
    "0.25.0", "0.26.0", "0.27.0", "0.28.0", "0.29.0", "0.30.0",
)

MIN_CONFIRMATORY_N = 20
RESAMPLES = 10_000
SEED = 11
PRIMARY_PROFILE = "research-run"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# -- changelog -> entries -----------------------------------------------------


def changelog_entries(text: str, releases: Iterable[str] = LABEL_RELEASES) -> list[dict[str, Any]]:
    """Every `### Existing Evals` bullet in the named releases, with its line."""
    import re

    wanted = set(releases)
    out: list[dict[str, Any]] = []
    release = section = None
    for lineno, line in enumerate(text.split("\n"), 1):
        m = re.match(r"## \[(\d+\.\d+\.\d+)\]", line)
        if m:
            release, section = m.group(1), None
            continue
        if line.startswith("### "):
            section = line[4:].strip()
            continue
        if release in wanted and section == "Existing Evals" and line.startswith("- "):
            body = line[2:]
            out.append(
                {"release": release, "line": lineno, "sha256": sha256_text(body), "text": body}
            )
    return out


def entry_heads(text: str) -> list[str]:
    """The eval display name(s) a changelog bullet opens with."""
    import re

    lead = text.split(": ", 1)[0]
    parts = [p.strip() for p in lead.split(",")] if "," in lead else [lead]
    heads = [re.sub(r"\s*\(.*$", "", p).strip() for p in parts]
    heads.append(re.split(r"\(v?\d|: ", text, maxsplit=1)[0].strip())
    return heads


def entries_for_packages(
    entries: list[dict[str, Any]], alias: dict[str, list[str]]
) -> list[dict[str, Any]]:
    """Attach each entry to the frame packages whose display name it opens with."""
    out = []
    for e in entries:
        heads = entry_heads(e["text"])
        for package, names in alias.items():
            if any(h == n for h in heads for n in names):
                out.append({**e, "package": package})
    return out


# -- labels -------------------------------------------------------------------


def truth_from_labels(frame: list[dict[str, str]], labels: dict[str, Any]) -> dict[str, frozenset[DefectClass]]:
    """Per frame task, the classes the frozen codebook assigned from upstream fixes.

    A coded entry applies to the tasks it names (`tasks`), or to every frame
    task of its package when it names none.
    """
    truth: dict[str, set[DefectClass]] = {row["task"]: set() for row in frame}
    by_package: dict[str, list[str]] = {}
    for row in frame:
        by_package.setdefault(row["package"], []).append(row["task"])
    for entry in labels["entries"]:
        classes = [DefectClass(c) for c in entry["classes"]]
        if not classes:
            continue
        tasks = entry.get("tasks") or by_package.get(entry["package"], [])
        for task in tasks:
            if task not in truth:
                raise ValueError(f"label names task outside the frame: {task}")
            truth[task].update(classes)
    return {t: frozenset(c) for t, c in truth.items()}


# -- run records -> outcomes --------------------------------------------------

ADMITTED_STATUS = "SWEPT"


@dataclass(frozen=True)
class Scored:
    admitted: list[str]
    not_admitted: dict[str, str]
    missing: list[str]


def classify_runs(frame: list[dict[str, str]], runs: dict[str, dict[str, Any]]) -> Scored:
    admitted, not_admitted, missing = [], {}, []
    for row in frame:
        rec = runs.get(row["task"])
        if rec is None:
            missing.append(row["task"])
        elif rec["status"] == ADMITTED_STATUS:
            admitted.append(row["task"])
        else:
            not_admitted[row["task"]] = rec["status"]
    return Scored(admitted, not_admitted, missing)


def detected(rec: dict[str, Any]) -> frozenset[DefectClass]:
    return frozenset(DefectClass(f["defect"]) for f in rec.get("findings", []))


def assay_outcome(task: str, truth: frozenset[DefectClass], rec: dict[str, Any] | None) -> Outcome:
    """Assay on one environment.

    Every labelled class Assay did not report is recorded `inconclusive` only
    when no probe result exists for the environment at all (not admitted). The
    loss is identical either way -- `ArmResult.expected_loss` prices unchecked
    at the miss cost -- so the split explains the number and cannot shrink it.
    """
    if rec is None or rec["status"] != ADMITTED_STATUS:
        return Outcome(task, truth, frozenset(), truth)
    return Outcome(task, truth, detected(rec))


def constant_arm(name: str, tasks: list[str], truth: dict[str, frozenset[DefectClass]], flagged: frozenset[DefectClass]) -> ArmResult:
    return ArmResult(name, [Outcome(t, truth[t], flagged) for t in tasks])


# -- statistics ---------------------------------------------------------------


def percentile(values: list[float], q: float) -> float:
    """Same linear-interpolation percentile as `scripts/intervals.py`."""
    if not values:
        return float("nan")
    ordered = sorted(values)
    idx = (len(ordered) - 1) * q
    low, high = int(idx), min(int(idx) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (idx - low)


def env_losses(arm: ArmResult, profile: CostProfile) -> list[float]:
    return [ArmResult(arm.arm, [o]).expected_loss(profile) for o in arm.outcomes]


def paired_saving(
    arm: ArmResult, floor: ArmResult, profile: CostProfile,
    resamples: int = RESAMPLES, seed: int = SEED,
) -> dict[str, Any]:
    """`floor` loss minus `arm` loss, environments resampled jointly."""
    a, f = env_losses(arm, profile), env_losses(floor, profile)
    assert len(a) == len(f) and [o.env_id for o in arm.outcomes] == [o.env_id for o in floor.outcomes]
    n = len(a)
    point = sum(f) - sum(a)
    if n == 0:
        return {"point": 0.0, "ci95": [None, None], "n": 0, "separated_above_zero": False}
    rng = random.Random(seed)
    diffs = []
    for _ in range(resamples):
        idx = [rng.randrange(n) for _ in range(n)]
        diffs.append(sum(f[i] - a[i] for i in idx))
    lo, hi = percentile(diffs, 0.025), percentile(diffs, 0.975)
    return {
        "point": round(point, 4),
        "ci95": [round(lo, 4), round(hi, 4)],
        "n": n,
        "separated_above_zero": lo > 0,
    }


def cluster_saving(
    arm: ArmResult, floor: ArmResult, profile: CostProfile, cluster_of: dict[str, str],
    resamples: int = RESAMPLES, seed: int = SEED,
) -> dict[str, Any]:
    """The same difference with whole eval packages resampled, not tasks."""
    a, f = env_losses(arm, profile), env_losses(floor, profile)
    by: dict[str, float] = {}
    for o, la, lf in zip(arm.outcomes, a, f):
        by[cluster_of[o.env_id]] = by.get(cluster_of[o.env_id], 0.0) + (lf - la)
    vals = [by[k] for k in sorted(by)]
    if not vals:
        return {"point": 0.0, "ci95": [None, None], "n_clusters": 0}
    rng = random.Random(seed)
    k = len(vals)
    diffs = [sum(vals[rng.randrange(k)] for _ in range(k)) for _ in range(resamples)]
    return {
        "point": round(sum(vals), 4),
        "ci95": [round(percentile(diffs, 0.025), 4), round(percentile(diffs, 0.975), 4)],
        "n_clusters": k,
    }


def hypergeom_sf(k: int, N: int, K: int, n: int) -> float:
    """P(X >= k), X ~ Hypergeometric(population N, successes K, draws n)."""
    if n == 0 or K == 0:
        return 1.0
    total = math.comb(N, n)
    return sum(
        math.comb(K, i) * math.comb(N - K, n - i)
        for i in range(max(k, 0), min(K, n) + 1)
        if n - i <= N - K
    ) / total


def fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a, b], [c, d]] by the probability method."""
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    if n == 0:
        return 1.0

    def p(x: int) -> float:
        return math.comb(r1, x) * math.comb(r2, c1 - x) / math.comb(n, c1)

    obs = p(a)
    lo, hi = max(0, c1 - r2), min(r1, c1)
    return min(1.0, sum(p(x) for x in range(lo, hi + 1) if p(x) <= obs * (1 + 1e-9)))


def flag_table(tasks: list[str], truth: dict[str, frozenset[DefectClass]], flagged: dict[str, bool]) -> dict[str, Any]:
    """Environment-level 2x2: labelled defective or not, flagged or not."""
    a = sum(1 for t in tasks if truth[t] and flagged[t])
    b = sum(1 for t in tasks if truth[t] and not flagged[t])
    c = sum(1 for t in tasks if not truth[t] and flagged[t])
    d = sum(1 for t in tasks if not truth[t] and not flagged[t])
    return {
        "defective_flagged": a, "defective_unflagged": b,
        "clean_flagged": c, "clean_unflagged": d,
        "hypergeometric_p_one_sided": round(hypergeom_sf(a, a + b + c + d, a + b, a + c), 6),
        "fisher_p_two_sided": round(fisher_two_sided(a, b, c, d), 6),
    }


def cell_table(arm: ArmResult) -> dict[str, Any]:
    """(environment, class) cells: does the arm name the labelled class?"""
    n_classes = len(DefectClass)
    N = len(arm.outcomes) * n_classes
    K = arm.n_planted
    n = arm.n_caught + arm.n_spurious
    k = arm.n_caught
    return {
        "cells": N, "labelled_cells": K, "flagged_cells": n, "hits": k,
        "hypergeometric_p_one_sided": round(hypergeom_sf(k, N, K, n), 6) if N else 1.0,
    }


# -- the score ----------------------------------------------------------------


def score(
    frame: list[dict[str, str]],
    labels: dict[str, Any],
    floor: dict[str, Any],
    runs: dict[str, dict[str, Any]],
    profiles: dict[str, CostProfile],
    extra_arms: dict[str, dict[str, list[str]]] | None = None,
) -> dict[str, Any]:
    truth = truth_from_labels(frame, labels)
    status = classify_runs(frame, runs)
    package = {row["task"]: row["package"] for row in frame}
    transferred = frozenset(DefectClass(c) for c in floor["flagged_classes"])
    everything = frozenset(DefectClass)

    def arms_on(tasks: list[str]) -> dict[str, ArmResult]:
        arms = {
            "assay": ArmResult("assay", [assay_outcome(t, truth[t], runs.get(t)) for t in tasks]),
            "transferred_constant_floor": constant_arm("transferred_constant_floor", tasks, truth, transferred),
            "flag_everything": constant_arm("flag_everything", tasks, truth, everything),
            "flag_nothing": constant_arm("flag_nothing", tasks, truth, frozenset()),
        }
        for name, per_task in (extra_arms or {}).items():
            arms[name] = ArmResult(
                name,
                [Outcome(t, truth[t], frozenset(DefectClass(c) for c in per_task.get(t, []))) for t in tasks],
            )
        return arms

    def block(tasks: list[str]) -> dict[str, Any]:
        arms = arms_on(tasks)
        out: dict[str, Any] = {
            "n_environments": len(tasks),
            "n_labelled_defective": sum(1 for t in tasks if truth[t]),
            "n_labelled_defects": sum(len(truth[t]) for t in tasks),
            "profiles": {},
        }
        for pname, profile in profiles.items():
            rows = {name: arm.profile_row(profile) for name, arm in arms.items()}
            saved = {
                other: paired_saving(arms["assay"], arms[other], profile)
                for other in arms if other != "assay"
            }
            out["profiles"][pname] = {"arms": rows, "assay_saved_vs": saved}
        primary = profiles[PRIMARY_PROFILE]
        out["cluster_by_package"] = cluster_saving(
            arms["assay"], arms["transferred_constant_floor"], primary, package
        )
        flagged = {t: bool(runs.get(t, {}).get("findings")) for t in tasks}
        out["environment_flag_table"] = flag_table(tasks, truth, flagged)
        out["assay_cell_table"] = cell_table(arms["assay"])
        out["per_environment"] = {
            o.env_id: {
                "labelled": sorted(d.value for d in o.planted),
                "assay_detected": sorted(d.value for d in o.detected),
                "caught": sorted(d.value for d in o.caught),
                "missed": sorted(d.value for d in o.missed),
                "unchecked": sorted(d.value for d in o.unchecked),
                "spurious": sorted(d.value for d in o.spurious),
            }
            for o in arms["assay"].outcomes
        }
        return out

    admitted = block(sorted(status.admitted))
    executed = sorted(set(status.admitted) | set(status.not_admitted))
    primary = admitted["profiles"][PRIMARY_PROFILE]["assay_saved_vs"]["transferred_constant_floor"]
    n = len(status.admitted)
    complete = not status.missing
    confirmatory = complete and n >= MIN_CONFIRMATORY_N
    if not complete:
        verdict = "INCOMPLETE"
    elif not confirmatory:
        verdict = "PILOT_UNDERPOWERED"
    elif primary["separated_above_zero"]:
        verdict = "SUPPORTED"
    else:
        verdict = "NOT_SUPPORTED"
    return {
        "frame_size": len(frame),
        "n_run": len(executed),
        "n_admitted": n,
        "n_not_admitted": len(status.not_admitted),
        "missing_runs": status.missing,
        "not_admitted": dict(sorted(status.not_admitted.items())),
        "primary_endpoint": {
            "definition": (
                "expected-loss saving of assay over transferred_constant_floor, "
                f"{PRIMARY_PROFILE}, admitted environments, paired environment "
                f"bootstrap ({RESAMPLES} resamples, seed {SEED}); supported iff "
                f"all frame tasks were run, n_admitted >= {MIN_CONFIRMATORY_N}, "
                "and the 95% lower bound is above zero"
            ),
            **primary,
            "confirmatory": confirmatory,
            "verdict": verdict,
        },
        "admitted": admitted,
        "intention_to_audit": block(executed),
    }
