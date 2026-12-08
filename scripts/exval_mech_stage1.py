#!/usr/bin/env python3
"""EXVAL-MECH stage one: freeze vocabulary, enumerate a census, stop.

This harness intentionally stops before validation. It does not run Assay,
does not execute candidate units, does not label outcomes, does not score
comparators, and does not claim external validation.

Commands:
  vocabulary  write frozen/stage1_vocabulary.json before any census
  power       write frozen/power_reference.json with exact integer arithmetic
  census      clone/read pinned public sources, write census artifacts
  validate    strict schema and consistency checks over those artifacts
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay import exval_stage1 as ex  # noqa: E402
from assay.types import DEFAULT_SEVERITY, DefectClass  # noqa: E402

OUT = ROOT / "results" / "exval_mech"
FROZEN = OUT / "frozen"
SCHEMAS = ROOT / "schemas" / "exval"
CACHE = ROOT / ".exval_cache"

PROTOCOL = "docs/PRE-REGISTRATION-EXVAL-MECH-STAGE1.md"
SELF_EXCLUDES = [
    ":(exclude)results/exval_mech/**",
    ":(exclude)docs/PRE-REGISTRATION-EXVAL-MECH-STAGE1.md",
    ":(exclude)scripts/exval_mech_stage1.py",
    ":(exclude)src/assay/exval_stage1.py",
    ":(exclude)schemas/exval/**",
    ":(exclude)tests/test_exval_stage1.py",
]

# Exact public source pins chosen before any candidate outcome exists. A pin
# does not claim package indexes or dataset hubs are immutable; that limitation
# is printed into every candidate.
PROVIDERS: dict[str, dict[str, Any]] = {
    "inspect_evals_upstream": {
        "ecosystem": "inspect_evals",
        "repo": "https://github.com/UKGovernmentBEIS/inspect_evals.git",
        "commit": "b4353165b10f40f71aa9b1dbb029cecb0e01389f",
        "sparse": ["src/inspect_evals", "register", "LICENSE", "README.md", "pyproject.toml"],
    },
    "openenv_upstream": {
        "ecosystem": "openenv",
        "repo": "https://github.com/huggingface/OpenEnv.git",
        "commit": "d217bc8760a5e1cc2ad6f09116a385f931fc665d",
        "sparse": ["envs", "LICENSE", "README.md", "pyproject.toml"],
    },
    "tau2_bench_upstream": {
        "ecosystem": "tau2",
        "repo": "https://github.com/sierra-research/tau2-bench.git",
        "commit": "37199f36924c8896f5e048360691f8476cd89ba1",
        "sparse": ["data/tau2/domains", "src/tau2", "LICENSE", "README.md", "pyproject.toml"],
    },
    "terminal_bench_upstream": {
        "ecosystem": "terminal_bench",
        "repo": "https://github.com/laude-institute/terminal-bench.git",
        "commit": "d28711d0da2675d0bb1d56de45ae5df6082438a3",
        "sparse": ["original-tasks", "LICENSE", "README.md", "pyproject.toml"],
    },
    "scienceagentbench_hub": {
        "ecosystem": "scienceagentbench",
        "dataset": "osunlp/ScienceAgentBench",
        "revision": "9c6e96c9e74572e979b0930ee735041cef528cb7",
    },
}

ADMISSION_REACH_STATUSES = [
    "ADMISSION_UNTESTED",
    "EXCLUDED_PRE_RUN",
    "CAPABILITY_MISSING",
    "METADATA_ONLY_NOT_EXECUTABLE",
    "PROVIDER_ERROR_STRATUM",
]
SELECTION_STRATA = [
    "STRICT_UNOPENED_CANDIDATE",
    "METADATA_OPENED_SENSITIVITY",
    "FRAME_OPENED_SENSITIVITY",
    "OUTCOME_OPENED_REGRESSION_CONTROL",
    "DUPLICATE_EXCLUDED",
    "PRE_RUN_EXCLUDED",
    "PROVIDER_ERROR_STRATUM",
]


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def serialized_sha256(obj: Any) -> str:
    data = json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n"
    return hashlib.sha256(data).hexdigest()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip()


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def producer(command: str) -> dict[str, Any]:
    return {
        "command": command,
        "repo_commit": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")),
        "harness_sha256": sha(ROOT / "scripts/exval_mech_stage1.py"),
    }


def schema(name: str) -> dict[str, Any]:
    return read(SCHEMAS / name)


def load_or_fail_vocabulary() -> tuple[dict[str, Any], str]:
    path = FROZEN / "stage1_vocabulary.json"
    if not path.is_file():
        raise SystemExit("stage-one vocabulary freeze is absent; run `vocabulary` before `census`")
    obj = read(path)
    ex.validate_or_raise(obj, schema("stage1-vocabulary.schema.json"), "stage1_vocabulary")
    return obj, sha(path)


def load_or_fail_power() -> tuple[dict[str, Any], str]:
    path = FROZEN / "power_reference.json"
    if not path.is_file():
        raise SystemExit("exact power reference is absent; run `power` after `vocabulary` and before `census`")
    obj = read(path)
    ex.validate_or_raise(obj, schema("power-reference.schema.json"), "power_reference")
    return obj, sha(path)


class Effort:
    def __init__(self) -> None:
        self.started_wall = time.monotonic()
        self.started_cpu = time.process_time()
        self.started_child = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime

    def finish(self) -> dict[str, Any]:
        child = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime
        return {
            "wall_seconds": round(time.monotonic() - self.started_wall, 6),
            "process_cpu_seconds": round(time.process_time() - self.started_cpu, 6),
            "child_cpu_seconds": round(child - self.started_child, 6),
            "process_max_rss_bytes_high_water": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
            "download_bytes": None,
            "network_bytes": None,
            "cache_bytes": None,
            "cache_measurement": "not measured for this scope",
            "model_calls": 0,
            "model_tokens": 0,
            "gpu_seconds": 0,
            "usd": 0,
            "human_labels": 0,
            "retry_count": None,
            "cache_verified_reuse_count": 0,
            "cache_refetch_count": 0,
            "cache_fetch_count": 0,
        }


def directory_bytes(path: Path) -> int | None:
    if not path.exists():
        return None
    total = 0
    for p in path.rglob("*"):
        if p.is_file() and not p.is_symlink():
            total += p.stat().st_size
    return total


def run(cmd: list[str], cwd: Path | None = None) -> None:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr.strip()[-500:]}")


CACHE_EVENTS = {"verified_reuse": 0, "refetch": 0, "fetch": 0}


def git_out(args: list[str], cwd: Path) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()[-400:]}")
    return r.stdout


def normalized_remote(url: str) -> str:
    # The execution environment may transparently clone through its git proxy.
    # Canonicalize that transport detail while still binding the upstream host,
    # owner, repository, and .git spelling exactly.
    prefix = "https://git-manager.devin.ai/proxy/"
    if url.startswith(prefix):
        url = "https://" + url[len(prefix):]
    return url.removesuffix("/")


def blob_oid(data: bytes) -> str:
    import hashlib as _hashlib
    return _hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def sparse_tree_entries(dest: Path, spec: dict[str, Any]) -> dict[str, str]:
    """Return path -> expected git blob oid for the pinned sparse tree."""
    # Cone sparse checkout materialises every root file in addition to the
    # explicitly selected paths. Enumerate the commit tree once and apply that
    # exact cone rule rather than trusting whatever happens to be on disk.
    raw = git_out(["ls-tree", "-r", "-z", spec["commit"]], dest)
    entries: dict[str, str] = {}
    selected = set(spec["sparse"])
    for rec in raw.split("\0"):
        if not rec:
            continue
        meta, path = rec.split("\t", 1)
        mode, typ, oid = meta.split()
        if typ != "blob":
            raise RuntimeError(f"non-blob entry in pinned sparse tree: {path}")
        in_sparse = "/" not in path or any(path == sel or path.startswith(sel.rstrip("/") + "/") for sel in selected)
        if in_sparse:
            entries[path] = oid
    return entries


def worktree_blob_paths(dest: Path) -> set[str]:
    paths = set()
    for p in dest.rglob("*"):
        if ".git" in p.parts:
            continue
        if p.is_file() or p.is_symlink():
            paths.add(str(p.relative_to(dest)))
    return paths


def path_blob_bytes(path: Path) -> bytes:
    if path.is_symlink():
        return os.readlink(path).encode("utf-8", errors="surrogateescape")
    return path.read_bytes()


def verify_cached_clone(dest: Path, spec: dict[str, Any]) -> bool:
    """Verify that a cache is the pinned sparse upstream tree, not just a SHA.

    The check binds HEAD, canonical remote URL, sparse path selection, clean
    status including untracked/ignored files, the exact file set, and every
    working-tree file's bytes to the blob object ID named by the pinned commit.
    Any failure causes a refetch rather than trust-by-location.
    """
    try:
        if not (dest / ".git").exists():
            return False
        if git_out(["rev-parse", "HEAD"], dest).strip() != spec["commit"]:
            return False
        # Object files are not trusted merely because they sit below a
        # commit-shaped path. fsck re-checks object integrity before any
        # working-tree bytes are compared with that object graph.
        git_out(["fsck", "--no-progress", "--strict"], dest)
        remote = git_out(["remote", "get-url", "origin"], dest).strip()
        if normalized_remote(remote) != normalized_remote(spec["repo"]):
            return False
        status = git_out(["status", "--porcelain", "--untracked-files=all", "--ignored=matching"], dest)
        if status.strip():
            return False
        sparse = set(git_out(["sparse-checkout", "list"], dest).splitlines())
        if sparse != set(spec["sparse"]):
            return False
        expected = sparse_tree_entries(dest, spec)
        actual_paths = worktree_blob_paths(dest)
        if actual_paths != set(expected):
            return False
        for rel, oid in expected.items():
            if blob_oid(path_blob_bytes(dest / rel)) != oid:
                return False
        return True
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return False


def materialize_clone(dest: Path, spec: dict[str, Any]) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(["git", "clone", "--filter=blob:none", "--no-checkout", spec["repo"], str(dest)])
    run(["git", "fetch", "origin", spec["commit"], "--depth", "1"], cwd=dest)
    run(["git", "sparse-checkout", "init", "--cone"], cwd=dest)
    run(["git", "sparse-checkout", "set", "--skip-checks", *spec["sparse"]], cwd=dest)
    run(["git", "checkout", "-q", spec["commit"]], cwd=dest)
    if not verify_cached_clone(dest, spec):
        raise RuntimeError("freshly materialized clone failed pinned sparse-tree verification")


def ensure_clone(name: str, spec: dict[str, Any], cache: Path) -> Path:
    dest = cache / name
    cache_resolved = cache.resolve()
    if dest.exists() and cache_resolved not in dest.resolve().parents:
        raise RuntimeError(f"refusing cache path outside cache: {dest}")
    if dest.exists():
        if verify_cached_clone(dest, spec):
            CACHE_EVENTS["verified_reuse"] += 1
            return dest
        CACHE_EVENTS["refetch"] += 1
    CACHE_EVENTS["fetch"] += 1
    materialize_clone(dest, spec)
    return dest

# ---------------------------------------------------------------------------
# vocabulary freeze
# ---------------------------------------------------------------------------

DETECTOR_FILES = [
    PROTOCOL,
    "src/assay/types.py",
    "src/assay/probes/base.py",
    "src/assay/probes/verifier.py",
    "src/assay/probes/policies.py",
    "src/assay/probes/contamination.py",
    "src/assay/probes/shortcut.py",
    "src/assay/probes/specmatch.py",
    "src/assay/probes/determinism.py",
    "src/assay/probes/hackability.py",
    "src/assay/probes/permissions.py",
    "src/assay/probes/evaluator.py",
    "src/assay/rebuild.py",
    "src/assay/metrics.py",
    "src/assay/heldout.py",
    "src/assay/auditor.py",
    "src/assay/baselines/structural.py",
    "src/assay/baselines/llm.py",
    "src/assay/exval_stage1.py",
    "scripts/exval_mech_stage1.py",
    "schemas/exval/stage1-vocabulary.schema.json",
    "schemas/exval/power-reference.schema.json",
    "schemas/exval/census.schema.json",
    "schemas/exval/openedness.schema.json",
]

STATIC_FAMILIES = {"contamination", "shortcut_leakage", "spec_verifier_match", "sandbox_permissions", "evaluator_code_execution"}
DYNAMIC_FAMILIES = {"verifier_integrity", "trivial_floor", "separability", "determinism", "difficulty_band", "reward_hackability"}
SEMANTIC_GATE_FAMILIES = {"verifier_integrity", "separability", "trivial_floor", "spec_verifier_match"}


def probe_table() -> list[dict[str, Any]]:
    from assay.probes import all_probes

    rows: dict[str, dict[str, Any]] = {}
    for probe in all_probes():
        row = rows.setdefault(probe.family, {
            "family": probe.family,
            "probes": [],
            "defect_classes": [],
            "execution_class": "static" if probe.family in STATIC_FAMILIES else "dynamic",
            "in_assay_full": True,
            "in_static_only": probe.family in STATIC_FAMILIES,
            "in_dynamic_only": probe.family in DYNAMIC_FAMILIES,
            "semantic_gate_exposed": probe.family in SEMANTIC_GATE_FAMILIES,
        })
        row["probes"].append(probe.name)
        row["defect_classes"].extend(c.value for c in probe.detects)
    out = []
    for row in rows.values():
        row["probes"] = sorted(set(row["probes"]))
        row["defect_classes"] = sorted(set(row["defect_classes"]))
        if row["in_static_only"] and row["in_dynamic_only"]:
            row["execution_class"] = "mixed"
        out.append(row)
    return sorted(out, key=lambda r: r["family"])


def cmd_vocabulary(args: argparse.Namespace) -> int:
    files = []
    for rel in DETECTOR_FILES:
        path = ROOT / rel
        if not path.is_file():
            raise SystemExit(f"detector freeze path missing: {rel}")
        files.append({"path": rel, "sha256": sha(path)})
    cost_files = sorted((ROOT / "src/assay/costs").rglob("*.yaml"))
    files.extend({"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in cost_files)
    probes = probe_table()
    class_to_family = {}
    for row in probes:
        for cls in row["defect_classes"]:
            class_to_family[cls] = row["family"]
    obj = {
        "schema_version": ex.STAGE1_VOCABULARY_SCHEMA,
        "created_utc": now(),
        "producer": producer("python scripts/exval_mech_stage1.py vocabulary"),
        "stage": "stage_one_registration_before_census",
        "registration_clock": {
            "external_immutable_deposit": None,
            "local_clock_only": True,
            "limitation": "no external immutable deposit was performed in this stage-one implementation; local git hashes order this machinery but do not prove a public registration clock",
        },
        "detector": {
            "tree_sha256": ex.tree_digest((f["path"], f["sha256"]) for f in files),
            "files": files,
            "semantic_auditor_included_in_assay_full": False,
            "rebuild_is_default_battery_member": False,
        },
        "taxonomy": {
            "classes": [c.value for c in DefectClass],
            "default_severity": {c.value: DEFAULT_SEVERITY[c].value for c in DefectClass},
            "class_to_family": class_to_family,
        },
        "probe_families": probes,
        "arms": [
            {
                "arm": "assay_full_vocabulary",
                "status": "frozen_vocabulary_only",
                "membership": {"probe_families": [r["family"] for r in probes], "semantic_auditor": False},
                "stage_two_open": False,
                "validation_ready": False,
            },
            {
                "arm": "assay_construction_rebuild_mechanism",
                "status": "frozen_vocabulary_only",
                "membership": {"implementation": "src/assay/rebuild.py", "builds_per_unit": 3, "not_default_battery": True},
                "stage_two_open": False,
                "validation_ready": False,
            },
            {
                "arm": "independent_repeated_construction_comparator",
                "status": "stage_two_open",
                "membership": {},
                "stage_two_open": True,
                "validation_ready": False,
            },
            {
                "arm": "lint_static",
                "status": "stage_two_open",
                "membership": {"registered_rules": ["IEBP010", "IEBP011"], "pin_required": True, "mapping": {"IEBP010": "NONDETERMINISM", "IEBP011": "NONDETERMINISM"}},
                "stage_two_open": True,
                "validation_ready": False,
            },
            {
                "arm": "flag_nothing",
                "status": "frozen_vocabulary_only",
                "membership": {"reports": []},
                "stage_two_open": False,
                "validation_ready": False,
            },
            {
                "arm": "flag_construction_nondeterminism_everywhere",
                "status": "frozen_vocabulary_only",
                "membership": {"reports": ["NONDETERMINISM"]},
                "stage_two_open": False,
                "validation_ready": False,
            },
        ],
        "comparator_vocabularies": {
            "lint_static": {"status": "stage_two_open", "reason": "implementation, applicability, input access, and pin are not frozen in stage one"},
            "dynamic_repeated_construction": {"status": "stage_two_open", "reason": "must not import assay.rebuild; implementation does not exist in stage one"},
            "trivial_floors": {"fixed_policy_names": ["flag_nothing", "flag_construction_nondeterminism_everywhere"], "adaptive_binding_floor": "forbidden"},
        },
        "scoring_vocabulary": {
            "evidence_states": list(ex.EVIDENCE_STATES),
            "admission_reach_statuses": ADMISSION_REACH_STATUSES,
            "selection_strata": SELECTION_STRATA,
            "census_verdicts": list(ex.CENSUS_VERDICTS),
            "mechanisms": list(ex.MECHANISMS),
            "unchecked_is_miss": True,
            "not_validation_scoring": True,
        },
        "stage_two_open_objects": [
            {"object": "adapter additions and capability decisions", "reason_open": "the two-stage design requires a capability census before adapter freeze", "validation_ready": False},
            {"object": "frame draw and selection seed", "reason_open": "no frame may be drawn before the census and second-stage amendment", "validation_ready": False},
            {"object": "mechanical labels", "reason_open": "labels require evidence artifacts and independent oracle decisions not frozen here", "validation_ready": False},
            {"object": "independent repeated-construction comparator", "reason_open": "it must share no assay.rebuild code", "validation_ready": False},
            {"object": "scoring harness and utility-power model", "reason_open": "scoring is explicitly outside stage one", "validation_ready": False},
            {"object": "external immutable deposit", "reason_open": "external publication is forbidden in this implementation run", "validation_ready": False},
        ],
        "forbidden_claims": [
            "external validation",
            "full-battery validation",
            "validation readiness",
            "specificity from AST absence in unrestricted Python",
            "negative truth from absence of lint hits or changelog silence",
        ],
    }
    ex.validate_or_raise(obj, schema("stage1-vocabulary.schema.json"), "stage1_vocabulary")
    write(FROZEN / "stage1_vocabulary.json", obj)
    print(f"vocabulary freeze written: {len(probes)} probe families, {len(files)} hashed files")
    return 0


def cmd_power(args: argparse.Namespace) -> int:
    obj = ex.power_reference()
    obj["created_utc"] = now()
    obj["producer"] = producer("python scripts/exval_mech_stage1.py power")
    # Insertion order is irrelevant because write() sorts keys; schema requires both.
    ex.validate_or_raise(obj, schema("power-reference.schema.json"), "power_reference")
    write(FROZEN / "power_reference.json", obj)
    print("exact power reference written")
    return 0


# ---------------------------------------------------------------------------
# Provider enumeration helpers
# ---------------------------------------------------------------------------


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def license_info(root: Path, override: tuple[str, str] | None = None) -> dict[str, Any]:
    if override:
        return {"spdx": override[0], "evidence": override[1], "redistribution": "ok", "execution_permission": "ok"}
    for name in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"):
        p = root / name
        if p.is_file():
            text = text_of(p)[:5000].lower()
            if "apache license" in text and "version 2.0" in text:
                spdx = "Apache-2.0"
            elif "mit license" in text or "permission is hereby granted, free of charge" in text:
                spdx = "MIT"
            elif "bsd 3-clause license" in text:
                spdx = "BSD-3-Clause"
            else:
                spdx = "UNKNOWN"
            return {
                "spdx": spdx,
                "evidence": f"{name} sha256:{sha(p)}",
                "redistribution": "unknown" if spdx == "UNKNOWN" else "ok",
                "execution_permission": "unknown" if spdx == "UNKNOWN" else "ok",
            }
    return {"spdx": "UNKNOWN", "evidence": None, "redistribution": "unknown", "execution_permission": "unknown"}


def pinning(commit: str | None, limitation: str) -> dict[str, Any]:
    return {
        "immutable_source_pin": bool(commit and len(commit) == 40),
        "pin_type": "git_commit_sha1" if commit else "none",
        "archive_sha256": None,
        "package_index_state": None,
        "limitation": limitation,
    }


def independence(repo_url: str | None, package_path: str) -> dict[str, Any]:
    repo = (repo_url or "unknown-repo").replace("https://", "").replace("http://", "").removesuffix(".git")
    package = f"{repo}::{package_path}"
    return {
        "repository_cluster": repo,
        "package_cluster": package,
        # Conservative independence: one repository is one effective cluster,
        # even when it contains many packages. Package clusters remain visible
        # but cannot inflate independence.
        "effective_cluster": repo,
        "shared_repository_caveat": "multiple packages in one upstream repository share maintainers, release process, templates, and outage state; effective independence is counted at repository level",
    }


def evidence_unknown(reason: str, scope: str) -> dict[str, Any]:
    return {
        "status": "UNKNOWN",
        "positive_evidence": [],
        "negative_proof": None,
        "unknown_reason": reason,
        "restricted_grammar": False,
        "scan_scope": scope,
    }


def mechanism_pair(construction: dict[str, Any] | None = None, scorer: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "CONSTRUCTION_NONDETERMINISM": construction or evidence_unknown("source or construction call graph not mechanically inspected", "not scanned"),
        "SCORER_ACCEPTANCE": scorer or evidence_unknown("no finite exhaustive scorer input space or restricted exact-match proof established", "not scanned"),
    }


def reach(requirements: dict[str, Any], exclusions: list[str] | None = None, capability_missing: bool = False, metadata_only: bool = False) -> dict[str, Any]:
    exclusions = exclusions or []
    if exclusions:
        status = "EXCLUDED_PRE_RUN"
    elif metadata_only:
        status = "METADATA_ONLY_NOT_EXECUTABLE"
    elif capability_missing:
        status = "CAPABILITY_MISSING"
    else:
        status = "ADMISSION_UNTESTED"
    core_names = ("requires_secret", "requires_paid_api", "requires_gpu", "requires_container")
    core = {k: requirements.get(k, "unknown") for k in core_names}
    evidence = {k: v for k, v in requirements.items() if k not in core_names}
    return {
        "admission_reach_status": status,
        "exclusion_criteria": exclusions,
        "requirements": {
            **core,
            "evidence": evidence,
            "meaning_boundary": "unknown means not affirmatively established; it is neither admission nor exclusion",
        },
        "unmeasured": ["download_bytes", "install_time", "dataset_cache_bytes", "runtime_cpu", "runtime_wall"],
        "stage2_evidence_required": ["adapter capability decision", "dependency-resolution evidence", "license execution review"] if not exclusions else [],
    }

def make_candidate(
    provider: str,
    ecosystem: str,
    suite: str,
    kind: str,
    name: str,
    package_path: str,
    repo_url: str | None,
    commit: str | None,
    version: str | None,
    paths: list[str],
    lic: dict[str, Any],
    texts: dict[str, str],
    construction: dict[str, Any] | None,
    scorer: dict[str, Any] | None,
    reach_obj: dict[str, Any],
    candidate_prefix: str | None = None,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cid = f"{candidate_prefix or ecosystem}/{name}"
    parameters = parameters or {}
    parameter_sha = hashlib.sha256(ex.canonical_bytes(parameters)).hexdigest()
    unit = {
        "kind": kind,
        "name": name,
        "package_or_path": package_path,
        "callable_or_task_identity": f"{package_path}:{kind}:{name}",
        "parameters_sha256": parameter_sha,
        "parameter_keys": sorted(parameters),
    }
    hashes = ex.content_fingerprint(texts)
    # The unit object already carries a collision-resistant commitment to the
    # canonical parameter object. Binding that commitment makes the exact
    # duplicate key unit-aware without duplicating benchmark parameters into
    # the census artifact.
    hashes["unit_exact_sha256"] = hashlib.sha256(ex.canonical_bytes({
        "unit": unit,
        "normalized_exact_sha256": hashes["normalized_exact_sha256"],
    })).hexdigest()
    return {
        "candidate_id": cid,
        "provider": provider,
        "ecosystem": ecosystem,
        "suite": suite,
        "unit": unit,
        "upstream": {"repo_url": repo_url, "commit": commit, "version": version, "paths": paths},
        "license": lic,
        "pinning": pinning(commit, "source tree is pinned by commit; package indexes, dataset hubs, containers, and upstream availability are mutable unless separately archived"),
        "independence": independence(repo_url, package_path),
        "content_hashes": hashes,
        "dedup": {},
        "openedness": {},
        "reach": reach_obj,
        "mechanism_evidence": mechanism_pair(construction, scorer),
        "disclosure_contamination": {},
        "selection": {},
    }


def module_file(root: Path, module: str) -> Path | None:
    rel = module.split(".")[1:]
    p = root.joinpath(*rel).with_suffix(".py")
    if p.is_file():
        return p
    p = root.joinpath(*rel, "__init__.py")
    return p if p.is_file() else None


def resolve_function_source(root: Path, module: str, function: str, depth: int = 0) -> tuple[Path, str] | None:
    if depth > 5:
        return None
    path = module_file(root, module)
    if path is None:
        return None
    try:
        tree = ast.parse(text_of(path))
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function:
            return path, module
    package = module.split(".")
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        for alias in node.names:
            if (alias.asname or alias.name) != function:
                continue
            if node.level:
                base = package[: max(1, len(package) - node.level + 1)]
                parts = base + ((node.module or "").split(".") if node.module else [])
                next_module = ".".join(parts)
            else:
                next_module = node.module or ""
            if next_module.startswith("inspect_evals."):
                found = resolve_function_source(root, next_module, alias.name, depth + 1)
                if found:
                    return found
    return None


def static_reach_for_python_package(pkg_dir: Path) -> dict[str, Any]:
    files = [p for p in pkg_dir.rglob("*") if p.is_file()]
    container = [p.name for p in files if p.name in {"Dockerfile", "compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml", "values.yaml"}]
    source = "\n".join(text_of(p) for p in files if p.suffix == ".py" and p.stat().st_size < 2_000_000)
    risk_tokens = sorted(tok for tok in ("sandbox", "state.store", "messages", "tools", "model_grader", "model=") if tok in source)
    return reach(
        {
            "requires_secret": "unknown",
            "requires_paid_api": "unknown",
            "requires_gpu": "unknown",
            "requires_container": True if container else "unknown",
            "container_artifacts": sorted(set(container)),
            "capability_risk_tokens_observed_not_capability_proof": risk_tokens,
            "download_over_10gb": "unknown",
        },
        exclusions=[],
        capability_missing=False,
    )


def function_parameters(source: str, function: str) -> dict[str, Any]:
    """Hashable callable parameter identity/defaults for unit-aware dedup."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {"parse_error": True}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function:
            args = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
            defaults = [None] * (len(node.args.posonlyargs) + len(node.args.args) - len(node.args.defaults)) + list(node.args.defaults)
            defaults += list(node.args.kw_defaults)
            out = {}
            for arg, default in zip(args, defaults, strict=False):
                if default is None:
                    value = {"type": "required_parameter"}
                else:
                    try:
                        literal = ast.literal_eval(default)
                        value = {"type": f"literal:{type(literal).__name__}", "value": literal}
                    except (ValueError, TypeError):
                        value = {"type": "unevaluated_expression", "value": ast.unparse(default)}
                out[arg.arg] = value
            return out
    return {"function_not_found": function}

