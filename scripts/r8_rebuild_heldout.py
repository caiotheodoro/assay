#!/usr/bin/env python3
"""Rebuild-determinism held-out test. Protocol: docs/PRE-REGISTRATION-R8-REBUILD.md.

    frame     write frozen/frame.json: every registered task outside the development packages
    labels    write frozen/labels.json from a third-party lint report and upstream fix commits
    power     write frozen/power.json: P(SUPPORTED) under stated assumptions, before any run
    manifest  write frozen/manifest.json
    verify    check the frozen inputs against the manifest and the freeze tag
    run       build each frame task three times in fresh processes; one record per task; resumable
    score     write results/r8_rebuild/score.json

Nothing here calls a model. `run` refuses unless HEAD is at the freeze tag with
no frozen path changed, and never runs a task that already has a record.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import resource
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay import heldout, rebuild  # noqa: E402
from assay.costs import load  # noqa: E402
from assay.metrics import ArmResult, Outcome  # noqa: E402
from assay.types import DefectClass  # noqa: E402

OUT = ROOT / "results" / "r8_rebuild"
FROZEN = OUT / "frozen"
RUNS = OUT / "runs"
PROTOCOL = "docs/PRE-REGISTRATION-R8-REBUILD.md"
FROZEN_PATHS = [
    "src/assay/rebuild.py",
    "src/assay/heldout.py",
    "src/assay/metrics.py",
    "src/assay/sweep.py",
    "src/assay/costs",
    "scripts/r8_rebuild_heldout.py",
    "results/r8_rebuild/frozen",
    PROTOCOL,
    "pyproject.toml",
    "uv.lock",
]

AUDITED_RELEASE = "0.18.0"
AUDITED_COMMIT = "ba8d7ed2c194969b556cef6f10eb7db363525d90"
#: Packages on which `assay.rebuild` was run while it was being written. Their
#: outcomes were seen before the freeze, so none of their tasks is in the frame.
DEVELOPMENT_PACKAGES = {
    "lab_bench": "positive control: 2 of its 8 tasks were built during development; all 8 share one loader",
    "gsm8k": "negative control, built during development",
    "arc": "negative control: arc_easy was built during development; arc_challenge shares its loader",
    "piqa": "negative control, built during development",
}
LINT = {"package": "inspect-evals-lint", "version": "0.12.0", "license": "MIT", "rules": ["IEBP010", "IEBP011"]}
#: Upstream commits after 0.18.0 whose subject says a shuffle was given a seed.
UPSTREAM_FIXES = [
    {"package": "gpqa", "commit": "700904ddee2ce14b069f05c941c8e3a6242782dd", "date": "2026-09-10",
     "subject": "fix(gpqa): seed the answer-choice shuffle so every build is the same exam (#2393)"},
    {"package": "sad", "commit": "064b58829166a4c6c67967ec168847daae2afeb2", "date": "2026-10-09",
     "subject": "fix(sad): use fixed default seed (#2405)"},
    {"package": "sad", "commit": "b8e236b21cddf3c4788429573324a3626b17fff3", "date": "2026-10-28",
     "subject": "fix(sad): seed the choice shuffle in the dataset helpers by default (#2661)"},
    {"package": "truthfulqa", "commit": "d7d083c68c972a066ba4e0963dc22f12c01594f2", "date": "2026-10-09",
     "subject": "fix(truthfulqa): seed answer choice shuffling (#2404)"},
    {"package": "mind2web", "commit": "d619c2a16b6dce997ef15e37899c476c5870513c", "date": "2026-10-08",
     "subject": "fix(mind2web): seed each sample's candidate shuffle (#2592)"},
]

CLASS = DefectClass.NONDETERMINISM
PRIMARY_PROFILE = heldout.PRIMARY_PROFILE
PROFILES = ("research-run", "production-training", "benchmark-publication", "flat")
RESAMPLES, SEED = heldout.RESAMPLES, heldout.SEED
COMPARATORS = ("flag_nothing", "flag_nondeterminism_everywhere")
ADMITTED = (rebuild.IDENTICAL, rebuild.DIFFERS)

BUILDS = rebuild.BUILDS
TIMEOUT_S = 600
MIN_FREE_GB = 3.0
CACHE_CAP_GB = 6.0
SCRUB_SUFFIXES = ("_API_KEY", "_API_TOKEN")
SCRUB_NAMES = ("INSPECT_EVAL_MODEL", "INSPECT_GRADER_MODEL", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "GITHUB_TOKEN")


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# -- frame --------------------------------------------------------------------


def stratum(rule: str | None) -> str:
    """Where a task stood before this study, by the static filter's own rule.

    U   never built by this repository: the sweep's static filter excluded it
        as a denied package or for a container artifact, and the 2026-12-03
        held-out frame took only `risk_token:` exclusions.
    O1  in the 2026-12-03 held-out frame: built once there, or attempted.
    O2  passed the static filter: built by the wild sweep.
    """
    if rule is None:
        return "O2"
    return "O1" if rule.startswith("risk_token:") else "U"


def cmd_frame(args) -> int:
    import inspect_ai
    import inspect_evals  # noqa: F401
    from importlib.metadata import version

    from assay.sweep import enumerate_tasks, static_filter

    if version("inspect_evals") != AUDITED_RELEASE:
        raise SystemExit(f"frame needs inspect_evals {AUDITED_RELEASE}, found {version('inspect_evals')}")
    refs = enumerate_tasks()
    kept, excluded = static_filter(refs)
    rule = {e.task: e.rule for e in excluded}
    rows, dev = [], []
    for ref in sorted(refs, key=lambda r: r.name):
        row = {"task": ref.name, "package": ref.package, "stratum": stratum(rule.get(ref.name)),
               "static_rule": rule.get(ref.name)}
        (dev if ref.package in DEVELOPMENT_PACKAGES else rows).append(row)
    write(FROZEN / "frame.json", {
        "release": AUDITED_RELEASE, "inspect_ai": inspect_ai.__version__,
        "n_registered": len(refs), "development_packages": DEVELOPMENT_PACKAGES,
        "development_tasks": dev, "n_frame": len(rows),
        "strata": {s: sum(1 for r in rows if r["stratum"] == s) for s in ("U", "O1", "O2")},
        "tasks": rows,
    })
    print(f"frame: {len(rows)} tasks ({len(dev)} development tasks excluded of {len(refs)})")
    return 0


# -- labels -------------------------------------------------------------------


def cmd_labels(args) -> int:
    """Labels are someone else's: a published lint's two shuffle rules, and upstream's own fixes.

    The lint report is produced outside this repository's environment:

        git -C <inspect_evals clone> archive v0.18.0 | tar -x -C <dir>
        uv venv <venv> && uv pip install --python <venv> inspect-evals-lint==0.12.0
        <venv>/bin/inspect-evals-lint --all --root <dir> --select IEBP010,IEBP011 --output-format json
    """
    lint = read(Path(args.lint_json))
    if lint["version"] != LINT["version"]:
        raise SystemExit(f"lint report is version {lint['version']}, protocol names {LINT['version']}")
    frame = read(FROZEN / "frame.json")
    packages = sorted({r["package"] for r in frame["tasks"]})
    by = {p["name"]: p for p in lint["packages"]}
    trimmed, entries = {}, []
    fixes: dict[str, list[dict]] = {}
    for f in UPSTREAM_FIXES:
        fixes.setdefault(f["package"], []).append(f)
    for name in packages:
        p = by.get(name)
        hits = []
        if p is not None:
            trimmed[name] = {
                "rules": {r["code"]: r["status"] for r in p["rules"] if r["code"] in LINT["rules"]},
                "diagnostics": [
                    {k: d.get(k) for k in ("code", "status", "file", "line", "message")}
                    for d in p["diagnostics"] if d["code"] in LINT["rules"]
                ],
            }
            hits = sorted(c for c, s in trimmed[name]["rules"].items() if s in ("fail", "warn"))
        fixed = fixes.get(name, [])
        if not hits and not fixed:
            continue
        entries.append({
            "package": name, "classes": [CLASS.value],
            "lint_rules": hits, "upstream_fixes": fixed,
            # The stricter reading used by the prespecified sensitivity analysis:
            # the sample itself changes (IEBP010), or upstream fixed it.
            "strict": bool("IEBP010" in hits or fixed),
        })
    write(FROZEN / "lint_shuffle_rules.json", {
        "lint": LINT, "source_tree": {"repo": "UKGovernmentBEIS/inspect_evals", "tag": f"v{AUDITED_RELEASE}", "commit": AUDITED_COMMIT},
        "report_schema_version": lint["schema_version"],
        "frame_packages_not_linted": sorted(set(packages) - set(by)),
        "packages": trimmed,
    })
    write(FROZEN / "labels.json", {
        "class": CLASS.value,
        "rule": "a frame package is labelled NONDETERMINISM iff the lint reports IEBP010 or IEBP011 as fail or warn "
                "on its 0.18.0 source, or an upstream commit after 0.18.0 seeds a shuffle in it; "
                "the label applies to every frame task of the package",
        "entries": entries,
    })
    print(f"labels: {len(entries)} packages, {sum(e['strict'] for e in entries)} strict; "
          f"{len(set(packages) - set(by))} frame packages not linted")
    return 0


def truth_of(frame: dict, labels: dict, strict: bool = False) -> dict[str, frozenset]:
    use = {**labels, "entries": [e for e in labels["entries"] if e["strict"] or not strict]}
    return heldout.truth_from_labels(frame["tasks"], use)


# -- scoring ------------------------------------------------------------------


def fired(rec: dict | None) -> bool:
    return bool(rec) and rec["status"] == rebuild.DIFFERS


def arms(tasks: list[str], truth: dict[str, frozenset], runs: dict[str, dict]) -> dict[str, ArmResult]:
    def assay(t: str) -> Outcome:
        rec = runs.get(t)
        if rec is None or rec["status"] not in ADMITTED:
            # Not built: nothing was compared, so a labelled defect is unchecked
            # and priced as a miss. Silence is never a pass here.
            return Outcome(t, truth[t], frozenset(), truth[t])
        return Outcome(t, truth[t], frozenset({CLASS}) if fired(rec) else frozenset())

    return {
        "assay_rebuild": ArmResult("assay_rebuild", [assay(t) for t in tasks]),
        "flag_nothing": heldout.constant_arm("flag_nothing", tasks, truth, frozenset()),
        "flag_nondeterminism_everywhere": heldout.constant_arm(
            "flag_nondeterminism_everywhere", tasks, truth, frozenset({CLASS})),
    }


def block(tasks: list[str], truth: dict[str, frozenset], runs: dict[str, dict], package: dict[str, str]) -> dict:
    a = arms(tasks, truth, runs)
    out: dict = {"n_tasks": len(tasks), "n_packages": len({package[t] for t in tasks}),
                 "n_labelled_tasks": sum(1 for t in tasks if truth[t]),
                 "n_labelled_packages": len({package[t] for t in tasks if truth[t]}),
                 "n_admitted": sum(1 for t in tasks if runs.get(t, {}).get("status") in ADMITTED),
                 "profiles": {}}
    for name in PROFILES:
        profile = load(name)
        out["profiles"][name] = {
            "loss": {k: v.expected_loss(profile) for k, v in a.items()},
            "assay_saved_vs": {c: heldout.cluster_saving(a["assay_rebuild"], a[c], profile, package, RESAMPLES, SEED)
                               for c in COMPARATORS},
        }
    tp = sum(1 for t in tasks if truth[t] and fired(runs.get(t)))
    fp = sum(1 for t in tasks if not truth[t] and fired(runs.get(t)))
    fn_admitted = sum(1 for t in tasks if truth[t] and runs.get(t, {}).get("status") == rebuild.IDENTICAL)
    fn_not_built = sum(1 for t in tasks if truth[t] and runs.get(t, {}).get("status") not in ADMITTED)
    out["confusion"] = {"true_findings": tp, "spurious_findings": fp, "missed_admitted": fn_admitted,
                        "missed_not_built": fn_not_built,
                        "true_negatives": len(tasks) - tp - fp - fn_admitted - fn_not_built}
    return out


def verdict_of(primary: dict, complete: bool) -> str:
    """Three levels, fixed before the run. Only the first is support.

    With no true finding the saving over `flag_nothing` is <= 0 in every
    resample, so neither of the first two can be reached by silence.
    """
    if not complete:
        return "INCOMPLETE"
    low = {c: primary["assay_saved_vs"][c]["ci95"][0] for c in COMPARATORS}
    if any(v is None for v in low.values()) or not low["flag_nothing"] > 0:
        return "NOT_SUPPORTED"
    return "SUPPORTED" if low["flag_nondeterminism_everywhere"] > 0 else "FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR"


def score(frame: dict, labels: dict, runs: dict[str, dict]) -> dict:
    tasks = sorted(r["task"] for r in frame["tasks"])
    package = {r["task"]: r["package"] for r in frame["tasks"]}
    strat = {r["task"]: r["stratum"] for r in frame["tasks"]}
    truth = truth_of(frame, labels)
    missing = [t for t in tasks if t not in runs]
    whole = block(tasks, truth, runs, package)
    primary = whole["profiles"][PRIMARY_PROFILE]
    return {
        "frame_size": len(tasks), "n_run": len(tasks) - len(missing), "missing_runs": missing,
        "primary_endpoint": {
            "definition": (
                f"all {len(tasks)} frame tasks, a task that was not built counted as no finding; {PRIMARY_PROFILE}; "
                "expected-loss saving of assay_rebuild over flag_nothing AND over flag_nondeterminism_everywhere; "
                f"eval packages resampled ({RESAMPLES} resamples, seed {SEED}); SUPPORTED iff every frame task has "
                "a run record and both 95% lower bounds are above zero; FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR iff only "
                "the bound against flag_nothing is; otherwise NOT_SUPPORTED"),
            "loss": primary["loss"], "assay_saved_vs": primary["assay_saved_vs"],
            "verdict": verdict_of(primary, not missing),
        },
        "intention_to_audit": whole,
        "strata": {s: block([t for t in tasks if strat[t] == s], truth, runs, package) for s in ("U", "O1", "O2")},
        "strict_labels": block(tasks, truth_of(frame, labels, strict=True), runs, package),
        "admitted_only": block([t for t in tasks if runs.get(t, {}).get("status") in ADMITTED], truth, runs, package),
        "not_built": {t: runs[t].get("reason") for t in tasks if t in runs and runs[t]["status"] not in ADMITTED},
        "per_task": {t: {"package": package[t], "stratum": strat[t], "labelled": bool(truth[t]),
                         "status": runs.get(t, {}).get("status"), "kind": runs.get(t, {}).get("kind"),
                         "n_samples": runs.get(t, {}).get("n_samples")} for t in tasks},
    }


# -- power --------------------------------------------------------------------


def draw_runs(by: dict[str, list[str]], truth: dict[str, frozenset], admit: float, sens: float,
              false_fire: float, rng: random.Random) -> dict[str, dict]:
    runs = {}
    for p in sorted(by):
        built = rng.random() < admit
        differs = built and rng.random() < (sens if truth[by[p][0]] else false_fire)
        for t in by[p]:
            runs[t] = {"status": rebuild.DIFFERS if differs else rebuild.IDENTICAL if built else rebuild.NOT_BUILT}
    return runs


def package_savings(tasks: list[str], truth: dict[str, frozenset], runs: dict[str, dict],
                    package: dict[str, str]) -> dict[str, list[float]]:
    """Per package, comparator loss minus assay loss, by the same pricing `score` uses."""
    a = arms(tasks, truth, runs)
    profile = load(PRIMARY_PROFILE)
    mine = heldout.env_losses(a["assay_rebuild"], profile)
    out = {}
    for c in COMPARATORS:
        acc: dict[str, float] = {}
        for t, la, lc in zip(tasks, mine, heldout.env_losses(a[c], profile)):
            acc[package[t]] = acc.get(package[t], 0.0) + (lc - la)
        out[c] = [acc[k] for k in sorted(acc)]
    return out


def simulate(frame: dict, labels: dict, admit: float, sens: float, false_fire: float, sims: int, seed: int,
             resamples: int = 2000) -> dict:
    """P(SUPPORTED) when packages are admitted, detected and falsely flagged independently.

    A package is the unit: its tasks share one loader, so they are built, and
    differ, together. `sens` is P(the three default builds differ | labelled
    and built); it is below one by construction, because the label is a
    property of the source and a shuffle that is off by default is in it.

    The bootstrap here is numpy's (multinomial package counts), not the
    pure-Python one `score` uses; same resampling scheme, different stream.
    """
    import numpy as np

    truth = truth_of(frame, labels)
    by: dict[str, list[str]] = {}
    for r in frame["tasks"]:
        by.setdefault(r["package"], []).append(r["task"])
    package = {r["task"]: r["package"] for r in frame["tasks"]}
    tasks = sorted(package)
    rng, gen = random.Random(seed), np.random.default_rng(seed)
    k = len(by)
    supported, finds, points = 0, 0, []
    for _ in range(sims):
        vals = package_savings(tasks, truth, draw_runs(by, truth, admit, sens, false_fire, rng), package)
        counts = gen.multinomial(k, [1.0 / k] * k, size=resamples)
        lows = [float(np.percentile(counts @ np.array(vals[c]), 2.5)) for c in COMPARATORS]
        supported += all(lo > 0 for lo in lows)
        finds += lows[0] > 0
        points.append(min(sum(vals[c]) for c in COMPARATORS))
    return {"admit": admit, "sensitivity": sens, "false_fire": false_fire, "sims": sims,
            "p_supported": round(supported / sims, 3),
            "p_lower_bound_over_flag_nothing_above_zero": round(finds / sims, 3), "median_binding_saving": sorted(points)[len(points) // 2]}


def cmd_power(args) -> int:
    frame, labels = read(FROZEN / "frame.json"), read(FROZEN / "labels.json")
    truth = truth_of(frame, labels)
    tasks = [r["task"] for r in frame["tasks"]]
    cells = [simulate(frame, labels, a, s, f, args.sims, 20261204 + n)
             for n, (a, s, f) in enumerate((a, s, f) for a in (0.5, 0.7, 0.9, 1.0) for s in (0.3, 0.5, 0.7, 0.9, 1.0) for f in (0.0, 0.05))]
    silent = arms(tasks, truth, {t: {"status": rebuild.IDENTICAL} for t in tasks})
    profile = load(PRIMARY_PROFILE)
    write(FROZEN / "power.json", {
        "what": "P(verdict == SUPPORTED) by simulation from the frozen frame and labels; no frame task had been built",
        "bootstrap_resamples_per_simulation": 2000, "simulations_per_cell": args.sims,
        "n_tasks": len(tasks), "n_labelled_tasks": sum(1 for t in tasks if truth[t]),
        "loss_if_silent": {k: v.expected_loss(profile) for k, v in silent.items()},
        "false_positive_rate_of_the_rule_when_the_probe_is_silent":
            simulate(frame, labels, 1.0, 0.0, 0.0, 50, 1)["p_supported"],
        "cells": cells,
    })
    for c in cells:
        print(c)
    return 0


# -- freeze -------------------------------------------------------------------


def build_manifest() -> dict:
    return {
        "frozen_files": {p.name: sha(p) for p in sorted(FROZEN.glob("*.json")) if p.name != "manifest.json"},
        "detector_sha256": sha(ROOT / "src/assay/rebuild.py"),
        "scoring_sha256": {p: sha(ROOT / p) for p in ("src/assay/heldout.py", "src/assay/metrics.py")},
        "uv_lock_sha256": sha(ROOT / "uv.lock"),
    }


def cmd_manifest(args) -> int:
    write(FROZEN / "manifest.json", build_manifest())
    print("manifest written")
    return 0


def check_freeze(tag: str | None) -> dict:
    if read(FROZEN / "manifest.json") != build_manifest():
        raise SystemExit("freeze violated: a frozen input differs from frozen/manifest.json")
    info = {"manifest": "ok", "head": git("rev-parse", "HEAD")}
    if tag:
        commit = git("rev-parse", f"{tag}^{{commit}}")
        if subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=ROOT).returncode:
            raise SystemExit(f"freeze violated: {tag} is not an ancestor of HEAD")
        if subprocess.run(["git", "diff", "--quiet", commit, "--", *FROZEN_PATHS], cwd=ROOT).returncode:
            raise SystemExit(f"freeze violated: a frozen path differs from {tag} (committed or in the working tree)")
        info.update(tag=tag, tag_commit=commit, tag_object=git("rev-parse", tag),
                    tagger_date=git("for-each-ref", f"refs/tags/{tag}", "--format=%(taggerdate:iso8601-strict)"))
    return info


def cmd_verify(args) -> int:
    print(json.dumps(check_freeze(args.tag), indent=1))
    return 0


# -- run ----------------------------------------------------------------------


def child_env(cache: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.endswith(SCRUB_SUFFIXES) and k not in SCRUB_NAMES}
    env.update(
        HF_HOME=str(cache / "hf"), XDG_CACHE_HOME=str(cache / "xdg"), INSPECT_EVALS_CACHE_DIR=str(cache / "ie"),
        # A task factory has no business starting a container. Point every
        # docker client at a socket that does not exist.
        DOCKER_HOST="unix:///nonexistent/assay-r8-no-docker.sock",
        HF_HUB_DISABLE_TELEMETRY="1", PYTHONPATH=str(ROOT / "src"),
    )
    return env


def tree_bytes(path: Path) -> int:
    total = 0
    for base, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(base, name)).st_size
            except OSError:
                pass
    return total


def cmd_run(args) -> int:
    info = check_freeze(args.tag)
    if info["head"] != info["tag_commit"] and not args.allow_descendant:
        raise SystemExit("run refuses: HEAD is not the freeze tag commit")
    if git("status", "--porcelain", "--", *FROZEN_PATHS):
        raise SystemExit("run refuses: a frozen path is dirty")
    frame = read(FROZEN / "frame.json")
    rows = sorted(frame["tasks"], key=lambda r: r["task"])
    if args.shard:
        i, n = (int(x) for x in args.shard.split("/"))
        rows = [r for k, r in enumerate(rows) if k % n == i - 1]
    scratch = Path(args.scratch)
    RUNS.mkdir(parents=True, exist_ok=True)
    for row in rows:
        path = RUNS / f"{row['task']}.json"
        if path.exists():
            continue
        if shutil.disk_usage(scratch.parent).free / 1e9 < MIN_FREE_GB:
            print(f"stopping before {row['task']}: under {MIN_FREE_GB} GB free", flush=True)
            return 3
        cache = scratch / row["task"]
        shutil.rmtree(cache, ignore_errors=True)
        cache.mkdir(parents=True)
        last = [0.0, 0]

        def watchdog() -> str | None:
            if time.monotonic() - last[0] < 5:
                return None
            last[0], last[1] = time.monotonic(), tree_bytes(cache)
            if last[1] / 1e9 > CACHE_CAP_GB:
                return f"cache_cap: the task's dataset cache passed {CACHE_CAP_GB} GB"
            if shutil.disk_usage(scratch.parent).free / 1e9 < MIN_FREE_GB - 1:
                return f"disk_guard: under {MIN_FREE_GB - 1} GB free"
            return None

        started, t0 = now(), time.monotonic()
        cpu0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        result = rebuild.rebuild_check(
            row["task"], approve="r8 rebuild held-out: task factory only, no solver, scorer, sandbox or model",
            builds=BUILDS, timeout=TIMEOUT_S, env=child_env(cache), watchdog=watchdog)
        cpu1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        rec = result.to_dict()
        rec.update(task=row["task"], package=row["package"], stratum=row["stratum"])
        rec["_run"] = {
            "started_utc": started, "wall_seconds": round(time.monotonic() - t0, 2),
            "child_cpu_seconds": round(cpu1.ru_utime + cpu1.ru_stime - cpu0.ru_utime - cpu0.ru_stime, 2),
            "dataset_cache_bytes": tree_bytes(cache), "head": info["head"], "tag": info["tag"],
            "tag_commit": info["tag_commit"], "shard": args.shard,
        }
        shutil.rmtree(cache, ignore_errors=True)
        write(path, rec)
        print(f"{row['task']}: {rec['status']} {rec['kind'] or ''} {rec['reason'] or ''} "
              f"[{rec['_run']['wall_seconds']}s]"[:200], flush=True)
    return 0


def cmd_score(args) -> int:
    info = check_freeze(args.tag)
    frame, labels = read(FROZEN / "frame.json"), read(FROZEN / "labels.json")
    runs = {p.stem: read(p) for p in sorted(RUNS.glob("*.json"))}
    out = score(frame, labels, runs)
    meta = [r["_run"] for r in runs.values()]
    out.update(
        post_hoc=False, protocol=PROTOCOL, freeze=info,
        all_runs_made_at_one_tag_commit={m["tag_commit"] for m in meta} == {info["tag_commit"]},
        effort={
            "wall_seconds_sum_over_tasks": round(sum(m["wall_seconds"] for m in meta), 1),
            "child_cpu_seconds": round(sum(m["child_cpu_seconds"] for m in meta), 1),
            "dataset_cache_bytes_sum": sum(m["dataset_cache_bytes"] for m in meta),
            "first_run_utc": min(m["started_utc"] for m in meta) if meta else None,
            "last_run_utc": max(m["started_utc"] for m in meta) if meta else None,
            "model_calls": 0, "gpu_seconds": 0, "labels_written_by_this_repository": 0, "usd": 0,
        },
        scored_at_head=git("rev-parse", "HEAD"),
        scored_tree_dirty=bool(git("status", "--porcelain", "--", "src", "scripts", "results/r8_rebuild/frozen", "results/r8_rebuild/runs")),
    )
    write(OUT / "score.json", out)
    p = out["primary_endpoint"]
    print(json.dumps({"verdict": p["verdict"], "loss": p["loss"], "saved": p["assay_saved_vs"],
                      "confusion": out["intention_to_audit"]["confusion"]}, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("frame").set_defaults(fn=cmd_frame)
    s = sub.add_parser("labels"); s.add_argument("--lint-json", required=True); s.set_defaults(fn=cmd_labels)
    s = sub.add_parser("power"); s.add_argument("--sims", type=int, default=300); s.set_defaults(fn=cmd_power)
    sub.add_parser("manifest").set_defaults(fn=cmd_manifest)
    s = sub.add_parser("verify"); s.add_argument("--tag"); s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("run"); s.add_argument("--tag", required=True); s.add_argument("--shard")
    s.add_argument("--scratch", default="/tmp/assay-r8-rebuild"); s.add_argument("--allow-descendant", action="store_true")
    s.set_defaults(fn=cmd_run)
    s = sub.add_parser("score"); s.add_argument("--tag", required=True); s.set_defaults(fn=cmd_score)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
