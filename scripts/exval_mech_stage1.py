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
import tarfile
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
            "cache_bytes": None,
            "model_calls": 0,
            "model_tokens": 0,
            "gpu_seconds": 0,
            "usd": 0,
            "human_labels": 0,
            "retry_count": 0,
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


def ensure_clone(name: str, spec: dict[str, Any], cache: Path) -> Path:
    dest = cache / name
    cache_resolved = cache.resolve()
    if dest.exists() and cache_resolved not in dest.resolve().parents:
        raise RuntimeError(f"refusing cache path outside cache: {dest}")
    if (dest / ".git").exists():
        current = subprocess.run(["git", "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True)
        if current.returncode == 0 and current.stdout.strip() == spec["commit"]:
            return dest
        shutil.rmtree(dest)
    elif dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(["git", "clone", "--filter=blob:none", "--no-checkout", spec["repo"], str(dest)])
    run(["git", "fetch", "origin", spec["commit"], "--depth", "1"], cwd=dest)
    run(["git", "sparse-checkout", "init", "--cone"], cwd=dest)
    run(["git", "sparse-checkout", "set", *spec["sparse"]], cwd=dest)
    run(["git", "checkout", "-q", spec["commit"]], cwd=dest)
    current = subprocess.run(["git", "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True, check=True)
    if current.stdout.strip() != spec["commit"]:
        raise RuntimeError(f"{name}: clone did not materialise pinned commit")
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
    return {
        "admission_reach_status": status,
        "exclusion_criteria": exclusions,
        "requirements": requirements,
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
) -> dict[str, Any]:
    cid = f"{candidate_prefix or ecosystem}/{name}"
    return {
        "candidate_id": cid,
        "provider": provider,
        "ecosystem": ecosystem,
        "suite": suite,
        "unit": {"kind": kind, "name": name, "package_or_path": package_path},
        "upstream": {"repo_url": repo_url, "commit": commit, "version": version, "paths": paths},
        "license": lic,
        "pinning": pinning(commit, "source tree is pinned by commit; package indexes, dataset hubs, containers, and upstream availability are mutable unless separately archived"),
        "independence": independence(repo_url, package_path),
        "content_hashes": ex.content_fingerprint(texts),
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
    exclusions = []
    capability = False
    if container:
        capability = True
    if risk_tokens:
        capability = True
    return reach(
        {
            "requires_secret": False,
            "requires_paid_api": False,
            "requires_gpu": False,
            "requires_container": bool(container),
            "container_artifacts": sorted(set(container)),
            "capability_risk_tokens": risk_tokens,
            "download_over_10gb": "unknown",
        },
        exclusions=exclusions,
        capability_missing=capability,
    )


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
            # Scorer implementations are generally imported and composite; no
            # exact-equality proof is inferred from the task factory alone.
            scorer = ex.scan_scorer_acceptance_source(source, rel_source)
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
        ))
    return out


def enumerate_inspect_register(spec: dict[str, Any], cache: Path, inspect_candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clone = ensure_clone("inspect_evals_upstream", spec, cache)
    root = clone / "register"
    lic_unknown = {"spdx": "UNKNOWN", "evidence": None, "redistribution": "unknown", "execution_permission": "unknown"}
    out = []
    lint_evidence = {}
    evidence_path = ROOT / "results/r9_rebuild_register/frozen/register_evidence.json"
    if evidence_path.is_file():
        lint_evidence = {e["id"]: e for e in read(evidence_path)["entries"]}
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
            rel_task_path = task.get("task_path") or (lint_evidence.get(rid, {}).get("task_paths") or [None])[min(i, 0)]
            texts = {str(ypath.relative_to(clone)): raw}
            construction = evidence_unknown("external register source archive not inspected in stage-one census", rel_task_path or "unknown")
            scorer = evidence_unknown("external register scorer source not inspected in stage-one census", rel_task_path or "unknown")
            archive = ROOT / "results/r9_rebuild_register/frozen/archives" / f"{rid}.tar.gz"
            if rel_task_path and archive.is_file():
                try:
                    with tarfile.open(archive) as tf:
                        member = next((m for m in tf.getmembers() if m.name.endswith(rel_task_path)), None)
                        if member is not None:
                            text = tf.extractfile(member).read().decode("utf-8", errors="replace")
                            construction = ex.scan_python_source(text, rel_task_path, [name])
                            scorer = ex.scan_scorer_acceptance_source(text, rel_task_path)
                            texts[rel_task_path] = text
                except (tarfile.TarError, KeyError, OSError):
                    pass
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
                reach(requirements, capability_missing=True), "inspect_evals_register",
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
                "requires_gpu": any("gpu" in text_of(p).lower() for p in [envdir / "pyproject.toml"] if p.is_file()),
                "requires_container": docker,
                "existing_adapter_supports_this_pinned_revision": supported,
            }, capability_missing=not supported),
            "openenv",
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
                    "requires_secret": False,
                    "requires_paid_api": False,
                    "requires_gpu": False,
                    "requires_container": False,
                    "existing_adapter_supports_domain": existing_adapter,
                }, capability_missing=not existing_adapter),
                f"tau2/{domain_dir.name}",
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
                "requires_secret": False,
                "requires_paid_api": False,
                "requires_gpu": False,
                "requires_container": True,
                "requires_external_web_service": requires_network,
                "max_agent_timeout_sec": data.get("max_agent_timeout_sec"),
            }, exclusions=exclusions, capability_missing=not exclusions),
            "terminal_bench",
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
                    "requires_secret": True,
                    "requires_paid_api": bool(llm_judged),
                    "requires_gpu": False,
                    "requires_container": True,
                    "eval_programs_publicly_fetchable": False,
                    "llm_visual_judge_by_output_suffix": llm_judged,
                }, exclusions=exclusions, capability_missing=not exclusions, metadata_only=False),
                f"scienceagentbench/{split}",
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
    """Small fixed-string matcher used so openedness is not O(lines x needles)."""
    goto: list[dict[str, int]] = [{}]
    out: list[list[str]] = [[]]
    for needle in needles:
        state = 0
        for ch in needle:
            state = goto[state].setdefault(ch, len(goto))
            if state == len(goto):
                goto.append({})
                out.append([])
        out[state].append(needle)
    fail = [0] * len(goto)
    queue = []
    for child in goto[0].values():
        queue.append(child)
    for target in queue:
        fail[target] = 0
    for state in queue:
        for ch, target in goto[state].items():
            queue.append(target)
            f = fail[state]
            while f and ch not in goto[f]:
                f = fail[f]
            fail[target] = goto[f].get(ch, 0)
            out[target].extend(out[fail[target]])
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
            start = idx - len(needle) + 1
            end = idx + 1
            if len(needle) < 20:
                before = text[start - 1] if start else " "
                after = text[end] if end < len(text) else " "
                if (before.isalnum() or before == "_") or (after.isalnum() or after == "_"):
                    continue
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
        if c["dedup"]["exact_duplicate_of"] or c["dedup"]["near_duplicate_of"]:
            exclusion_reasons.append("duplicate_or_near_duplicate_of_earlier_canonical_candidate")
        if c["license"]["execution_permission"] == "restricted":
            exclusion_reasons.append("license_restricts_execution")
        if not c["pinning"]["immutable_source_pin"]:
            exclusion_reasons.append("upstream_artifact_not_immutably_pinned")
        opened = c["openedness"]["status"]
        if c["dedup"]["exact_duplicate_of"] or c["dedup"]["near_duplicate_of"]:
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
        try:
            rows = fn(spec)
            status = "OK" if rows else "EMPTY_ENUMERATION"
            reason = None if rows else "provider completed but enumerated zero candidates; treated as an explicit stratum/error, never as an empty universe"
        except Exception as exc:  # noqa: BLE001 - provider failure is census evidence
            rows = []
            status = "ERROR"
            reason = f"{type(exc).__name__}: {exc}"
        eff = effort.finish()
        if "dataset" not in spec:
            clone_dir = cache / ("inspect_evals_upstream" if name == "inspect_evals_external_register" else name)
            eff["cache_bytes"] = directory_bytes(clone_dir)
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
    for arm in vocab["arms"]:
        if arm["validation_ready"] is not False:
            errors.append(f"arm {arm['arm']} implies validation readiness")
    for row in power["rows"]:
        recomputed = ex.exact_detection_power(
            row["positive_clusters"], row["negative_clusters"], str(row["sensitivity"]),
            str(row["false_positive_rate"]), str(row["alpha_one_sided"]),
        )
        if format(float(recomputed), ".12f") != row["exact_power_decimal"]:
            errors.append(f"power row {row['positive_clusters']}/{row['negative_clusters']} does not recompute")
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