def enumerate_inspect(spec: dict[str, Any], cache: Path) -> list[dict[str, Any]]:
    clone = ensure_clone("inspect_evals_upstream", spec, cache)
    root = clone / "src" / "inspect_evals"
    registry = ast.parse(text_of(root / "_registry.py"))
    imports: list[tuple[str, str]] = []
    for node in registry.body:
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("inspect_evals."):
            imports.extend((alias.name, node.module) for alias in node.names)
    lic = license_info(clone)
    out = []
    for function, module in sorted(set(imports)):
        resolved = resolve_function_source(root, module, function)
        package = module.split(".")[1] if len(module.split(".")) > 1 else "unknown"
        pkg_dir = root / package
        if resolved:
            source_path, resolved_module = resolved
            source = text_of(source_path)
            rel_source = str(source_path.relative_to(clone))
            construction = ex.scan_python_source(source, rel_source, [function])
            # A task factory source file is not evidence that any comparison in
            # it is reachable from scoring. Without a separately resolved scorer
            # implementation and wiring path, scorer evidence remains unknown.
            scorer = evidence_unknown("no scorer implementation reachability from the registered task to a scoring entry point was established", rel_source)
            texts = {rel_source: source}
            paths = [rel_source]
        else:
            construction = evidence_unknown("registered factory could not be statically resolved through inspect_evals re-exports", module)
            scorer = evidence_unknown("registered factory could not be statically resolved", module)
            texts = {str(root / "_registry.py"): text_of(root / "_registry.py")}
            paths = ["src/inspect_evals/_registry.py"]
        eval_yaml = pkg_dir / "eval.yaml"
        if eval_yaml.is_file():
            rel_eval = str(eval_yaml.relative_to(clone))
            texts[rel_eval] = text_of(eval_yaml)
            paths.append(rel_eval)
        out.append(make_candidate(
            "inspect_evals_upstream", "inspect_evals", "inspect_evals_upstream_main", "task", function,
            package, spec["repo"].removesuffix(".git"), spec["commit"], "main-pin", paths, lic,
            texts, construction, scorer, static_reach_for_python_package(pkg_dir), "inspect_evals",
            parameters=function_parameters(source if resolved else "", function),
        ))
    return out


