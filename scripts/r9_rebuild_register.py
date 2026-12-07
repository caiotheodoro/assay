#!/usr/bin/env python3
"""Positive control: rebuild two register tasks whose unseeded shuffles are externally evidenced.

Protocol: docs/PRE-REGISTRATION-R9-REBUILD.md. This is not a validation of the Assay battery.

    frame       copy register YAML + public lint JSON for every candidate into frozen/, write frame/labels
    openedness  write frozen/openedness.json: what was mechanically verified, and what it does not prove
    validate    regression gate: synthetic fixtures + lab_bench DIFFERS + gsm8k/arc_easy/piqa IDENTICAL
    manifest    write frozen/manifest.json
    verify      check the frozen inputs against the manifest and the freeze tag
    run         clone/install/build each frame repository once; one record per entry; resumable
    score       write results/r9_rebuild_register/score.json (pure function of frozen inputs + run records)

Nothing here calls a model. `run` refuses unless HEAD is at the freeze tag with no frozen path
changed, and never runs an entry that already has a record.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay import rebuild  # noqa: E402

OUT = ROOT / "results" / "r9_rebuild_register"
FROZEN = OUT / "frozen"
RUNS = OUT / "runs"
PROTOCOL = "docs/PRE-REGISTRATION-R9-REBUILD.md"
FREEZE_PATHS = [
    "src/assay/rebuild.py",
    "scripts/r9_rebuild_register.py",
    "results/r9_rebuild_register/frozen",
    PROTOCOL,
    "pyproject.toml",
    "uv.lock",
]

REGISTER_REPO = "https://github.com/UKGovernmentBEIS/inspect_evals"
REGISTER_COMMIT = "b4353165b10f40f71aa9b1dbb029cecb0e01389f"
#: The design pinned 218fbcf1..., which does not exist: automation rewrites the register-lint
#: branch. This is the recovered head whose summary.json names REGISTER_COMMIT as its input.
LINT_REPO = "https://github.com/ArcadiaImpact/inspect-evals-actions"
LINT_BRANCH = "register-lint"
LINT_COMMIT = "2e3ef6bdf1b73a60c867b4f16581274c83127a7e"
LINT_RULES = ("IEBP010", "IEBP011")

POSITIVE_IDS = ("openbookqa", "hangman-bench")
INDETERMINATE_IDS = ("manta", "narcbench")

BUILDS = rebuild.BUILDS
TIMEOUT_S = 600
MIN_FREE_GB = 2.0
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


def git(*args: str, cwd=ROOT) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# -- frame --------------------------------------------------------------------


def clone_at(repo: str, commit: str, dest: Path, branch: str | None = None) -> None:
    """Clone enough of `repo` to materialise `commit` at dest, or raise."""
    subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout", repo, str(dest)],
                   check=True, capture_output=True, text=True)
    subprocess.run(["git", "fetch", "origin", commit, "--depth", "2"], cwd=dest,
                   check=True, capture_output=True, text=True)
    subprocess.run(["git", "checkout", "-q", commit], cwd=dest, check=True, capture_output=True, text=True)


def lint_hits(lint_json: dict) -> list[str]:
    hits = []
    for pkg in (lint_json.get("lint") or {}).get("packages", []):
        for rule in pkg.get("rules") or []:
            if rule.get("code") in LINT_RULES and rule.get("status") in ("fail", "warn"):
                hits.append(f"{rule['code']}:{rule['status']}")
    return sorted(set(hits))


def cmd_frame(args) -> int:
    work = Path(args.workdir)
    reg, lint = work / "register-repo", work / "lint-repo"
    if not (reg / "register").is_dir():
        clone_at(REGISTER_REPO, REGISTER_COMMIT, reg)
        subprocess.run(["git", "checkout", "-q", REGISTER_COMMIT, "--", "register"], cwd=reg,
                       check=True, capture_output=True, text=True)
    if not (lint / "results").is_dir():
        clone_at(LINT_REPO, LINT_COMMIT, lint)
    if git("rev-parse", "HEAD", cwd=lint) != LINT_COMMIT:
        raise SystemExit(f"lint clone is not at {LINT_COMMIT}")
    summary = read(lint / "summary.json")
    if summary["registry"]["commit"] != REGISTER_COMMIT:
        raise SystemExit("lint summary names a different register commit than the protocol")
    results = sorted((lint / "results").glob("*.json"))
    rows, raw_lint, raw_yaml = [], {}, {}
    import yaml  # PyYAML is a dev dependency of this repository

    for path in results:
        d = read(path)
        rid = d["id"]
        ypath = reg / "register" / rid / "eval.yaml"
        raw_lint[rid] = d
        entry = {"id": rid, "lint_status": d.get("status"), "lint_hits": lint_hits(d),
                 "repository_url": d.get("repository_url"), "commit": d.get("commit"),
                 "task_paths": d.get("task_paths"), "linted_at": d.get("checked_at")}
        if ypath.is_file():
            y = yaml.safe_load(ypath.read_text(encoding="utf-8"))
            raw_yaml[rid] = ypath.read_text(encoding="utf-8")
            src = (y or {}).get("source") or {}
            entry["yaml_present"] = True
            entry["tasks"] = [t.get("name") for t in (y or {}).get("tasks") or []]
            entry["yaml_repository_url"] = src.get("repository_url")
            entry["yaml_repository_commit"] = src.get("repository_commit")
        else:
            entry["yaml_present"] = False
        rows.append(entry)
    write(FROZEN / "register_evidence.json", {
        "register": {"repo": REGISTER_REPO, "commit": REGISTER_COMMIT},
        "lint": {"repo": LINT_REPO, "branch": LINT_BRANCH, "commit": LINT_COMMIT,
                 "pin_substitution": "the design pinned 218fbcf11213f7a2a2b237fe0e121ac2b7bd8453, which does not exist "
                                     "on the rewritten register-lint branch; this commit's summary.json names the same "
                                     "register commit and its rule-level findings match the design's citations",
                 "generated_at": summary.get("generated_at"), "lint_version": summary.get("lint", {}).get("version")},
        "n_linted_entries": len(rows),
        "entries": rows,
    })
    (FROZEN / "lint_raw").mkdir(parents=True, exist_ok=True)
    for rid, d in raw_lint.items():
        write(FROZEN / "lint_raw" / f"{rid}.json", d)
    (FROZEN / "register_yaml").mkdir(parents=True, exist_ok=True)
    for rid, text in raw_yaml.items():
        (FROZEN / "register_yaml" / f"{rid}.yaml").write_text(text, encoding="utf-8")
    # Labels: A (lint) and B (frozen source audit) must agree. The source audit for the two
    # positives is the frozen excerpt below; manta/narcbench fail B and are indeterminate.
    frame_rows = []
    for rid in POSITIVE_IDS:
        row = next(r for r in rows if r["id"] == rid)
        if not row["lint_hits"]:
            raise SystemExit(f"{rid}: positive evidence A missing on the recovered lint artifact")
        frame_rows.append({
            "id": rid, "task": row["tasks"][0] if row["tasks"] else None,
            "task_path": row["task_paths"][0], "repository_url": row["yaml_repository_url"] or row["repository_url"],
            "commit": row["yaml_repository_commit"] or row["commit"],
        })
    write(FROZEN / "frame.json", {
        "rule": "the two register entries where lint evidence A and the frozen source audit B agree on an "
                "unseeded shuffle reached by default construction; one task per upstream repository",
        "n_frame": len(frame_rows), "entries": frame_rows,
    })
    # Full source archives of the positives at the frozen commits, plus the exact shuffle lines
    # (evidence B) with file hashes, so the label does not rest on prose.
    (FROZEN / "archives").mkdir(parents=True, exist_ok=True)
    audit = {}
    for row in frame_rows:
        rid = row["id"]
        dest = work / f"src-{rid}"
        if not (dest / ".git").exists():
            clone_at(row["repository_url"], row["commit"], dest)
        tar = FROZEN / "archives" / f"{rid}.tar.gz"
        if not tar.is_file():
            subprocess.run(["git", "archive", "-o", str(tar), row["commit"]], cwd=dest, check=True,
                           capture_output=True, text=True)
        rel = row["task_path"]
        fpath = dest / rel
        text = fpath.read_text(encoding="utf-8")
        lines = [f"{n}: {l.strip()}" for n, l in enumerate(text.splitlines(), 1)
                 if "shuffle" in l.lower()]
        audit[rid] = {"file": rel, "sha256": hashlib.sha256(fpath.read_bytes()).hexdigest(),
                      "commit": row["commit"], "shuffle_lines": lines,
                      "archive": f"archives/{rid}.tar.gz", "archive_sha256": sha(tar)}
    write(FROZEN / "source_audit.json", {
        "what": "positive evidence B: the exact lines, in the pinned upstream source at the frozen commit, that "
                "reach an unseeded shuffle in default task construction; written before any execution",
        "entries": audit,
    })
    write(FROZEN / "labels.json", {
        "truth_name": "STATICALLY_EVIDENCED_UNSEEDED_SHUFFLE",
        "positive_evidence": {
            "openbookqa": {
                "lint": "IEBP011 warn",
                "source_excerpt": "src/openbookqa_eval/openbookqa.py: `shuffle: bool = True` in the task signature, "
                                  "passed into hf_dataset without a seed",
            },
            "hangman-bench": {
                "lint": "IEBP011 warn",
                "source_excerpt": "src/hangman_bench/hangman.py: `shuffle: bool = True` in the task signature; "
                                  "MemoryDataset(samples) followed by dataset.shuffle() without a seed",
            },
        },
        "indeterminate": {
            "manta": "lint reports IEBP010 fail/IEBP011 fail, but the records are parse failures caused by a "
                     "byte-order mark in manta_scorer.py: evidence A and B disagree",
            "narcbench": "the IEBP011 hit is StratifiedKFold(..., random_state=seed) in an evaluation helper, "
                         "not task construction: evidence A and B disagree",
        },
        "negative_labels": "none. static absence of a shuffle is not evidence of absence; nothing is priced "
                           "against a negative in this study",
    })
    print(f"frame: {len(frame_rows)} positives from {len(rows)} linted register entries")
    return 0


# -- openedness ---------------------------------------------------------------


def cmd_openedness(args) -> int:
    frame = read(FROZEN / "frame.json")
    names = [e["task"] for e in frame["entries"]] + [e["id"] for e in frame["entries"]]
    urls = [e["repository_url"] for e in frame["entries"]]
    commits = [e["commit"] for e in frame["entries"]]
    checks: dict = {"terms": {}, "term_negative_in_all_tracked_files": True}
    needles = names + urls + commits
    for needle in needles:
        hit = subprocess.run(["git", "grep", "-l", "-F", needle, "HEAD", "--",
                              ".", ":(exclude)results/r9_rebuild_register", ":(exclude)docs/PRE-REGISTRATION-R9-REBUILD.md"],
                             cwd=ROOT, capture_output=True, text=True)
        found = [p for p in hit.stdout.splitlines() if p.strip()]
        checks["terms"][needle] = {"found_in_tracked_files_outside_r9": sorted(found)}
        if found:
            checks["term_negative_in_all_tracked_files"] = False
    log_hits = {}
    for needle in urls + commits:
        hit = subprocess.run(["git", "log", "--all", "--oneline", "-S", needle, "--",
                              ".", ":(exclude)results/r9_rebuild_register"],
                             cwd=ROOT, capture_output=True, text=True)
        log_hits[needle] = [l for l in hit.stdout.splitlines() if l.strip()][:5]
    checks["git_log_S_hits_outside_r9"] = log_hits
    # The v2/r8 frames never name these tasks: verify mechanically.
    overlap = {}
    for prior, key in (("results/v2_heldout/frozen/frame.json", "v2"), ("results/r8_rebuild/frozen/frame.json", "r8")):
        p = ROOT / prior
        if p.is_file():
            prior_tasks = {r.get("task") for r in read(p).get("tasks", [])}
            overlap[key] = sorted(set(names) & prior_tasks)
    checks["overlap_with_prior_frames"] = overlap
    checks["register_dir_in_installed_scope"] = {
        "note": "src/assay/sweep.py states register/ entries are YAML pointers to third-party repositories, "
                "are not importable, and are not shipped in the installed wheel"}
    checks["what_this_proves"] = (
        "no frame task name, repository url, or commit appears in the tracked files or the git history of this "
        "repository outside the r9 study itself, and no frame task is in the v2 or r8 frames")
    checks["what_this_does_not_prove"] = (
        "a negative grep cannot prove that nobody ever executed these task factories in an untracked scratch "
        "directory or on another machine. The operator states that no frame repository was cloned, installed, or "
        "executed by this study before the freeze commit. The exact claim is 'unexecuted in tracked artifacts "
        "and by this study', never 'unopened'.")
    write(FROZEN / "openedness.json", checks)
    bad = [t for t, v in checks["terms"].items() if v["found_in_tracked_files_outside_r9"]]
    if bad or any(overlap.values()) or any(log_hits.values()):
        print("openedness: FAIL", bad, overlap, {k: v for k, v in log_hits.items() if v})
        return 1
    print("openedness: negative in tracked files and history (see what_this_does_not_prove)")
    return 0


# -- validation gate ----------------------------------------------------------


def venv_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.endswith(SCRUB_SUFFIXES) and k not in SCRUB_NAMES}
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    return env


def rebuild_one(target: str, cache: Path, timeout: int = TIMEOUT_S) -> dict:
    env = venv_env()
    env["HF_HOME"] = str(cache / "hf")
    started = time.monotonic()
    r = rebuild.rebuild_check(target, approve="r9 validation gate / positive control",
                              env=env, timeout=timeout)
    d = r.to_dict()
    d["wall_seconds"] = round(time.monotonic() - started, 2)
    return d


def cmd_validate(args) -> int:
    """The regression gate of the protocol. Uses already-opened development tasks only."""
    cache = Path(tempfile.mkdtemp(prefix="assay-r9-validate-"))
    fixture_env = {**venv_env(), "PYTHONPATH": os.pathsep.join(
        [str(ROOT / "tests"), str(ROOT / "src"), os.environ.get("PYTHONPATH", "")])}
    items, failures = [], []

    def record(group: str, name: str, target: str, expect: str, env=None) -> dict:
        started = time.monotonic()
        r = rebuild.rebuild_check(target, approve="r9 validation gate", env=env or venv_env(), timeout=args.timeout)
        ok = r.status == expect
        row = {"group": group, "name": name, "target": target, "expected": expect, "status": r.status,
               "kind": r.kind, "pass": ok, "wall_seconds": round(time.monotonic() - started, 2),
               "n_samples": r.n_samples}
        items.append(row)
        if not ok:
            failures.append(f"{group}/{name}: expected {expect}, got {r.status} ({r.reason or r.kind})")
        print(("PASS " if ok else "FAIL ") + f"{group}/{name}: {r.status}")
        return row

    for name, expect in (("seeded", rebuild.IDENTICAL), ("unseeded_order", rebuild.DIFFERS),
                         ("unseeded_choices", rebuild.DIFFERS), ("raises", rebuild.NOT_BUILT),
                         ("empty", rebuild.NOT_BUILT)):
        record("synthetic", name, f"fixtures_rebuild.tasks:{name}", expect, env=fixture_env)
    for t in ("litqa", "dbqa", "cloning_scenarios", "protocolqa", "seqqa", "suppqa", "figqa", "tableqa"):
        record("lab_bench", f"lab_bench_{t}", f"lab_bench_{t}", rebuild.DIFFERS)
    for t in ("gsm8k", "arc_easy", "piqa"):
        record("negative_reference", t, t, rebuild.IDENTICAL)
    out = {"started": now(), "gate_passed": not failures, "failures": failures, "items": items,
           "note": "regression evidence over already-opened development tasks; these are smoke tests and "
                   "carry no inferential weight for the frame"}
    write(FROZEN / "validation.json", out)
    try:
        shutil.rmtree(cache)
    except OSError:
        pass
    if failures:
        print("validation gate FAILED:", *failures, sep="\n  ")
        return 1
    print("validation gate passed")
    return 0


# -- freeze -------------------------------------------------------------------


def build_manifest() -> dict:
    files = {}
    for p in sorted(FROZEN.rglob("*")):
        if p.is_file() and p.name != "manifest.json":
            files[str(p.relative_to(FROZEN))] = sha(p)
    return {
        "frozen_files": files,
        "detector_sha256": sha(ROOT / "src/assay/rebuild.py"),
        "harness_sha256": sha(ROOT / "scripts/r9_rebuild_register.py"),
        "protocol_sha256": sha(ROOT / PROTOCOL),
        "pyproject_sha256": sha(ROOT / "pyproject.toml"),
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
        if subprocess.run(["git", "diff", "--quiet", commit, "--", *FREEZE_PATHS], cwd=ROOT).returncode:
            raise SystemExit(f"freeze violated: a frozen path differs from {tag}")
        info.update(tag=tag, tag_commit=commit,
                    tagger_date=git("for-each-ref", f"refs/tags/{tag}", "--format=%(taggerdate:iso8601-strict)"))
    return info


def cmd_verify(args) -> int:
    print(json.dumps(check_freeze(args.tag), indent=1))
    return 0


# -- run ----------------------------------------------------------------------


def scrubbed_env(cache: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.endswith(SCRUB_SUFFIXES) and k not in SCRUB_NAMES}
    env.update(
        HF_HOME=str(cache / "hf"), XDG_CACHE_HOME=str(cache / "xdg"),
        DOCKER_HOST="unix:///nonexistent/assay-r9-no-docker.sock",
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


def import_target(entry: dict) -> str:
    """`src/openbookqa_eval/openbookqa.py` + task `openbookqa` -> `openbookqa_eval.openbookqa:openbookqa`."""
    path = entry["task_path"]
    if path.startswith("src/"):
        path = path[len("src/"):]
    module = path[: -len(".py")].replace("/", ".")
    return f"{module}:{entry['task']}"


def run_entry(entry: dict, workroot: Path, freeze_info: dict) -> dict:
    """One run record: clone at the frozen commit, install in a fresh venv, build three times.

    No retries, no patches, no dependency edits. Whatever happens is the record.
    """
    rid = entry["id"]
    started = now()
    t0 = time.monotonic()
    cpu0 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime
    rec: dict = {"id": rid, "task": entry["task"], "freeze_tag_commit": freeze_info.get("tag_commit"),
                 "head": freeze_info["head"], "started_utc": started, "repository_url": entry["repository_url"],
                 "commit": entry["commit"], "install_attempts": 0, "build_processes": 0}
    work = workroot / rid
    cache = work / "cache"
    try:
        work.mkdir(parents=True)
        clone = work / "src"
        archive = FROZEN / "archives" / f"{rid}.tar.gz"
        if archive.is_file():
            clone.mkdir()
            with tarfile.open(archive) as tf:
                tf.extractall(clone, filter="data")
            rec["source"] = "frozen_archive"
        else:
            subprocess.run(["git", "clone", "-q", entry["repository_url"], str(clone)],
                           check=True, capture_output=True, text=True, timeout=300)
            subprocess.run(["git", "checkout", "-q", entry["commit"]], cwd=clone,
                           check=True, capture_output=True, text=True, timeout=120)
            rec["source"] = "upstream_clone_at_frozen_commit"
        venv = work / "venv"
        env = scrubbed_env(cache)
        rec["install_attempts"] = 1
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True, text=True, timeout=300)
        pip = [str(venv / "bin" / "python"), "-m", "pip", "install", "--quiet"]
        subprocess.run(pip + ["--upgrade", "pip"], check=True, capture_output=True, text=True, timeout=300, env=env)
        subprocess.run(pip + [str(clone)], check=True, capture_output=True, text=True, timeout=1800, env=env)
        freeze_out = subprocess.run([str(venv / "bin" / "python"), "-m", "pip", "freeze"],
                                    check=True, capture_output=True, text=True, env=env).stdout
        rec["install_digest"] = hashlib.sha256(freeze_out.encode()).hexdigest()
        rec["install_n_packages"] = len(freeze_out.strip().splitlines())
        target = import_target(entry)
        rec["import_target"] = target
        rec["build_processes"] = BUILDS
        r = rebuild.rebuild_check(target, approve="r9 positive control: externally evidenced unseeded shuffle",
                                  python=str(venv / "bin" / "python"), env=env, timeout=TIMEOUT_S)
        rec.update(r.to_dict())
    except subprocess.CalledProcessError as e:
        rec["status"] = rebuild.NOT_BUILT
        tail = (e.stderr or e.stdout or "").strip().splitlines()
        rec["reason"] = f"install_or_clone_failed: {(tail[-1] if tail else str(e))[:300]}"
    except (subprocess.TimeoutExpired, OSError, tarfile.TarError) as e:
        rec["status"] = rebuild.NOT_BUILT
        rec["reason"] = f"harness_error: {type(e).__name__}: {str(e)[:300]}"
    cpu1 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime
    rec["wall_seconds"] = round(time.monotonic() - t0, 2)
    rec["child_cpu_seconds"] = round(cpu1 - cpu0, 2)
    rec["cache_bytes"] = tree_bytes(cache) if cache.is_dir() else 0
    rec["model_calls"] = 0
    rec["gpu_seconds"] = 0
    rec["usd"] = 0
    return rec


def cmd_run(args) -> int:
    info = check_freeze(args.tag)
    if info["head"] != info["tag_commit"] and not args.allow_descendant:
        raise SystemExit("run refuses: HEAD is not the freeze tag commit")
    if git("status", "--porcelain", "--", *FREEZE_PATHS):
        raise SystemExit("run refuses: a frozen path is dirty")
    frame = read(FROZEN / "frame.json")
    workroot = Path(args.workdir)
    workroot.mkdir(parents=True, exist_ok=True)
    for entry in sorted(frame["entries"], key=lambda e: e["id"]):
        out = RUNS / f"{entry['id']}.json"
        if out.exists():
            print(f"{entry['id']}: record exists, skipping (no reruns)")
            continue
        free_gb = shutil.disk_usage(ROOT).free / 1e9
        if free_gb < MIN_FREE_GB:
            raise SystemExit(f"stop rule: {free_gb:.1f} GB free < {MIN_FREE_GB} GB")
        print(f"{entry['id']}: cloning, installing, building x{BUILDS} ...")
        rec = run_entry(entry, workroot, info)
        write(out, rec)
        print(f"{entry['id']}: {rec.get('status')} ({rec.get('kind') or rec.get('reason') or ''}) "
              f"in {rec['wall_seconds']}s")
    return 0


# -- score --------------------------------------------------------------------


def verdict_of(records: dict[str, dict], frame: dict) -> str:
    """Fixed before the run; the protocol names exactly these five outcomes."""
    ids = [e["id"] for e in frame["entries"]]
    if any(i not in records for i in ids):
        return "INCOMPLETE"
    statuses = {i: records[i].get("status") for i in ids}
    if any(s == rebuild.NOT_BUILT for s in statuses.values()):
        return "REACH_FAILURE"
    if all(s == rebuild.DIFFERS for s in statuses.values()):
        return "REBUILD_POSITIVE_CONTROL_PASS"
    return "MECHANISM_FAILURE"


def score(frame: dict, labels: dict, records: dict[str, dict], validation: dict) -> dict:
    ids = [e["id"] for e in frame["entries"]]
    verdict = verdict_of(records, frame)
    effort = {
        "wall_seconds": round(sum(r.get("wall_seconds", 0.0) for r in records.values()), 2),
        "child_cpu_seconds": round(sum(r.get("child_cpu_seconds", 0.0) for r in records.values()), 2),
        "cache_bytes": sum(r.get("cache_bytes", 0) for r in records.values()),
        "install_attempts": sum(r.get("install_attempts", 0) for r in records.values()),
        "build_processes": sum(r.get("build_processes", 0) for r in records.values()),
        "model_calls": sum(r.get("model_calls", 0) for r in records.values()),
        "gpu_seconds": sum(r.get("gpu_seconds", 0) for r in records.values()),
        "usd": sum(r.get("usd", 0) for r in records.values()),
        "human_labels": 0,
        "network_bytes": "not measured; omitted rather than estimated",
        "validation_wall_seconds": round(sum(i.get("wall_seconds", 0.0) for i in validation.get("items", [])), 2),
    }
    return {
        "study": "R9-REBUILD-REGISTER (narrowed positive control)",
        "what_this_is": "a positive-control demonstration of the assay.rebuild mechanism, unchanged, on two "
                        "register repositories it never executed. It is not a validation of the Assay battery, "
                        "not a specificity or sensitivity estimate, and not a comparison with the static lint "
                        "that supplied the labels.",
        "truth_name": labels["truth_name"],
        "verdict": verdict,
        "verdict_rule": "REBUILD_POSITIVE_CONTROL_PASS iff both frame entries are admitted and both are DIFFERS; "
                        "REACH_FAILURE iff any is NOT_BUILT; MECHANISM_FAILURE iff any admitted entry is IDENTICAL; "
                        "INCOMPLETE iff any entry lacks a record",
        "frame_size": len(ids),
        "per_entry": {i: {"status": records.get(i, {}).get("status"), "kind": records.get(i, {}).get("kind"),
                          "n_samples": records.get(i, {}).get("n_samples"),
                          "positions_differing": records.get(i, {}).get("positions_differing"),
                          "samples_not_shared": records.get(i, {}).get("samples_not_shared"),
                          "distinct_builds": records.get(i, {}).get("distinct_builds"),
                          "reason": records.get(i, {}).get("reason")} for i in ids},
        "validation_gate": {"passed": validation.get("gate_passed"), "failures": validation.get("failures")},
        "effort": effort,
        "interpretation": {
            "REBUILD_POSITIVE_CONTROL_PASS": "the mechanism reproduced two externally visible unseeded "
                                             "construction shuffles in repositories it had never executed",
            "MECHANISM_FAILURE": "direct evidence against the rebuild mechanism for this defect class on these "
                                 "two repositories",
            "REACH_FAILURE": "an installation/reach failure of the harness or ecosystem; not evidence about "
                             "the detector, and itself the main result",
        }.get(verdict, "no inference; the run did not complete"),
    }


def cmd_score(args) -> int:
    frame, labels = read(FROZEN / "frame.json"), read(FROZEN / "labels.json")
    validation = read(FROZEN / "validation.json") if (FROZEN / "validation.json").is_file() else {}
    records = {p.stem: read(p) for p in sorted(RUNS.glob("*.json"))}
    out = score(frame, labels, records, validation)
    info = check_freeze(args.tag) if args.tag else {}
    out["freeze"] = info
    write(OUT / "score.json", out)
    print(f"verdict: {out['verdict']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("frame", "openedness", "validate", "manifest", "verify", "run", "score"):
        p = sub.add_parser(name)
        p.add_argument("--tag", default=os.environ.get("R9_FREEZE_TAG", "r9-rebuild-register-freeze"))
        p.add_argument("--workdir", default="/tmp/assay-r9")
        p.add_argument("--timeout", type=int, default=TIMEOUT_S)
        p.add_argument("--allow-descendant", action="store_true")
    args = ap.parse_args()
    return globals()[f"cmd_{args.cmd}"](args)


if __name__ == "__main__":
    raise SystemExit(main())
