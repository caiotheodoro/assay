#!/usr/bin/env python3
"""DESIGN-V2 held-out measurement: freeze, run once, score once.

Protocol: docs/PRE-REGISTRATION-V2-HELDOUT.md. Arithmetic: src/assay/heldout.py.

  frame       write frozen/frame.json and frozen/floor.json (no task is built)
  labels      write frozen/labels.json from the upstream changelog + frozen codes
  manifest    hash every frozen input and the detector source
  verify      check the manifest, and with --tag that nothing moved since the tag
  run         run the frozen battery once per frame task (resumable, never re-runs)
  benchguard  run BenchGuard's released deterministic checks (published auditor arm)
  score       compute the pre-registered endpoint from the run records

`run` refuses to start unless --tag names a tag that is an ancestor of HEAD and
the detector, this script, the protocol and the frozen inputs are byte-identical
to it. A task with a run record is never run again: delete nothing, re-run
nothing. Each task runs in a child process with its own throwaway dataset cache.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay import heldout  # noqa: E402
from assay.costs import load  # noqa: E402

FROZEN = ROOT / heldout.FROZEN_DIR
RUNS = ROOT / heldout.RUNS_DIR
OUT = ROOT / "results" / "v2_heldout"
PROTOCOL = "docs/PRE-REGISTRATION-V2-HELDOUT.md"
#: Paths that must be identical between the freeze tag and the run.
FROZEN_PATHS = [
    "src/assay",
    "scripts/v2_heldout.py",
    "results/v2_heldout/frozen",
    PROTOCOL,
    "pyproject.toml",
    "uv.lock",
]
PROFILES = ["research-run", "production-training", "benchmark-publication", "flat"]
TIMEOUT_S = 600
N_SAMPLES = 25
SAMPLE_SEED = 0
MIN_FREE_GB = 3.0
BENCHGUARD_COMMIT = "ffcbcc54166119daab558e29957f8a7a67031cfd"
BENCHGUARD_MIN_CONFIDENCE = 0.3
#: Model credentials are removed from the child environment so that a scorer
#: which reaches for a model fails loudly instead of being graded by one.
SCRUBBED_ENV_SUFFIXES = ("_API_KEY", "_API_TOKEN")
SCRUBBED_ENV = ("INSPECT_EVAL_MODEL", "INSPECT_GRADER_MODEL", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def detector_hash() -> str:
    """One hash over every tracked file under src/assay, in path order."""
    import hashlib

    h = hashlib.sha256()
    for rel in sorted(git("ls-files", "src/assay").splitlines()):
        h.update(rel.encode())
        h.update(b"\0")
        h.update((ROOT / rel).read_bytes())
        h.update(b"\0")
    return h.hexdigest()


# -- frame --------------------------------------------------------------------


def cmd_frame(args) -> int:
    from importlib.metadata import version

    from assay.sweep import enumerate_tasks, static_filter

    if version("inspect_evals") != heldout.AUDITED_RELEASE:
        raise SystemExit(f"inspect_evals must be {heldout.AUDITED_RELEASE}")
    refs = enumerate_tasks()
    kept, excluded = static_filter(refs)
    frame = sorted(
        (
            {"task": e.task, "package": e.package, "static_rule": e.rule}
            for e in excluded
            if e.rule.startswith(heldout.FRAME_RULE_PREFIX)
        ),
        key=lambda r: r["task"],
    )
    write(
        FROZEN / "frame.json",
        {
            "source": "inspect_evals",
            "release": heldout.AUDITED_RELEASE,
            "inspect_ai": version("inspect_ai"),
            "n_registered": len(refs),
            "n_statically_kept_and_therefore_already_opened": len(kept),
            "already_opened": sorted(r.name for r in kept),
            "n_statically_excluded": len(excluded),
            "rule": (
                "every task assay.sweep.static_filter excluded with a rule starting "
                f"{heldout.FRAME_RULE_PREFIX!r}; denied_package and container_artifact "
                "exclusions are outside the frame"
            ),
            "tasks": frame,
        },
    )
    pf = read(ROOT / "results/prevalence_floor.json")
    row = pf["splits"]["all"]["profiles"][heldout.PRIMARY_PROFILE]
    write(
        FROZEN / "floor.json",
        {
            "name": "transferred_constant_floor",
            "fitted_on": "the 33-environment corpus (results/full_run.json), split 'all'",
            "profile": heldout.PRIMARY_PROFILE,
            "rule": "flag class d iff p_d * miss_cost_d > (1 - p_d) * false_alarm (scripts/prevalence_floor.py)",
            "source": "results/prevalence_floor.json",
            "source_sha256": heldout.sha256_file(ROOT / "results/prevalence_floor.json"),
            "flagged_classes": row["prevalence_floor_flagged_classes"],
            "applied": "the same constant set on every held-out environment, under every profile; never refitted",
        },
    )
    print(f"frame: {len(frame)} tasks in {len({r['package'] for r in frame})} packages")
    return 0


# -- labels -------------------------------------------------------------------


def cmd_labels(args) -> int:
    codes = read(FROZEN / "codes.json")
    frame = read(FROZEN / "frame.json")["tasks"]
    text = Path(args.changelog).read_text(encoding="utf-8")
    if heldout.sha256_text(text) != codes["changelog"]["sha256"]:
        raise SystemExit("changelog does not match the sha256 pinned in codes.json")
    entries = heldout.entries_for_packages(heldout.changelog_entries(text), codes["alias"])
    packages = {r["package"] for r in frame}
    assert set(codes["alias"]) == packages, "alias table must cover exactly the frame packages"
    coded = {int(k): v for k, v in codes["codes"].items()}
    out, seen = [], set()
    for e in entries:
        code = coded.get(e["line"])
        if code is None:
            raise SystemExit(f"uncoded changelog entry at line {e['line']} ({e['package']})")
        seen.add(e["line"])
        if code["rule"] not in codes["codebook"]:
            raise SystemExit(f"line {e['line']}: unknown rule {code['rule']}")
        allowed = set(codes["codebook"][code["rule"]]["classes"])
        if not set(code["classes"]) <= allowed:
            raise SystemExit(f"line {e['line']}: classes outside rule {code['rule']}")
        out.append({**e, **code})
    stray = set(coded) - seen
    if stray:
        raise SystemExit(f"codes for lines that are not frame-package entries: {sorted(stray)}")
    labels = {
        "label_source": "upstream inspect_evals CHANGELOG.md, section 'Existing Evals'",
        "changelog": codes["changelog"],
        "releases": list(heldout.LABEL_RELEASES),
        "codebook": codes["codebook"],
        "n_entries": len(out),
        "n_entries_labelled": sum(1 for e in out if e["classes"]),
        "entries": out,
    }
    truth = heldout.truth_from_labels(frame, labels)
    labels["task_labels"] = {t: sorted(c.value for c in cs) for t, cs in sorted(truth.items())}
    labels["n_tasks_labelled_defective"] = sum(1 for cs in truth.values() if cs)
    write(FROZEN / "labels.json", labels)
    print(f"labels: {len(out)} entries, {labels['n_entries_labelled']} labelled, "
          f"{labels['n_tasks_labelled_defective']} of {len(frame)} tasks defective")
    return 0


# -- manifest / verify --------------------------------------------------------

MANIFEST_FILES = ["frame.json", "floor.json", "codes.json", "labels.json", "benchguard_mapping.json"]


def build_manifest() -> dict:
    return {
        "frozen_files": {name: heldout.sha256_file(FROZEN / name) for name in MANIFEST_FILES},
        "detector_sha256": detector_hash(),
        "script_sha256": heldout.sha256_file(ROOT / "scripts/v2_heldout.py"),
        "protocol_sha256": heldout.sha256_file(ROOT / PROTOCOL),
        "uv_lock_sha256": heldout.sha256_file(ROOT / "uv.lock"),
    }


def cmd_manifest(args) -> int:
    write(FROZEN / "manifest.json", build_manifest())
    print("manifest written")
    return 0


def check_freeze(tag: str | None) -> dict:
    recorded = read(FROZEN / "manifest.json")
    current = build_manifest()
    # The manifest cannot contain the hash of the script and protocol that were
    # committed after it without a fixed point; the tag binds those instead.
    for key in ("frozen_files", "detector_sha256", "uv_lock_sha256"):
        if recorded[key] != current[key]:
            raise SystemExit(f"freeze violated: {key} differs from frozen/manifest.json")
    info = {"manifest": "ok", "head": git("rev-parse", "HEAD")}
    if tag:
        commit = git("rev-parse", f"{tag}^{{commit}}")
        ok = subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=ROOT).returncode == 0
        if not ok:
            raise SystemExit(f"freeze violated: {tag} is not an ancestor of HEAD")
        moved = subprocess.run(["git", "diff", "--quiet", commit, "--", *FROZEN_PATHS], cwd=ROOT).returncode
        if moved:
            raise SystemExit(f"freeze violated: a frozen path differs from {tag} (committed or in the working tree)")
        info.update(
            tag=tag,
            tag_commit=commit,
            tag_object=git("rev-parse", tag),
            tagger_date=git("for-each-ref", f"refs/tags/{tag}", "--format=%(taggerdate:iso8601-strict)"),
        )
    return info


def cmd_verify(args) -> int:
    print(json.dumps(check_freeze(args.tag), indent=1))
    return 0


# -- run ----------------------------------------------------------------------


def child_env(cache: Path, approval: str) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.endswith(SCRUBBED_ENV_SUFFIXES) and k not in SCRUBBED_ENV
    }
    env.update(
        HF_HOME=str(cache / "hf"),
        XDG_CACHE_HOME=str(cache / "xdg"),
        INSPECT_EVALS_CACHE_DIR=str(cache / "ie"),
        HF_HUB_DISABLE_PROGRESS_BARS="1",
        TOKENIZERS_PARALLELISM="false",
        # Third-party scorers run in the child process, uncontained. The
        # operator states the reason on the command line; it is not defaulted.
        ASSAY_APPROVE_ALL=approval,
    )
    return env


def cmd_run(args) -> int:
    from assay.sweep import enumerate_tasks, sweep_task_isolated

    freeze = check_freeze(args.tag)
    frame = read(FROZEN / "frame.json")["tasks"]
    refs = {r.name: r for r in enumerate_tasks()}
    shard_i, shard_n = (int(x) for x in args.shard.split("/"))
    todo = [row for i, row in enumerate(frame) if i % shard_n == shard_i]
    if args.only:
        todo = [row for row in todo if row["task"] in set(args.only)]
    RUNS.mkdir(parents=True, exist_ok=True)
    scratch = Path(args.scratch)
    for row in todo:
        task = row["task"]
        dest = RUNS / f"{task}.json"
        if dest.exists():
            print(f"skip {task}: run record exists", flush=True)
            continue
        free_gb = shutil.disk_usage(scratch.parent if not scratch.exists() else scratch).free / 2**30
        if free_gb < MIN_FREE_GB:
            print(f"stop: {free_gb:.1f} GB free is below {MIN_FREE_GB}; resume later", flush=True)
            return 3
        cache = scratch / task
        cache.mkdir(parents=True, exist_ok=True)
        saved = dict(os.environ)
        os.environ.clear()
        os.environ.update(child_env(cache, args.approve_all))
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        started, wall0 = now(), time.monotonic()
        try:
            result = sweep_task_isolated(
                refs[task], n_samples=N_SAMPLES, seed=SAMPLE_SEED, timeout=TIMEOUT_S
            )
        finally:
            os.environ.clear()
            os.environ.update(saved)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cache_bytes = sum(p.stat().st_size for p in cache.rglob("*") if p.is_file())
        shutil.rmtree(cache, ignore_errors=True)
        record = result.to_dict()
        record["_run"] = {
            "started_utc": started,
            "wall_seconds": round(time.monotonic() - wall0, 2),
            "child_cpu_seconds": round(
                (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime), 2
            ),
            "dataset_cache_bytes": cache_bytes,
            "head": freeze["head"],
            "tag": freeze.get("tag"),
            "tag_commit": freeze.get("tag_commit"),
            "n_samples": N_SAMPLES,
            "sample_seed": SAMPLE_SEED,
            "timeout_s": TIMEOUT_S,
        }
        write(dest, record)
        print(f"{task}: {record['status']} findings={len(record['findings'])} "
              f"wall={record['_run']['wall_seconds']}s  {(record.get('reason') or '')[:110]}", flush=True)
    return 0


# -- benchguard ---------------------------------------------------------------


def cmd_benchguard(args) -> int:
    """BenchGuard's deterministic checks over each frame task's shipped source.

    This is `benchguard --deterministic-only` reduced to its check registry:
    the LLM protocols, which are BenchGuard's main contribution, are NOT run.
    """
    check_freeze(args.tag)
    bg = Path(args.benchguard).resolve()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=bg, capture_output=True, text=True, check=True).stdout.strip()
    if commit != BENCHGUARD_COMMIT:
        raise SystemExit(f"BenchGuard checkout is {commit}, protocol pins {BENCHGUARD_COMMIT}")
    sys.path.insert(0, str(bg / "src"))
    import inspect_evals
    from benchguard.checks import CheckRegistry
    from benchguard.core.context import VerificationContext

    mapping = read(FROZEN / "benchguard_mapping.json")["by_check"]
    frame = read(FROZEN / "frame.json")["tasks"]
    pkg_root = Path(inspect_evals.__file__).parent
    per_task, raw = {}, {}
    for row in frame:
        files = sorted((pkg_root / row["package"]).rglob("*.py"))
        source = "\n\n".join(f"# --- {f.relative_to(pkg_root)}\n{f.read_text(encoding='utf-8', errors='replace')}" for f in files)
        ctx = VerificationContext(
            task_id=row["task"], benchmark="inspect_evals",
            task_instruction="", gold_program_source="", eval_script_source=source,
        )
        findings = CheckRegistry.run_all(ctx, audit_mode="definition")
        rows = [
            {"check": f.protocol, "subcategory": f.subcategory, "severity": f.severity.value,
             "confidence": f.confidence, "title": f.title,
             "reported": f.confidence >= BENCHGUARD_MIN_CONFIDENCE,
             "mapped_class": mapping.get(f.protocol)}
            for f in findings
        ]
        raw[row["task"]] = {"n_source_files": len(files), "source_sha256": heldout.sha256_text(source), "findings": rows}
        per_task[row["task"]] = sorted({r["mapped_class"] for r in rows if r["reported"] and r["mapped_class"]})
    write(
        OUT / "benchguard.json",
        {
            "arm": "benchguard_deterministic",
            "what": "BenchGuard deterministic check registry (the --deterministic-only path); LLM protocols not run",
            "benchguard_commit": commit,
            "min_confidence": BENCHGUARD_MIN_CONFIDENCE,
            "input": "all .py files of the task's inspect_evals package at the audited release, as eval_script_source; "
                     "gold program and instruction left empty",
            "checks": [fn.__name__ for fn in CheckRegistry.registered()],
            "head": git("rev-parse", "HEAD"),
            "detections": per_task,
            "raw": raw,
        },
    )
    n = sum(1 for v in per_task.values() if v)
    print(f"benchguard: {n} of {len(frame)} tasks carry a mapped, reported finding")
    return 0


# -- score --------------------------------------------------------------------


def cmd_score(args) -> int:
    freeze = check_freeze(args.tag)
    frame_doc = read(FROZEN / "frame.json")
    frame = frame_doc["tasks"]
    runs = {p.stem: read(p) for p in sorted(RUNS.glob("*.json"))}
    extra = {}
    bg_path = OUT / "benchguard.json"
    if bg_path.exists():
        extra["benchguard_deterministic"] = read(bg_path)["detections"]
    result = heldout.score(
        frame, read(FROZEN / "labels.json"), read(FROZEN / "floor.json"), runs,
        {name: load(name) for name in PROFILES}, extra,
    )
    tags = {r["_run"].get("tag_commit") for r in runs.values()}
    effort = {
        "tasks_run": len(runs),
        "child_cpu_seconds": round(sum(r["_run"]["child_cpu_seconds"] for r in runs.values()), 2),
        "wall_seconds_summed_over_tasks": round(sum(r["_run"]["wall_seconds"] for r in runs.values()), 2),
        "dataset_cache_bytes_summed": sum(r["_run"]["dataset_cache_bytes"] for r in runs.values()),
        "first_started_utc": min((r["_run"]["started_utc"] for r in runs.values()), default=None),
        "last_started_utc": max((r["_run"]["started_utc"] for r in runs.values()), default=None),
        "gpu_seconds": 0,
        "model_calls": 0,
        "usd": 0,
    }
    by_reason: dict[str, int] = {}
    for r in runs.values():
        if r["status"] != heldout.ADMITTED_STATUS:
            key = f"{r['status']}:{(r.get('reason') or '').split(':', 1)[0]}"
            by_reason[key] = by_reason.get(key, 0) + 1
    write(
        OUT / "score.json",
        {
            "measurement": "DESIGN-V2 held-out, agent-registered (docs/PRE-REGISTRATION-V2-HELDOUT.md)",
            "post_hoc": False,
            "protocol": PROTOCOL,
            "freeze": freeze,
            "all_runs_made_at_one_tag_commit": len(tags) == 1 and tags == {freeze.get("tag_commit")},
            "source": {"package": "inspect_evals", "release": frame_doc["release"]},
            "resamples": heldout.RESAMPLES,
            "seed": heldout.SEED,
            "resampling_unit": "environment",
            "non_admission_by_reason": dict(sorted(by_reason.items())),
            "effort_observed": effort,
            **result,
        },
    )
    p = result["primary_endpoint"]
    print(f"admitted {result['n_admitted']} of {result['frame_size']}; primary saving "
          f"{p['point']} ci95 {p['ci95']} -> {p['verdict']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("frame").set_defaults(fn=cmd_frame)
    p = sub.add_parser("labels"); p.add_argument("--changelog", required=True); p.set_defaults(fn=cmd_labels)
    sub.add_parser("manifest").set_defaults(fn=cmd_manifest)
    p = sub.add_parser("verify"); p.add_argument("--tag"); p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("run")
    p.add_argument("--tag", required=True)
    p.add_argument("--shard", default="0/1")
    p.add_argument("--only", nargs="*")
    p.add_argument("--scratch", default="/tmp/assay-v2-heldout-cache")
    p.add_argument("--approve-all", required=True, metavar="REASON",
                   help="consent to run third-party scorers uncontained in a child process")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("benchguard")
    p.add_argument("--tag", required=True)
    p.add_argument("--benchguard", required=True, help="checkout of github.com/XinmingTu/BenchGuard at the pinned commit")
    p.set_defaults(fn=cmd_benchguard)
    p = sub.add_parser("score"); p.add_argument("--tag", required=True); p.set_defaults(fn=cmd_score)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