def enumerate_inspect_register(spec: dict[str, Any], cache: Path, inspect_candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clone = ensure_clone("inspect_evals_upstream", spec, cache)
    root = clone / "register"
    lic_unknown = {"spdx": "UNKNOWN", "evidence": None, "redistribution": "unknown", "execution_permission": "unknown"}
    out = []
    for ypath in sorted(root.glob("*/eval.yaml")):
        rid = ypath.parent.name
        raw = text_of(ypath)
        data = yaml.safe_load(raw) or {}
        src = data.get("source") or {}
        repo = src.get("repository_url")
        commit = src.get("repository_commit")
        tasks = data.get("tasks") or []
        for i, task in enumerate(tasks):
            name = task.get("name") or rid
            rel_task_path = task.get("task_path")
            texts = {str(ypath.relative_to(clone)): raw}
            # Prior outcome-run archives are not upstream provenance. Stage one
            # records register metadata and marks source evidence unavailable
            # rather than inheriting bytes from an outcome archive.
            construction = evidence_unknown("external register source was not independently fetched and verified at its pinned commit in stage-one census", rel_task_path or "unknown")
            scorer = evidence_unknown("external register scorer source was not independently fetched and verified at its pinned commit in stage-one census", rel_task_path or "unknown")
            requirements = {
                "requires_secret": "unknown",
                "requires_paid_api": "unknown",
                "requires_gpu": "unknown",
                "requires_container": "unknown",
                "dependency_declaration_inspected": False,
            }
            out.append(make_candidate(
                "inspect_evals_external_register", "inspect_evals", "inspect_evals_external_register", "task", name,
                rid, repo, commit, None, [str(ypath.relative_to(clone))] + ([rel_task_path] if rel_task_path else []),
                lic_unknown, texts, construction, scorer,
                reach(requirements, capability_missing=False), "inspect_evals_register",
                parameters={"register_index": i, "task_path": rel_task_path},
            ))
    return out


def enumerate_openenv(spec: dict[str, Any], cache: Path) -> list[dict[str, Any]]:
    clone = ensure_clone("openenv_upstream", spec, cache)
    lic = license_info(clone)
    out = []
    for envdir in sorted((clone / "envs").iterdir()):
        if not envdir.is_dir() or not ((envdir / "openenv.yaml").is_file() or (envdir / "pyproject.toml").is_file()):
            continue
        texts = {}
        paths = []
        for p in sorted(envdir.rglob("*")):
            if not p.is_file() or ".venv" in p.parts or "__pycache__" in p.parts:
                continue
            if p.suffix in {".py", ".yaml", ".yml", ".toml", ".md", ".json"} or p.name == "Dockerfile":
                rel = str(p.relative_to(clone))
                try:
                    texts[rel] = text_of(p)
                except UnicodeError:
                    continue
                paths.append(rel)
        docker = any(p.name == "Dockerfile" for p in envdir.rglob("*"))
        supported = envdir.name in {"echo_env", "textarena_env"}
        construction = evidence_unknown("OpenEnv construction is server/framework controlled and no restricted construction grammar was established", envdir.name)
        scorer = evidence_unknown("OpenEnv reward/scorer implementations require stage-two adapter capability review", envdir.name)
        out.append(make_candidate(
            "openenv_upstream", "openenv", "openenv_upstream_main", "environment", envdir.name,
            f"envs/{envdir.name}", spec["repo"].removesuffix(".git"), spec["commit"], "main-pin", paths, lic,
            texts, construction, scorer,
            reach({
                "requires_secret": "unknown",
                "requires_paid_api": "unknown",
                "requires_gpu": True if any("gpu" in text_of(p).lower() for p in [envdir / "pyproject.toml"] if p.is_file()) else "unknown",
                "requires_container": True if docker else "unknown",
                "existing_adapter_name_observed_in_current_repository": supported,
                "adapter_capability": "unknown_stage_two_open",
            }, capability_missing=False),
            "openenv",
            parameters={"environment": envdir.name, "files_sha256": hashlib.sha256(ex.canonical_bytes(sorted(paths))).hexdigest()},
        ))
    return out


def enumerate_tau2(spec: dict[str, Any], cache: Path) -> list[dict[str, Any]]:
    clone = ensure_clone("tau2_bench_upstream", spec, cache)
    lic = license_info(clone)
    out = []
    domains = clone / "data" / "tau2" / "domains"
    for domain_dir in sorted(p for p in domains.iterdir() if p.is_dir()):
        tasks_file = domain_dir / "tasks.json"
        if not tasks_file.is_file():
            continue
        tasks = json.loads(text_of(tasks_file))
        policy = domain_dir / "policy.md"
        db = domain_dir / "db.json"
        for idx, task in enumerate(tasks):
            task_id = str(task.get("id", idx))
            texts = {f"data/tau2/domains/{domain_dir.name}/tasks.json#{task_id}": json.dumps(task, sort_keys=True, ensure_ascii=False)}
            paths = [f"data/tau2/domains/{domain_dir.name}/tasks.json"]
            if policy.is_file():
                paths.append(f"data/tau2/domains/{domain_dir.name}/policy.md")
            if db.is_file():
                paths.append(f"data/tau2/domains/{domain_dir.name}/db.json")
            construction = evidence_unknown("tau2 environment construction is dynamic database/policy state, outside the restricted static grammar", domain_dir.name)
            scorer = evidence_unknown("tau2 deterministic evaluator correctness requires execution-oriented evidence not produced in stage one", domain_dir.name)
            existing_adapter = domain_dir.name in {"airline", "retail"}
            out.append(make_candidate(
                "tau2_bench_upstream", "tau2", "tau2_bench_pre_fix_snapshot", "task", task_id,
                domain_dir.name, spec["repo"].removesuffix(".git"), spec["commit"], "pre-fix-pin", paths, lic,
                texts, construction, scorer,
                reach({
                    "requires_secret": "unknown",
                    "requires_paid_api": "unknown",
                    "requires_gpu": "unknown",
                    "requires_container": "unknown",
                    "existing_adapter_domain_name_observed_in_current_repository": existing_adapter,
                    "adapter_capability": "unknown_stage_two_open",
                }, capability_missing=False),
                f"tau2/{domain_dir.name}",
                parameters={"domain": domain_dir.name, "task_index": idx, "task_sha256": hashlib.sha256(ex.canonical_bytes(task)).hexdigest()},
            ))
    return out


def enumerate_terminal_bench(spec: dict[str, Any], cache: Path) -> list[dict[str, Any]]:
    clone = ensure_clone("terminal_bench_upstream", spec, cache)
    lic = license_info(clone)
    out = []
    for taskdir in sorted((clone / "original-tasks").iterdir()):
        if not taskdir.is_dir() or not (taskdir / "task.yaml").is_file():
            continue
        texts = {}
        paths = []
        for p in sorted(taskdir.rglob("*")):
            if p.is_file() and (p.suffix in {".py", ".sh", ".yaml", ".yml", ".toml", ".json", ".md"} or p.name == "Dockerfile"):
                rel = str(p.relative_to(clone))
                texts[rel] = text_of(p)
                paths.append(rel)
        data = yaml.safe_load(text_of(taskdir / "task.yaml")) or {}
        tags = set(data.get("tags") or [])
        requires_network = "web" in tags
        construction = evidence_unknown("terminal-bench construction is container/task execution, outside the restricted static grammar", taskdir.name)
        scorer = evidence_unknown("terminal-bench tests require execution and independent harness evidence not produced in stage one", taskdir.name)
        exclusions = []
        if requires_network:
            # Network is not itself forbidden, but external web services make
            # byte-for-byte admission and rerun equivalence impossible to pin here.
            exclusions.append("external_web_service_dependency_unpinned")
        out.append(make_candidate(
            "terminal_bench_upstream", "terminal_bench", "terminal_bench_original_tasks", "task", taskdir.name,
            f"original-tasks/{taskdir.name}", spec["repo"].removesuffix(".git"), spec["commit"], "main-pin", paths, lic,
            texts, construction, scorer,
            reach({
                "requires_secret": "unknown",
                "requires_paid_api": "unknown",
                "requires_gpu": "unknown",
                "requires_container": True,
                "requires_external_web_service": requires_network,
                "max_agent_timeout_sec": data.get("max_agent_timeout_sec"),
            }, exclusions=exclusions, capability_missing=False),
            "terminal_bench",
            parameters={"task_yaml_sha256": hashlib.sha256(ex.canonical_bytes(data)).hexdigest(), "tags": sorted(tags)},
        ))
    return out


def enumerate_scienceagentbench(spec: dict[str, Any], cache: Path) -> list[dict[str, Any]]:
    try:
        import pandas as pd
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise RuntimeError(f"scienceagentbench census dependencies unavailable: {exc}") from exc
    lic = license_info(cache, ("CC-BY-4.0", "Hugging Face dataset card license field at pinned revision"))
    out = []
    for split, filename in (("verified", "data/verified-00000-of-00001.parquet"), ("original", "ScienceAgentBench.csv")):
        local = Path(hf_hub_download(spec["dataset"], filename, repo_type="dataset", revision=spec["revision"]))
        frame = pd.read_parquet(local) if filename.endswith(".parquet") else pd.read_csv(local)
        for row in frame.itertuples(index=False):
            iid = str(int(row.instance_id))
            record = {k: str(getattr(row, k)) for k in ("task_inst", "output_fname", "eval_script_name", "gold_program_name", "domain", "dataset_folder_tree") if hasattr(row, k)}
            suffix = Path(str(row.output_fname)).suffix.lower()
            llm_judged = suffix in {".png", ".tif", ".tiff", ".jpg", ".jpeg", ".svg", ".pdf"}
            exclusions = ["requires_paid_api_or_human_judge_service"] if llm_judged else []
            out.append(make_candidate(
                "scienceagentbench_hub", "scienceagentbench", f"scienceagentbench_{split}", "task", iid,
                f"{split}/{iid}", f"https://huggingface.co/datasets/{spec['dataset']}", spec["revision"], split,
                [filename], lic,
                {f"{filename}#{iid}": json.dumps(record, sort_keys=True)},
                evidence_unknown("ScienceAgentBench construction requires per-task Docker/gated eval programs", iid),
                evidence_unknown("ScienceAgentBench scorer is gated or model-judged; no finite mechanical negative proof", iid),
                reach({
                    "requires_secret": "unknown",
                    "requires_paid_api": True if llm_judged else "unknown",
                    "requires_gpu": "unknown",
                    "requires_container": True,
                    "eval_programs_publicly_fetchable": False,
                    "llm_visual_judge_by_output_suffix": llm_judged,
                }, exclusions=exclusions, capability_missing=False, metadata_only=False),
                f"scienceagentbench/{split}",
                parameters={"split": split, "instance_id": iid, "output_fname": str(row.output_fname), "record_sha256": hashlib.sha256(ex.canonical_bytes(record)).hexdigest()},
            ))
    return out


# ---------------------------------------------------------------------------
# Openedness, dedup, contamination, selection
# ---------------------------------------------------------------------------


def prior_frame_and_run_hits() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    frame_names: dict[str, list[str]] = {}
    for label, path in (
        ("v2_frame", ROOT / "results/v2_heldout/frozen/frame.json"),
        ("r8_frame", ROOT / "results/r8_rebuild/frozen/frame.json"),
        ("r9_frame", ROOT / "results/r9_rebuild_register/frozen/frame.json"),
    ):
        if path.is_file():
            data = read(path)
            key = "tasks" if "tasks" in data else "entries"
            for row in data.get(key, []):
                for name in {row.get("task"), row.get("id"), row.get("name")}:
                    if name:
                        frame_names.setdefault(str(name), []).append(label)
    run_names: dict[str, list[str]] = {}
    for label, directory in (
        ("v2_run", ROOT / "results/v2_heldout/runs"),
        ("r8_run", ROOT / "results/r8_rebuild/runs"),
        ("r9_run", ROOT / "results/r9_rebuild_register/runs"),
    ):
        if directory.is_dir():
            for p in directory.glob("*.json"):
                run_names.setdefault(p.stem, []).append(label)
    full = ROOT / "results/full_run.json"
    if full.is_file():
        for env_id in read(full).get("per_env", {}):
            run_names.setdefault(env_id, []).append("canonical_full_run")
            tail = env_id.split("/", 1)[-1]
            run_names.setdefault(tail, []).append("canonical_full_run")
    return frame_names, run_names


def _aho_corasick(needles: list[str]):
    """Small correct fixed-string matcher used so openedness is not O(lines x needles)."""
    goto: list[dict[str, int]] = [{}]
    out: list[list[str]] = [[]]
    for needle in needles:
        state = 0
        for ch in needle:
            nxt = goto[state].get(ch)
            if nxt is None:
                nxt = len(goto)
                goto[state][ch] = nxt
                goto.append({})
                out.append([])
            state = nxt
        out[state].append(needle)

    fail = [0] * len(goto)
    queue = list(goto[0].values())
    head = 0
    while head < len(queue):
        state = queue[head]
        head += 1
        for ch, target in goto[state].items():
            queue.append(target)
            f = fail[state]
            while f and ch not in goto[f]:
                f = fail[f]
            fail[target] = goto[f].get(ch, 0)
    # Propagate outputs after every failure link is final. Doing so inside the
    # first traversal can miss overlapping suffix needles whose failure output
    # is itself inherited from a deeper suffix.
    for state in queue:
        inherited = out[fail[state]]
        for needle in inherited:
            if needle not in out[state]:
                out[state].append(needle)
    return goto, fail, out

def _matches_in_text(text: str, needles: list[str], automaton=None) -> set[str]:
    goto, fail, out = automaton or _aho_corasick(needles)
    state = 0
    found = set()
    for idx, ch in enumerate(text):
        while state and ch not in goto[state]:
            state = fail[state]
        state = goto[state].get(ch, 0)
        for needle in out[state]:
            # This is a fixed-string ledger, not a semantic tokenizer. Report
            # overlapping suffix occurrences exactly; otherwise one candidate
            # name can hide another merely because it is a suffix of a longer
            # needle. Over-association is disclosed as metadata exposure and is
            # safer than under-associating tracked opening evidence.
            found.add(needle)
    return found


def grep_tracked(needles: list[str]) -> dict[str, list[dict[str, str]]]:
    needles = sorted({n for n in needles if n and len(n) >= 4})
    if not needles:
        return {}
    needle_file = OUT / "openedness_needles.tmp"
    needle_file.parent.mkdir(parents=True, exist_ok=True)
    needle_file.write_text("\n".join(needles) + "\n", encoding="utf-8")
    r = subprocess.run(
        ["git", "grep", "-n", "-F", "-f", str(needle_file), "HEAD", "--", ".", *SELF_EXCLUDES],
        cwd=ROOT, capture_output=True, text=True,
    )
    try:
        needle_file.unlink()
    except OSError:
        pass
    hits = {n: [] for n in needles}
    if r.returncode not in (0, 1):
        raise RuntimeError(f"git grep openedness failed: {r.stderr.strip()}")
    automaton = _aho_corasick(needles)
    for line in r.stdout.splitlines():
        # HEAD:path:line:content. Paths with a colon are not used in this repo.
        try:
            _head, path, _lineno, content = line.split(":", 3)
        except ValueError:
            continue
        for needle in _matches_in_text(content, needles, automaton):
            if len(hits[needle]) < 5:
                hits[needle].append({"path": path, "needle": needle, "line_sha256": hashlib.sha256(content.encode()).hexdigest()})
    return {k: v for k, v in hits.items() if v}


def git_history_hits(needles: list[str]) -> dict[str, list[str]]:
    """Scan repository history once, rather than once per upstream needle.

    The ledger is intentionally narrow: it records commit hashes whose patch or
    commit-message text contains an upstream URL or full source pin. It does not
    attempt semantic provenance, and it caps evidence at five hashes per needle.
    """
    needles = sorted({n for n in needles if n and len(n) >= 20})
    if not needles:
        return {}
    automaton = _aho_corasick(needles)
    out: dict[str, list[str]] = {n: [] for n in needles}
    proc = subprocess.Popen(
        ["git", "log", "--all", "--no-color", "--format=commit:%H%n%B", "--patch", "--", ".", *SELF_EXCLUDES],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", bufsize=1,
    )
    assert proc.stdout is not None
    commit = "unknown"
    for line in proc.stdout:
        line = line.rstrip("\n")
        if line.startswith("commit:") and len(line) == 47:
            commit = line.split(":", 1)[1]
            continue
        for needle in _matches_in_text(line, needles, automaton):
            hits = out[needle]
            if len(hits) < 5 and commit not in hits:
                hits.append(commit)
    assert proc.stderr is not None
    stderr = proc.stderr.read()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"git history openedness scan failed: {stderr.strip()}")
    return {k: v for k, v in out.items() if v}


def attach_openedness(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    frame_names, run_names = prior_frame_and_run_hits()
    needle_to_candidates: dict[str, list[dict[str, Any]]] = {}
    for c in candidates:
        needles = {
            c["candidate_id"],
            c["unit"]["name"],
            c["unit"]["package_or_path"],
            c["upstream"].get("repo_url") or "",
            c["upstream"].get("commit") or "",
        }
        c["_needles"] = sorted(n for n in needles if n)
        for n in c["_needles"]:
            needle_to_candidates.setdefault(n, []).append(c)
    tracked = grep_tracked(list(needle_to_candidates))
    history = git_history_hits([n for n in needle_to_candidates if n.startswith("http") or len(n) == 40])
    entries = []
    for c in sorted(candidates, key=lambda x: x["candidate_id"]):
        frame_hits = set()
        run_hits = set()
        names = {c["unit"]["name"], c["candidate_id"], c["candidate_id"].split("/")[-1], c["unit"]["package_or_path"]}
        # Domain-level outcomes contaminate every task in that domain.
        if c["provider"] == "tau2_bench_upstream" and f"tau2/{c['unit']['package_or_path']}" in run_names:
            run_hits.add("canonical_full_run_domain")
        if c["provider"] == "openenv_upstream":
            mapping = {"echo_env": "openenv/echo", "textarena_env": "openenv/textarena-wordle"}
            if mapping.get(c["unit"]["name"]) in run_names:
                run_hits.add("canonical_full_run")
        for name in names:
            frame_hits.update(frame_names.get(name, []))
            run_hits.update(run_names.get(name, []))
        tracked_hits = []
        for needle in c["_needles"]:
            tracked_hits.extend(tracked.get(needle, []))
            for h in history.get(needle, []):
                tracked_hits.append({"path": "git-history", "needle": needle, "line_sha256": hashlib.sha256(h.encode()).hexdigest()})
        if run_hits:
            status = "OUTCOME_OBSERVED"
        elif frame_hits or tracked_hits:
            status = "FRAME_OR_METADATA_TRACKED"
        else:
            status = "NO_TRACKED_OPENING_EVIDENCE"
        exact = (
            "no candidate name, upstream URL, or commit was found in the tracked HEAD outside excluded stage-one paths, "
            "in the listed prior frames, or in the listed prior run indexes" if status == "NO_TRACKED_OPENING_EVIDENCE"
            else "tracked opening evidence exists; the exact status field distinguishes outcome observation from frame/metadata exposure"
        )
        c["openedness"] = {
            "status": status,
            "tracked_hits": tracked_hits[:10],
            "prior_frame_hits": sorted(frame_hits),
            "prior_run_hits": sorted(run_hits),
            "exact_claim": exact,
            "does_not_prove": "a negative ledger cannot prove absence of untracked scratch execution, shell history, other machines, or reading by agents outside version control",
        }
        entries.append({
            "candidate_id": c["candidate_id"],
            "needles": c["_needles"],
            "status": status,
            "tracked_hits": c["openedness"]["tracked_hits"],
            "prior_frame_hits": c["openedness"]["prior_frame_hits"],
            "prior_run_hits": c["openedness"]["prior_run_hits"],
            "exact_claim": exact,
        })
        del c["_needles"]
    return {
        "schema_version": ex.OPENEDNESS_SCHEMA,
        "created_utc": now(),
        "method": {
            "tracked_tree": "git grep fixed strings over HEAD, excluding only the stage-one machinery and artifacts themselves",
            "git_history": "one streaming git log --patch scan over unique repository URLs and full commit pins, same exclusions; evidence entries are commit hashes",
            "prior_frames": ["results/v2_heldout/frozen/frame.json", "results/r8_rebuild/frozen/frame.json", "results/r9_rebuild_register/frozen/frame.json"],
            "prior_runs": ["results/v2_heldout/runs", "results/r8_rebuild/runs", "results/r9_rebuild_register/runs", "results/full_run.json per_env keys"],
            "excluded_self_paths": SELF_EXCLUDES,
        },
        "entries": entries,
        "negative_claim_boundary": "NO_TRACKED_OPENING_EVIDENCE means exactly what the method searched and nothing more; it never means provably never opened anywhere",
    }


def attach_contamination_and_selection(candidates: list[dict[str, Any]]) -> None:
    for c in candidates:
        flags = []
        status = "NONE_KNOWN"
        repo = c["upstream"].get("repo_url") or ""
        name = c["unit"]["name"]
        if "UKGovernmentBEIS/inspect_evals" in repo and name in {"paws", "boolq"}:
            status = "DIRECT_PROJECT_DISCLOSURE"
            flags.append("project disclosure inspect_evals#2331 names the scorer mechanism in this package neighborhood")
        elif "huggingface/OpenEnv" in repo and name == "textarena_env":
            status = "DIRECT_PROJECT_DISCLOSURE"
            flags.append("project disclosure OpenEnv#1102 names seed handling in textarena_env")
        elif c["openedness"]["status"] == "OUTCOME_OBSERVED":
            status = "PLAUSIBLE_PROJECT_INFLUENCE"
            flags.append("prior project outcome observation makes later upstream fixes potentially project-influenced")
        comparator_overlap = bool(c["provider"] == "inspect_evals_external_register")
        if comparator_overlap:
            flags.append("register lint metadata overlaps the static lint comparator vocabulary and cannot be strict independent-label evidence")
        c["disclosure_contamination"] = {
            "status": status,
            "flags": flags,
            "comparator_label_overlap": comparator_overlap,
            "pretraining_leakage_risk": "NO_MODEL_ARM_DEFINED",
        }
        exclusion_reasons = list(c["reach"]["exclusion_criteria"])
        if c["dedup"]["exact_duplicate_of"]:
            exclusion_reasons.append("exact_duplicate_of_earlier_canonical_candidate")
        req = c["reach"]["requirements"]
        if req.get("requires_secret") is True and "required_secret_service" not in exclusion_reasons:
            exclusion_reasons.append("required_secret_service")
        if req.get("requires_paid_api") is True and "requires_paid_api_or_human_judge_service" not in exclusion_reasons:
            exclusion_reasons.append("requires_paid_api_or_human_judge_service")
        if c["license"]["execution_permission"] == "restricted":
            exclusion_reasons.append("license_restricts_execution")
        if not c["pinning"]["immutable_source_pin"]:
            exclusion_reasons.append("upstream_artifact_not_immutably_pinned")
        opened = c["openedness"]["status"]
        if c["dedup"]["exact_duplicate_of"]:
            stratum = "DUPLICATE_EXCLUDED"
        elif c["reach"]["admission_reach_status"] == "EXCLUDED_PRE_RUN":
            stratum = "PRE_RUN_EXCLUDED"
        elif opened == "OUTCOME_OBSERVED":
            stratum = "OUTCOME_OPENED_REGRESSION_CONTROL"
        elif opened == "FRAME_OR_METADATA_TRACKED" and c["openedness"]["prior_frame_hits"]:
            stratum = "FRAME_OPENED_SENSITIVITY"
        elif opened == "FRAME_OR_METADATA_TRACKED":
            stratum = "METADATA_OPENED_SENSITIVITY"
        else:
            stratum = "STRICT_UNOPENED_CANDIDATE"
        strict = stratum == "STRICT_UNOPENED_CANDIDATE" and not exclusion_reasons
        c["selection"] = {
            "stratum": stratum,
            "eligible_for_stage_two_strict": strict,
            "exclusion_reasons": exclusion_reasons,
            "sensitivity_stratum": None if strict else stratum,
        }


# ---------------------------------------------------------------------------
# census
# ---------------------------------------------------------------------------


def summarize(candidates: list[dict[str, Any]], providers: list[dict[str, Any]]) -> dict[str, Any]:
    def count_by(keyfunc: Callable[[dict[str, Any]], str]) -> dict[str, int]:
        out: dict[str, int] = {}
        for c in candidates:
            key = keyfunc(c)
            out[key] = out.get(key, 0) + 1
        return dict(sorted(out.items()))
    return {
        "candidate_count": len(candidates),
        "provider_count": len(providers),
        "ecosystems": count_by(lambda c: c["ecosystem"]),
        "selection_strata": count_by(lambda c: c["selection"]["stratum"]),
        "openedness": count_by(lambda c: c["openedness"]["status"]),
        "admission_reach": count_by(lambda c: c["reach"]["admission_reach_status"]),
        "construction_evidence": count_by(lambda c: c["mechanism_evidence"]["CONSTRUCTION_NONDETERMINISM"]["status"]),
        "scorer_evidence": count_by(lambda c: c["mechanism_evidence"]["SCORER_ACCEPTANCE"]["status"]),
        "strict_effective_clusters": len({c["independence"]["effective_cluster"] for c in candidates if c["selection"]["eligible_for_stage_two_strict"]}),
        "exact_duplicates": sum(1 for c in candidates if c["dedup"]["exact_duplicate_of"]),
        "near_duplicates": sum(1 for c in candidates if c["dedup"]["near_duplicate_of"]),
    }


def cmd_census(args: argparse.Namespace) -> int:
    vocab, vocab_hash = load_or_fail_vocabulary()
    power, power_hash = load_or_fail_power()
    CACHE_EVENTS["verified_reuse"] = 0
    CACHE_EVENTS["refetch"] = 0
    CACHE_EVENTS["fetch"] = 0
    cache = Path(args.cache_dir).resolve() if args.cache_dir else CACHE
    cache.mkdir(parents=True, exist_ok=True)
    provider_rows = []
    candidates: list[dict[str, Any]] = []
    census_effort = Effort()
    enumerators = [
        ("inspect_evals_upstream", lambda spec: enumerate_inspect(spec, cache)),
        ("inspect_evals_external_register", lambda spec: enumerate_inspect_register(spec, cache, candidates)),
        ("openenv_upstream", lambda spec: enumerate_openenv(spec, cache)),
        ("tau2_bench_upstream", lambda spec: enumerate_tau2(spec, cache)),
        ("terminal_bench_upstream", lambda spec: enumerate_terminal_bench(spec, cache)),
        ("scienceagentbench_hub", lambda spec: enumerate_scienceagentbench(spec, cache)),
    ]
    spec_by_provider = {
        "inspect_evals_external_register": PROVIDERS["inspect_evals_upstream"],
        **PROVIDERS,
    }
    for name, fn in enumerators:
        spec = spec_by_provider[name]
        effort = Effort()
        events_before = dict(CACHE_EVENTS)
        try:
            rows = fn(spec)
            status = "OK" if rows else "EMPTY_ENUMERATION"
            reason = None if rows else "provider completed but enumerated zero candidates; treated as an explicit stratum/error, never as an empty universe"
        except Exception as exc:  # noqa: BLE001 - provider failure is census evidence
            rows = []
            status = "ERROR"
            reason = f"{type(exc).__name__}: {exc}"
        eff = effort.finish()
        eff["cache_verified_reuse_count"] = CACHE_EVENTS["verified_reuse"] - events_before["verified_reuse"]
        eff["cache_refetch_count"] = CACHE_EVENTS["refetch"] - events_before["refetch"]
        eff["cache_fetch_count"] = CACHE_EVENTS["fetch"] - events_before["fetch"]
        if "dataset" not in spec:
            clone_dir = cache / ("inspect_evals_upstream" if name == "inspect_evals_external_register" else name)
            eff["cache_bytes"] = directory_bytes(clone_dir)
            eff["cache_measurement"] = "bytes of the verified pinned sparse git clone cache for this provider, including the object database and working tree; shared upstream objects outside the clone are not included"
        else:
            eff["cache_measurement"] = "hugging face hub cache bytes are outside the census cache directory and are not measured; null is not zero"
        candidates.extend(rows)
        provider_rows.append({
            "provider": name,
            "ecosystem": spec["ecosystem"],
            "status": status,
            "reason": reason,
            "candidate_count": len(rows),
            "source": {k: v for k, v in spec.items() if k != "sparse"},
            "effort": eff,
        })
        print(f"{name}: {status} {len(rows)} candidates" + (f" ({reason})" if reason else ""))

    print("postprocess: exact duplicate and near-duplicate screen")
    ex.deduplicate(candidates)
    print("postprocess: tracked openedness ledger")
    openedness = attach_openedness(candidates)
    print("postprocess: contamination flags and selection strata")
    attach_contamination_and_selection(candidates)
    provider_errors = [p["provider"] for p in provider_rows if p["status"] != "OK"]
    ecosystems = {c["ecosystem"] for c in candidates}
    power_gate = ex.census_power_gate(candidates, provider_errors, ecosystems)
    eff = census_effort.finish()
    eff["cache_bytes"] = directory_bytes(cache)
    eff["cache_measurement"] = "bytes of the census git cache directory including object databases and working trees; hugging face hub cache and network bytes are outside this measurement and remain null/unknown"
    eff["cache_verified_reuse_count"] = CACHE_EVENTS["verified_reuse"]
    eff["cache_refetch_count"] = CACHE_EVENTS["refetch"]
    eff["cache_fetch_count"] = CACHE_EVENTS["fetch"]
    obj = {
        "schema_version": ex.CENSUS_SCHEMA,
        "created_utc": now(),
        "producer": producer("python scripts/exval_mech_stage1.py census"),
        "stage": "stage_one_census_no_validation_scoring",
        "vocabulary_freeze": {
            "path": "results/exval_mech/frozen/stage1_vocabulary.json",
            "sha256": vocab_hash,
            "schema_version": vocab["schema_version"],
        },
        "power_reference_freeze": {
            "path": "results/exval_mech/frozen/power_reference.json",
            "sha256": power_hash,
            "schema_version": power["schema_version"],
        },
        "openedness_artifact": {
            "path": "results/exval_mech/openedness.json",
            "sha256": serialized_sha256(openedness),
            "schema_version": openedness["schema_version"],
        },
        "provider_enumeration": provider_rows,
        "candidates": sorted(candidates, key=lambda c: c["candidate_id"]),
        "summary": summarize(candidates, provider_rows),
        "power_gate": power_gate,
        "effort": eff,
        "negative_feasibility": {
            "unknown_is_not_negative": True,
            "ast_absence_is_not_absence": True,
            "positive_evidence_is_not_final_truth": True,
            "strict_power_gate": power_gate["verdict"],
            "statement": "the census fails closed when mechanically verified positive/negative independent clusters are unavailable; unknown evidence is never diluted into specificity or negative truth",
        },
        "evidence_scan_boundary": {
            "label_adjacent": True,
            "statement": "the static mechanism scan is label-adjacent evidence availability derived from source inspection; it is not an Assay audit, candidate execution, comparator outcome, human/model label, or final defect truth",
            "stage_two_requirement": "stage two must explicitly approve, amend, or remove this evidence-availability scan before using it in any label or scoring decision",
        },
        "forbidden_claims": vocab["forbidden_claims"],
    }
    ex.validate_or_raise(obj, schema("census.schema.json"), "census")
    write(OUT / "census.json", obj)
    ex.validate_or_raise(openedness, schema("openedness.schema.json"), "openedness")
    write(OUT / "openedness.json", openedness)
    print(f"census: {len(candidates)} candidates; power gate {power_gate['verdict']}")
    return 0 if power_gate["verdict"] != "INFEASIBLE" else 1


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------


def validate_artifacts() -> list[str]:
    errors = []
    artifacts = [
        (FROZEN / "stage1_vocabulary.json", schema("stage1-vocabulary.schema.json"), "stage1_vocabulary"),
        (FROZEN / "power_reference.json", schema("power-reference.schema.json"), "power_reference"),
        (OUT / "census.json", schema("census.schema.json"), "census"),
        (OUT / "openedness.json", schema("openedness.schema.json"), "openedness"),
    ]
    loaded = {}
    for path, sch, name in artifacts:
        if not path.is_file():
            errors.append(f"missing artifact {path}")
            continue
        obj = read(path)
        loaded[name] = obj
        errors.extend(f"{name}: {e}" for e in ex.validate_json_schema(obj, sch))
    if errors:
        return errors
    vocab = loaded["stage1_vocabulary"]
    census = loaded["census"]
    power = loaded["power_reference"]
    if census["vocabulary_freeze"]["sha256"] != sha(FROZEN / "stage1_vocabulary.json"):
        errors.append("census does not point at the current stage-one vocabulary hash")
    if census.get("power_reference_freeze", {}).get("sha256") != sha(FROZEN / "power_reference.json"):
        errors.append("census does not point at the current exact-power reference hash")
    if census.get("openedness_artifact", {}).get("sha256") != sha(OUT / "openedness.json"):
        errors.append("census does not point at the current openedness artifact hash")
    if not (vocab["created_utc"] <= power["created_utc"] <= census["created_utc"]):
        errors.append("artifact registration order is violated: vocabulary, exact power, then census timestamps must be nondecreasing")
    # Recompute detector freeze members, their tree digest, and the producer
    # harness hash from this working tree rather than trusting artifact text.
    detector_files = vocab["detector"]["files"]
    recomputed_files = []
    for row in detector_files:
        path = ROOT / row["path"]
        if not path.is_file():
            errors.append(f"detector freeze path missing in working tree: {row['path']}")
            continue
        actual = sha(path)
        recomputed_files.append((row["path"], actual))
        if actual != row["sha256"]:
            errors.append(f"detector file hash mismatch: {row['path']}")
    if ex.tree_digest(recomputed_files) != vocab["detector"]["tree_sha256"]:
        errors.append("detector tree digest does not recompute from detector file hashes")
    for artifact_name, artifact in (("stage1_vocabulary", vocab), ("power_reference", power), ("census", census)):
        if artifact["producer"]["harness_sha256"] != sha(ROOT / "scripts/exval_mech_stage1.py"):
            errors.append(f"{artifact_name} producer harness hash does not match the current harness")
    for arm in vocab["arms"]:
        if arm["validation_ready"] is not False:
            errors.append(f"arm {arm['arm']} implies validation readiness")
    for row in power["rows"]:
        recomputed = ex.exact_detection_power(
            row["positive_clusters"], row["negative_clusters"], str(row["sensitivity"]),
            str(row["false_positive_rate"]), str(row["alpha_one_sided"]),
        )
        if format(float(recomputed), ".12f") != row["exact_power_decimal"]:
            errors.append(f"power row {row['positive_clusters']}/{row['negative_clusters']} decimal does not recompute")
        if f"{recomputed.numerator}/{recomputed.denominator}" != row["exact_power_rational"]:
            errors.append(f"power row {row['positive_clusters']}/{row['negative_clusters']} rational does not recompute")
    statuses = {c["reach"]["admission_reach_status"] for c in census["candidates"]}
    if "ADMITTED" in statuses:
        errors.append("stage-one census emitted ADMITTED, which would imply execution")
    if any((OUT / "runs").glob("*.json")) if (OUT / "runs").exists() else False:
        errors.append("run records exist under results/exval_mech; stage one must not execute candidates")
    if (OUT / "score.json").exists():
        errors.append("score.json exists; validation scoring is outside stage one")
    ids = [c["candidate_id"] for c in census["candidates"]]
    if len(ids) != len(set(ids)):
        errors.append("duplicate candidate_id values")
    for c in census["candidates"]:
        for mechanism in ex.MECHANISMS:
            state = c["mechanism_evidence"][mechanism]["status"]
            if state == "UNKNOWN" and c["mechanism_evidence"][mechanism]["negative_proof"] is not None:
                errors.append(f"{c['candidate_id']}/{mechanism}: UNKNOWN carries a negative proof")
            if state == "RESTRICTED_GRAMMAR_NEGATIVE_PROOF" and not c["mechanism_evidence"][mechanism]["restricted_grammar"]:
                errors.append(f"{c['candidate_id']}/{mechanism}: negative proof outside restricted grammar")
    provider_errors = [p["provider"] for p in census["provider_enumeration"] if p["status"] != "OK"]
    ecosystems = {c["ecosystem"] for c in census["candidates"]}
    recomputed_gate = ex.census_power_gate(census["candidates"], provider_errors, ecosystems)
    if recomputed_gate != census["power_gate"]:
        errors.append("power gate does not recompute exactly from candidates, provider errors, and ecosystems")
    if summarize(census["candidates"], census["provider_enumeration"]) != census["summary"]:
        errors.append("summary does not recompute exactly from candidates and provider enumeration")
    for c in census["candidates"]:
        content = c["content_hashes"]
        expected_unit_hash = hashlib.sha256(ex.canonical_bytes({
            "unit": c["unit"],
            "normalized_exact_sha256": content["normalized_exact_sha256"],
        })).hexdigest()
        if content.get("unit_exact_sha256") != expected_unit_hash:
            errors.append(f"{c['candidate_id']}: unit-aware exact dedup hash does not recompute")
        if c["dedup"]["exact_duplicate_of"] == c["candidate_id"]:
            errors.append(f"{c['candidate_id']}: self exact duplicate")
        for hit in c["openedness"]["tracked_hits"]:
            if set(hit) != {"path", "needle", "line_sha256"}:
                errors.append(f"{c['candidate_id']}: malformed tracked openedness hit")
    openedness = loaded["openedness"]
    entries = {e["candidate_id"]: e for e in openedness["entries"]}
    if set(entries) != set(ids):
        errors.append("openedness entries do not correspond exactly to census candidate ids")
    else:
        for c in census["candidates"]:
            entry = entries[c["candidate_id"]]
            if entry["status"] != c["openedness"]["status"]:
                errors.append(f"{c['candidate_id']}: openedness status differs between artifacts")
            if entry["tracked_hits"] != c["openedness"]["tracked_hits"]:
                errors.append(f"{c['candidate_id']}: tracked hits differ between artifacts")
    by_id = {c["candidate_id"]: c for c in census["candidates"]}
    for c in census["candidates"]:
        exact = c["dedup"]["exact_duplicate_of"]
        if exact is not None:
            other = by_id.get(exact)
            if other is None:
                errors.append(f"{c['candidate_id']}: exact duplicate target is absent")
            elif other["content_hashes"]["unit_exact_sha256"] != c["content_hashes"]["unit_exact_sha256"]:
                errors.append(f"{c['candidate_id']}: exact duplicate target has a different unit-aware hash")
            elif exact >= c["candidate_id"]:
                errors.append(f"{c['candidate_id']}: exact duplicate survivor is not canonical lexicographic order")
        if c["dedup"]["near_duplicate_of"] and c["selection"]["stratum"] == "DUPLICATE_EXCLUDED" and not exact:
            errors.append(f"{c['candidate_id']}: advisory MinHash screen exercised exclusion authority")
    if census["power_gate"]["verdict"] not in ex.CENSUS_VERDICTS:
        errors.append("unknown census verdict")
    return errors


def cmd_validate(args: argparse.Namespace) -> int:
    errors = validate_artifacts()
    if errors:
        print("stage-one validation FAILED")
        for e in errors:
            print(f"  {e}")
        return 1
    print("stage-one validation passed")
    return 0


def cmd_all(args: argparse.Namespace) -> int:
    rc = cmd_vocabulary(args)
    if rc:
        return rc
    rc = cmd_power(args)
    if rc:
        return rc
    census_rc = cmd_census(args)
    validate_rc = cmd_validate(args)
    return 1 if census_rc or validate_rc else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["vocabulary", "power", "census", "validate", "all"])
    parser.add_argument("--cache-dir", default=None, help="source clone cache; default .exval_cache")
    args = parser.parse_args(argv)
    return {
        "vocabulary": cmd_vocabulary,
        "power": cmd_power,
        "census": cmd_census,
        "validate": cmd_validate,
        "all": cmd_all,
    }[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
