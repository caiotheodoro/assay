"""Pre-outcome harness skeleton for the registered v2 study.

Only verification, manifest generation, synthetic-fixture scoring, ordering
checks, mapping validation, and toy comparator arithmetic are functional in
wave 1.  Commands that would contact real outcomes (`frame`, `admit`, `run`,
`comparator-pilot`, `auditor`) refuse while signed registration inputs are
absent.  Nothing in this script creates a real frame, label, run record, or
comparator measurement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import (  # noqa: E402
    AdmissionPolicy,
    StrictAdmissionError,
    classify_shallow_archive,
    ensure_output_outside_v2_canonical,
    git,
    is_ancestor,
    read_admitted_bytes_once,
    read_json,
    sha256_file,
    write_json,
)
from v2_evidence_schema import StrictCodecError, strict_json_object_bytes  # noqa: E402

from assay import heldout  # noqa: E402
from assay.costs import all_profiles, load  # noqa: E402
from assay.metrics import ArmResult, Outcome  # noqa: E402
from assay.types import DEFAULT_SEVERITY, DefectClass  # noqa: E402

OUT = ROOT / "results" / "v2"
FROZEN = OUT / "frozen"
PROTOCOL = "docs/PRE-REGISTRATION-V2.md"
FROZEN_PATHS = [
    "src/assay",
    "scripts/v2_study.py",
    "scripts/v2_power.py",
    "results/v2/frozen",
    PROTOCOL,
    "pyproject.toml",
    "uv.lock",
]
MANIFEST_FILES = ["frame.json", "floors.json", "codebook.md", "auditor_mapping.json", "power.json", "openedness.json"]
MIN_ADMITTED = 55
FRAME_SEED = 20261209
LABEL_SAMPLE_SEED = 20261210
RESAMPLES = 10_000
SEED = 11
FLOORS = (
    "flag_nothing",
    "flag_everything",
    "transferred_constant_floor",
    "transferred_flag_present",
    "prevalence_floor_loo",
)


class Refused(RuntimeError):
    """A real outcome was requested before its registered preconditions exist."""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def refuse_real_outcome(command: str) -> None:
    missing = []
    if not (ROOT / PROTOCOL).exists():
        missing.append(PROTOCOL)
    if not FROZEN.exists():
        missing.append("results/v2/frozen")
    tags = git("tag", "-l", "v2-prereg-*", cwd=ROOT, check=False).splitlines()
    if not tags:
        missing.append("signed v2-prereg-* tag")
    raise Refused(
        f"{command} refuses: this is pre-registration preparation, not the v2 run; missing "
        + ", ".join(missing or ["owner-approved registration preconditions"])
    )


def ordering_status(repo: Path, detector_tag: str, registration_tag: str) -> dict[str, Any]:
    """Check detector-freeze-before-registration ordering in any git repository."""
    detector = git("rev-parse", detector_tag, cwd=repo)
    registration = git("rev-parse", registration_tag, cwd=repo)
    return {
        "detector_tag": detector_tag,
        "registration_tag": registration_tag,
        "detector_commit": detector,
        "registration_commit": registration,
        "detector_before_registration": is_ancestor(detector, registration, cwd=repo) and detector != registration,
    }


def registration_deposit_before_run(repo: Path, registration_commit: str, first_run_commit: str) -> bool:
    return registration_commit != first_run_commit and is_ancestor(registration_commit, first_run_commit, cwd=repo)


def label_freeze_before_probe(repo: Path, label_commit: str, first_probe_commit: str) -> bool:
    return label_commit != first_probe_commit and is_ancestor(label_commit, first_probe_commit, cwd=repo)


def commits_touching_path(repo: Path, path: str) -> list[str]:
    """Commits touching `path`, oldest first; empty when the path never appeared."""
    out = git("log", "--format=%H", "--reverse", "--", path, cwd=repo, check=False)
    return [line for line in out.splitlines() if line]


def commits_adding_path(repo: Path, path: str) -> list[str]:
    """Commits that added `path`, oldest first.

    The list is kept rather than collapsed to one commit because deletion and
    re-addition is itself provenance a registration reviewer should see.
    """
    out = git("log", "--diff-filter=A", "--format=%H", "--reverse", "--", path, cwd=repo, check=False)
    return [line for line in out.splitlines() if line]


def mapping_freeze_ordering(
    repo: Path,
    mapping_path: str = "results/v2/frozen/auditor_mapping.json",
    output_path: str = "results/v2/auditor_runs",
) -> dict[str, Any]:
    """Prove mapping-freeze-before-comparator-output from git ancestry.

    Absence of comparator output is reported as its own state, never as a pass:
    in this pre-outcome branch the guard is vacuous, and calling it satisfied
    would manufacture evidence.  Equality also cannot prove order, so a mapping
    and the first output added in one commit fail the strict guard.
    """
    additions = commits_adding_path(repo, mapping_path)
    mapping_commits = commits_touching_path(repo, mapping_path)
    outputs = commits_touching_path(repo, output_path)
    mapping_commit = additions[0] if additions else None
    output_commit = outputs[0] if outputs else None

    def output_is_after_mapping(commit: str) -> bool:
        return bool(mapping_commit and commit != mapping_commit and is_ancestor(mapping_commit, commit, cwd=repo))

    outputs_not_after_mapping = [commit for commit in outputs if not output_is_after_mapping(commit)]
    addition_precedes_output = bool(outputs and mapping_commit and not outputs_not_after_mapping)
    post_output_mapping_commits = [
        commit
        for commit in mapping_commits
        if any(output != commit and is_ancestor(output, commit, cwd=repo) for output in outputs)
    ]
    if output_commit is None:
        status = "NO_COMPARATOR_OUTPUT"
    elif mapping_commit is None:
        status = "MISSING_MAPPING_FREEZE"
    elif addition_precedes_output and not post_output_mapping_commits:
        status = "PASS"
    else:
        status = "FAIL"
    return {
        "mapping_path": mapping_path,
        "comparator_output_path": output_path,
        "mapping_addition_commits": additions,
        "mapping_touch_commits": mapping_commits,
        "first_mapping_addition_commit": mapping_commit,
        "first_comparator_output_commit": output_commit,
        "comparator_output_commits": outputs,
        "outputs_not_after_mapping": outputs_not_after_mapping,
        "addition_precedes_output": addition_precedes_output,
        "post_output_mapping_commits": post_output_mapping_commits,
        "status": status,
        "mapping_frozen_before_comparator_output": status == "PASS",
        "guard_is_vacuous_until_comparator_output_exists": status == "NO_COMPARATOR_OUTPUT",
    }


def one_run_record_guard(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Validate that task names are unique and records carry creation provenance."""
    tasks = [r.get("task") or r.get("env") or r.get("task_id") for r in records]
    dup = sorted(t for t, n in Counter(tasks).items() if t is not None and n > 1)
    missing = [t for t, r in zip(tasks, records, strict=False) if not r.get("_run")]
    return {"once_only": not dup, "duplicate_tasks": dup, "records_missing_run_block": missing}


def manifest_from_tree(frozen_dir: Path, files: Iterable[str] = MANIFEST_FILES) -> dict[str, Any]:
    entries = {}
    missing = []
    for name in files:
        path = frozen_dir / name
        if path.exists():
            entries[name] = sha256_file(path)
        else:
            missing.append(name)
    return {"files": entries, "missing": missing, "frozen_dir": str(frozen_dir), "sha256": "sha256(file bytes)"}


def verify_fixture(fixture: Path) -> dict[str, Any]:
    required = ["frame.json", "floors.json", "manifest.json"]
    present = {name: (fixture / name).exists() for name in required}
    manifest_ok = True
    detail = {}
    if all(present.values()):
        manifest = read_json(fixture / "manifest.json")
        for name, digest in manifest.get("files", {}).items():
            path = fixture / name
            ok = path.exists() and sha256_file(path) == digest
            detail[name] = ok
            manifest_ok &= ok
    return {
        "fixture": str(fixture),
        "required_present": present,
        "manifest_ok": manifest_ok,
        "file_hashes_match": detail,
    }


# -- generic scoring primitives, exercised on synthetic fixtures only ---------


def _classes(values: Iterable[str]) -> frozenset[DefectClass]:
    return frozenset(DefectClass(v) for v in values)


def prevalence_loo_flags(truth: dict[str, frozenset[DefectClass]], profile) -> dict[str, frozenset[DefectClass]]:
    envs = sorted(truth)
    n = len(envs)
    counts = {d: sum(1 for e in envs if d in truth[e]) for d in DefectClass}
    out = {}
    for env in envs:
        flags = set()
        for d in DefectClass:
            if n <= 1:
                continue
            p = (counts[d] - (1 if d in truth[env] else 0)) / (n - 1)
            miss = profile.cost_of_miss(DEFAULT_SEVERITY[d])
            if p * miss > (1 - p) * profile.false_alarm:
                flags.add(d)
        out[env] = frozenset(flags)
    return out


def load_synthetic_fixture(fixture: Path) -> dict[str, Any]:
    frame = read_json(fixture / "frame.json")
    admission = read_json(fixture / "admission.json")
    labels = read_json(fixture / "labels.json")
    runs = (
        {p.stem: read_json(p) for p in sorted((fixture / "runs").glob("*.json"))} if (fixture / "runs").exists() else {}
    )
    truth = {e: _classes(v) for e, v in labels["truth"].items()}
    return {"frame": frame, "admission": admission, "labels": labels, "runs": runs, "truth": truth}


def score_synthetic(fixture: Path, resamples: int = 200, seed: int = SEED, min_admitted: int = 2) -> dict[str, Any]:
    """Rescoring path used only for toy fixtures in wave 1.

    It exercises the same `assay.heldout` arithmetic the registered scorer will
    use, but marks every output synthetic/post hoc so it cannot be mistaken for
    `results/v2/score.json`.
    """
    data = load_synthetic_fixture(fixture)
    frame_tasks = [r["task"] for r in data["frame"]["tasks"]]
    admitted = sorted(data["admission"].get("admitted", []))
    truth = data["truth"]
    runs = data["runs"]
    profile = load("research-run")
    assay = ArmResult("assay", [heldout.assay_outcome(t, truth[t], runs.get(t)) for t in admitted])

    floor_spec = read_json(fixture / "floors.json") if (fixture / "floors.json").exists() else {}
    transferred = _classes(floor_spec.get("transferred_constant_floor", []))
    present = _classes(floor_spec.get("transferred_flag_present", []))
    everything = frozenset(DefectClass)
    nothing = frozenset()
    constant = {
        "flag_nothing": nothing,
        "flag_everything": everything,
        "transferred_constant_floor": transferred,
        "transferred_flag_present": present,
    }
    rows = {}
    for name, flags in constant.items():
        floor = heldout.constant_arm(name, admitted, truth, flags)
        rows[name] = heldout.paired_saving(assay, floor, profile, resamples=resamples, seed=seed)
    loo_flags = prevalence_loo_flags({t: truth[t] for t in admitted}, profile)
    loo = ArmResult("prevalence_floor_loo", [Outcome(t, truth[t], loo_flags[t]) for t in admitted])
    rows["prevalence_floor_loo"] = heldout.paired_saving(assay, loo, profile, resamples=resamples, seed=seed)

    complete = all(t in runs for t in admitted) and set(admitted) <= set(frame_tasks)
    if not complete:
        verdict = "INCOMPLETE"
    elif len(admitted) < min_admitted:
        verdict = "UNDERPOWERED"
    elif all(m["ci95"][0] is not None and m["ci95"][0] > 0 for m in rows.values()):
        verdict = "SUPPORTED"
    else:
        verdict = "NOT_SUPPORTED"
    lows = {k: (v["ci95"][0] if v["ci95"][0] is not None else -math.inf) for k, v in rows.items()}
    return {
        "synthetic_fixture": True,
        "post_hoc": True,
        "not_the_registered_v2_result": True,
        "primary_endpoint": {
            "verdict": verdict,
            "n_admitted": len(admitted),
            "frame_size": len(frame_tasks),
            "assay_saved_vs": rows,
            "binding_floor": min(lows, key=lows.get) if lows else None,
        },
        "resamples": resamples,
        "seed": seed,
        "min_admitted_for_fixture": min_admitted,
        "missing_admitted_run_records": sorted(t for t in admitted if t not in runs),
    }


# -- comparator mapping and toy H2H primitives --------------------------------


def validate_mapping(mapping: dict[str, Any]) -> list[str]:
    """Structural bidirectional mapping validation.

    This function validates the cells that are represented; it deliberately
    does **not** treat an empty comparator taxonomy as a structural error.  An
    unenumerated taxonomy is an incompleteness fact for `validate_mapping_report`,
    because inventing placeholder categories would make a draft look exhaustive.
    """
    errors: list[str] = []
    classes = {c.value for c in DefectClass}
    if not isinstance(mapping, dict):
        return ["mapping root is not an object"]
    c2a = mapping.get("comparator_to_assay")
    a2c = mapping.get("assay_to_comparator")
    pins = mapping.get("pins")
    sev = mapping.get("severity_rules")
    if not isinstance(c2a, dict):
        errors.append("missing comparator_to_assay")
        c2a = {}
    if not isinstance(a2c, dict):
        errors.append("missing assay_to_comparator")
        a2c = {}
    if not isinstance(pins, dict) or not pins:
        errors.append("missing pins")
        pins = {}
    if not isinstance(sev, dict) or not sev:
        errors.append("missing severity_rules")
        sev = {}

    tools = sorted(str(t) for t in c2a)
    for tool, entries in c2a.items():
        if not isinstance(entries, dict):
            errors.append(f"{tool}: comparator taxonomy entries are not an object")
            continue
        for category, row in entries.items():
            if not isinstance(row, dict):
                errors.append(f"{tool}/{category}: row is not an object")
                continue
            if "assay_classes" not in row:
                errors.append(f"{tool}/{category}: missing assay_classes key")
                continue
            mapped = row.get("assay_classes")
            reason = row.get("reason")
            null_or_empty = mapped is None or mapped == []
            if null_or_empty and not reason:
                errors.append(f"{tool}/{category}: null/empty mapping lacks a reason")
            elif not reason:
                errors.append(f"{tool}/{category}: mapping lacks a reason")
            if mapped is not None:
                if not isinstance(mapped, list) or not all(isinstance(x, str) for x in mapped):
                    errors.append(f"{tool}/{category}: assay_classes is not a list of class names or null")
                else:
                    unknown = sorted(set(mapped) - classes)
                    if unknown:
                        errors.append(f"{tool}/{category}: unknown Assay classes {unknown}")

    missing_classes = sorted(classes - set(a2c))
    if missing_classes:
        errors.append(f"assay_to_comparator missing classes {missing_classes}")
    reverse_tools: set[str] = set()
    for cls, row in a2c.items():
        if cls not in classes:
            errors.append(f"unknown Assay class key {cls}")
        if not isinstance(row, dict) or not row:
            errors.append(f"{cls}: no comparator direction entries")
            continue
        reverse_tools.update(str(t) for t in row)
        for tool in tools:
            if tool not in row:
                errors.append(f"{cls}/{tool}: missing reverse-direction cell")
        for tool, entry in row.items():
            if str(tool) not in tools:
                errors.append(f"{cls}/{tool}: reverse direction names no comparator_to_assay tool")
            if not isinstance(entry, dict) or "categories" not in entry:
                errors.append(f"{cls}/{tool}: reverse cell is not an object with a categories key")
                continue
            cats = entry.get("categories")
            reason = entry.get("reason")
            if cats is not None and (not isinstance(cats, list) or not all(isinstance(x, str) for x in cats)):
                errors.append(f"{cls}/{tool}: categories is not a list of category names or null")
            if cats in (None, []) and not reason:
                errors.append(f"{cls}/{tool}: null comparator mapping lacks a reason")
            elif not reason:
                errors.append(f"{cls}/{tool}: reverse mapping lacks a reason")
    for tool in sorted(reverse_tools - set(tools)):
        errors.append(f"{tool}: reverse-direction tool has no comparator_to_assay entry")

    # The two directions are one mapping, not two independent opinions.  Draft
    # placeholder cells are skipped here because they are explicitly not mapping
    # assertions; `validate_mapping_report` counts them as incompleteness.
    for tool, entries in c2a.items():
        if not isinstance(entries, dict):
            continue
        for category, row in entries.items():
            if not isinstance(row, dict):
                continue
            mapped = row.get("assay_classes")
            if not isinstance(mapped, list):
                continue
            for cls in mapped:
                if cls not in classes:
                    continue
                reverse = a2c.get(cls, {}).get(tool) if isinstance(a2c.get(cls), dict) else None
                if isinstance(reverse, dict) and reverse.get("draft_placeholder") is True:
                    continue
                cats = reverse.get("categories") if isinstance(reverse, dict) else None
                if not isinstance(cats, list) or category not in cats:
                    errors.append(f"{tool}/{category}: forward maps to {cls} but the reverse cell omits the category")
    for cls, row in a2c.items():
        if cls not in classes or not isinstance(row, dict):
            continue
        for tool, entry in row.items():
            if str(tool) not in tools or not isinstance(entry, dict) or entry.get("draft_placeholder") is True:
                continue
            cats = entry.get("categories")
            if not isinstance(cats, list):
                continue
            for category in cats:
                forward = c2a.get(tool, {}).get(category) if isinstance(c2a.get(tool), dict) else None
                mapped = forward.get("assay_classes") if isinstance(forward, dict) else None
                if not isinstance(mapped, list) or cls not in mapped:
                    errors.append(f"{cls}/{tool}: reverse maps to {category} but the forward cell does not map back")

    for tool in tools:
        pin = pins.get(tool)
        if not isinstance(pin, dict):
            errors.append(f"{tool}: missing pin row")
        elif not pin.get("commit") and not pin.get("reason"):
            errors.append(f"{tool}: blank pin lacks a reason")
        if not sev.get(tool):
            errors.append(f"{tool}: missing severity rule")
    for tool in sorted(set(pins) - set(tools)):
        errors.append(f"{tool}: pin names no comparator_to_assay tool")
    for tool in sorted(set(sev) - set(tools)):
        errors.append(f"{tool}: severity rule names no comparator_to_assay tool")
    return errors


def validate_mapping_report(mapping: dict[str, Any]) -> dict[str, Any]:
    """Validate structure and separately report draft completeness.

    The validator cannot enumerate external comparator repositories.  It can
    only require the artifact to declare whether that enumeration is complete,
    and require owner pins to be present.  This keeps an incomplete draft
    machine-readable without making the validator claim external work it did
    not do.
    """
    errors = validate_mapping(mapping)
    c2a = mapping.get("comparator_to_assay") if isinstance(mapping, dict) else {}
    pins = mapping.get("pins") if isinstance(mapping, dict) else {}
    completeness = mapping.get("completeness") if isinstance(mapping, dict) else {}
    declarations = completeness.get("taxonomy_enumeration") if isinstance(completeness, dict) else {}
    if not isinstance(c2a, dict):
        c2a = {}
    if not isinstance(pins, dict):
        pins = {}
    if not isinstance(declarations, dict):
        declarations = {}

    blocking: list[str] = []
    taxonomy: dict[str, Any] = {}
    pin_commits_present: dict[str, bool] = {}
    reverse_placeholders: dict[str, int] = {tool: 0 for tool in c2a}
    a2c = mapping.get("assay_to_comparator") if isinstance(mapping, dict) else {}
    if isinstance(a2c, dict):
        for row in a2c.values():
            if not isinstance(row, dict):
                continue
            for tool, entry in row.items():
                if tool in reverse_placeholders and isinstance(entry, dict) and entry.get("draft_placeholder") is True:
                    reverse_placeholders[tool] += 1
    license_notes = mapping.get("license_notes") if isinstance(mapping, dict) else {}
    if not isinstance(license_notes, dict):
        license_notes = {}
    for tool in sorted(c2a):
        pin = pins.get(tool) if isinstance(pins.get(tool), dict) else {}
        has_commit = bool(pin.get("commit"))
        pin_commits_present[tool] = has_commit
        if not has_commit:
            blocking.append(f"{tool}: owner-pinned comparator commit is absent")
        license_note = license_notes.get(tool)
        if (
            not isinstance(license_note, dict)
            or not _nonempty(license_note.get("note"))
            or not _nonempty(license_note.get("redistribution"))
            or not isinstance(license_note.get("license_confirmed"), bool)
        ):
            blocking.append(f"{tool}: license note is absent or structurally blank")
        declaration = declarations.get(tool)
        declared_complete = isinstance(declaration, dict) and declaration.get("complete") is True
        if not declared_complete:
            blocking.append(f"{tool}: pinned comparator taxonomy enumeration is not declared complete")
        if reverse_placeholders[tool]:
            blocking.append(f"{tool}: {reverse_placeholders[tool]} reverse-direction draft placeholder cells remain")
        entries = c2a.get(tool)
        taxonomy[tool] = {
            "represented_categories": len(entries) if isinstance(entries, dict) else 0,
            "declared_complete": declared_complete,
            "reverse_direction_placeholder_cells": reverse_placeholders[tool],
            "declaration": declaration if isinstance(declaration, dict) else None,
        }

    if errors:
        status = "structurally_invalid"
    elif blocking:
        status = "incomplete_draft" if isinstance(mapping, dict) and mapping.get("draft") else "incomplete_mapping"
    else:
        status = "complete_candidate"
    return {
        "structurally_valid": not errors,
        "structural_errors": errors,
        "status": status,
        "draft": bool(isinstance(mapping, dict) and mapping.get("draft")),
        "ready_to_freeze": not errors and not blocking,
        "blocking_reasons": blocking,
        "pin_commits_present": pin_commits_present,
        "taxonomy_enumeration": taxonomy,
        "validator_scope": (
            "structural validation plus artifact-declared completeness; external comparator "
            "source trees are not enumerated by this command"
        ),
    }


def comparator_output_to_assay_classes(
    mapping: dict[str, Any], tool: str, categories: Iterable[str]
) -> frozenset[DefectClass]:
    """Map raw comparator categories into Assay classes through the frozen table.

    An unmapped output category is an error, never silently dropped.  A category
    explicitly mapped to null contributes nothing because the table says it is
    outside Assay's taxonomy; that is different from forgetting it.
    """
    rows = mapping.get("comparator_to_assay", {}).get(tool, {})
    out: set[DefectClass] = set()
    for category in sorted(set(categories)):
        if category not in rows:
            raise ValueError(f"{tool}/{category}: comparator output category absent from the mapping")
        mapped = rows[category].get("assay_classes")
        if mapped:
            out.update(DefectClass(x) for x in mapped)
    return frozenset(out)


def assay_truth_to_comparator_categories(
    truth: dict[str, frozenset[DefectClass]], mapping: dict[str, Any], tool: str
) -> dict[str, frozenset[str]]:
    """Map adjudicated Assay-vocabulary truth into a comparator's taxonomy."""
    a2c = mapping.get("assay_to_comparator", {})
    out: dict[str, frozenset[str]] = {}
    for env, classes in truth.items():
        categories: set[str] = set()
        for cls in sorted(classes, key=lambda x: x.value):
            row = a2c.get(cls.value, {}).get(tool)
            if not isinstance(row, dict) or "categories" not in row:
                raise ValueError(f"{cls.value}/{tool}: missing reverse mapping cell")
            if row.get("draft_placeholder") is True:
                raise ValueError(f"{cls.value}/{tool}: draft placeholder is not a frozen reverse mapping")
            categories.update(row.get("categories") or [])
        out[env] = frozenset(categories)
    return out


def comparator_category_metrics(
    truth: dict[str, Iterable[str]],
    detected: dict[str, Iterable[str]],
    categories: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Per-category and micro recall/precision for any comparator vocabulary.

    Rates with an empty denominator are null, not zero: zero would claim the
    tool was tested on cases that never existed or that it emitted a finding it
    never emitted.
    """
    envs = sorted(truth)
    truth_sets = {e: set(truth.get(e, ())) for e in envs}
    detected_sets = {e: set(detected.get(e, ())) for e in envs}
    cats = sorted(
        set(categories or ())
        | set().union(*(truth_sets.values() or [set()]))
        | set().union(*(detected_sets.values() or [set()]))
    )
    per: dict[str, Any] = {}
    totals = {"caught": 0, "missed": 0, "spurious": 0}
    for cat in cats:
        caught = sum(1 for e in envs if cat in truth_sets[e] and cat in detected_sets[e])
        missed = sum(1 for e in envs if cat in truth_sets[e] and cat not in detected_sets[e])
        spurious = sum(1 for e in envs if cat not in truth_sets[e] and cat in detected_sets[e])
        support = caught + missed
        flagged = caught + spurious
        totals["caught"] += caught
        totals["missed"] += missed
        totals["spurious"] += spurious
        per[cat] = {
            "support_environments": support,
            "flagged_environments": flagged,
            "caught": caught,
            "missed": missed,
            "spurious": spurious,
            "recall": None if support == 0 else round(caught / support, 4),
            "precision": None if flagged == 0 else round(caught / flagged, 4),
        }
    micro_support = totals["caught"] + totals["missed"]
    micro_flagged = totals["caught"] + totals["spurious"]
    zero_support_flagged = sorted(
        cat for cat, row in per.items() if row["support_environments"] == 0 and row["flagged_environments"] > 0
    )
    return {
        "per_category": per,
        "micro": {
            **totals,
            "recall": None if micro_support == 0 else round(totals["caught"] / micro_support, 4),
            "precision": None if micro_flagged == 0 else round(totals["caught"] / micro_flagged, 4),
        },
        "flagged_task_rate": (round(sum(1 for e in envs if detected_sets[e]) / len(envs), 4) if envs else None),
        "zero_support_flagged_categories": zero_support_flagged,
        "denominator_policy": (
            "environment incidence; empty recall/precision denominators are null, and flagged "
            "zero-support categories count as spurious in this vocabulary"
        ),
        "missing_output_environments": sorted(e for e in envs if e not in detected),
        "extra_output_environments": sorted(e for e in detected if e not in truth_sets),
    }


def comparator_outcomes_from_tool_outputs(
    truth: dict[str, frozenset[DefectClass]],
    mapping: dict[str, Any],
    tool: str,
    outputs: dict[str, Iterable[str]],
) -> ArmResult:
    """Build an Assay-vocabulary arm only by passing raw output through the mapping."""
    return ArmResult(
        tool,
        [
            Outcome(env, truth[env], comparator_output_to_assay_classes(mapping, tool, outputs.get(env, ())))
            for env in sorted(truth)
        ],
    )


def assay_vocabulary_profile_rows(arms: dict[str, ArmResult]) -> dict[str, Any]:
    """Per-tool expected-loss rows in Assay's vocabulary under all cost profiles."""
    profiles = all_profiles()
    return {
        arm_name: {profile_name: arm.profile_row(profile) for profile_name, profile in sorted(profiles.items())}
        for arm_name, arm in sorted(arms.items())
    }


def flat_profile_theorem_rows(arms: dict[str, ArmResult]) -> dict[str, Any]:
    """Theorem check: under flat costs expected loss is exactly raw error count."""
    flat = load("flat")
    rows = {
        name: {"flat_expected_loss": arm.expected_loss(flat), "error_count": arm.error_count}
        for name, arm in sorted(arms.items())
    }
    return {
        "loss_equals_error_count": all(row["flat_expected_loss"] == row["error_count"] for row in rows.values()),
        "per_arm": rows,
    }


def comparator_pin_checks(mapping: dict[str, Any], tool_specs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compare recorded output commits with the mapping pins without inventing either."""
    rows: dict[str, Any] = {}
    for tool, spec in sorted(tool_specs.items()):
        frozen = mapping.get("pins", {}).get(tool, {}).get("commit")
        observed = spec.get("commit")
        rows[tool] = {
            "frozen_pin": frozen,
            "recorded_output_commit": observed,
            "matches": frozen is not None and observed is not None and frozen == observed,
        }
    return rows


def env_error_count(outcome: Outcome) -> int:
    return len(outcome.missed) + len(outcome.unchecked) + len(outcome.spurious)


def pricing_vs_counting(arms: dict[str, ArmResult]) -> list[dict[str, Any]]:
    """Environments where fewer errors do not mean lower research-run loss."""
    flat, rr = load("flat"), load("research-run")
    rows: list[dict[str, Any]] = []
    if not arms:
        return rows
    first = next(iter(arms.values()))
    if len({len(arm.outcomes) for arm in arms.values()}) != 1:
        raise ValueError("pricing_vs_counting requires arms over the same environments")
    for i, outcome in enumerate(first.outcomes):
        per = {}
        for name, arm in arms.items():
            o = arm.outcomes[i]
            if o.env_id != outcome.env_id:
                raise ValueError("pricing_vs_counting requires aligned environment order")
            count = float(env_error_count(o))
            flat_loss = float(ArmResult(name, [o]).expected_loss(flat))
            if flat_loss != count:
                raise ValueError(f"flat-profile theorem violated for {name} on {outcome.env_id}")
            per[name] = (count, float(ArmResult(name, [o]).expected_loss(rr)))
        by_count = min(per, key=lambda k: (per[k][0], k))
        by_price = min(per, key=lambda k: (per[k][1], k))
        if per[by_count][0] < per[by_price][0] and per[by_price][1] < per[by_count][1]:
            rows.append(
                {
                    "env": outcome.env_id,
                    "fewer_errors": by_count,
                    "lower_loss": by_price,
                    "errors": {k: v[0] for k, v in per.items()},
                    "loss_research_run": {k: v[1] for k, v in per.items()},
                }
            )
    return rows


def normal_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def paired_z_pvalue(differences: list[float]) -> float | None:
    """Small-sample-sensitive normal approximation used only as a Holm primitive."""
    n = len(differences)
    if n < 2:
        return None
    mean = sum(differences) / n
    var = sum((x - mean) ** 2 for x in differences) / (n - 1)
    if var == 0:
        return 0.0 if mean != 0 else 1.0
    z = mean / math.sqrt(var / n)
    return min(1.0, 2 * (1 - normal_cdf(abs(z))))


def holm_adjust_pvalues(pvalues: dict[str, float | None]) -> dict[str, float | None]:
    """Holm-adjusted p-values, preserving the input arm names."""
    known = [(k, p) for k, p in pvalues.items() if p is not None]
    m = len(known)
    ordered = sorted(known, key=lambda kv: kv[1])
    adjusted: dict[str, float | None] = {k: None for k, p in pvalues.items() if p is None}
    running = 0.0
    for rank, (name, p) in enumerate(ordered):
        val = min(1.0, (m - rank) * p)
        running = max(running, val)
        adjusted[name] = running
    return adjusted


def comparator_outcomes_from_flags(
    truth: dict[str, frozenset[DefectClass]], flags: dict[str, Iterable[str]], arm: str
) -> ArmResult:
    return ArmResult(arm, [Outcome(env, truth[env], _classes(flags.get(env, []))) for env in sorted(truth)])


def comparator_tool_specs(comp: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Read the explicit synthetic comparator-output schema.

    Raw comparator output belongs under `tools.<tool>.comparator_categories`.
    The schema has no shortcut for writing Assay classes into a comparator arm:
    crossing vocabularies without the frozen mapping is exactly the leakage this
    harness exists to prevent.
    """
    tools = comp.get("tools")
    if not isinstance(tools, dict) or not tools:
        raise ValueError("comparator_flags.json requires a non-empty tools object")
    specs: dict[str, dict[str, Any]] = {}
    for tool, spec in tools.items():
        if not isinstance(spec, dict):
            raise ValueError(f"{tool}: comparator tool row is not an object")
        outputs = spec.get("comparator_categories")
        if not isinstance(outputs, dict):
            raise ValueError(f"{tool}: missing comparator_categories output object")
        for env, categories in outputs.items():
            if not isinstance(categories, list) or not all(isinstance(x, str) for x in categories):
                raise ValueError(f"{tool}/{env}: comparator categories must be a list of strings")
        specs[str(tool)] = {**spec, "comparator_categories": outputs}
    return specs


def h2h_synthetic(fixture: Path, resamples: int = 200, seed: int = SEED) -> dict[str, Any]:
    """Toy comparator scoring primitive, explicitly not a comparator outcome."""
    data = load_synthetic_fixture(fixture)
    truth = {t: data["truth"][t] for t in sorted(data["admission"].get("admitted", []))}
    comp = read_json(fixture / "comparator_flags.json")
    mapping_path = fixture / "auditor_mapping.json"
    if not mapping_path.exists():
        raise ValueError("synthetic h2h requires auditor_mapping.json; no vocabulary crossing is allowed without it")
    mapping = read_json(mapping_path)
    mapping_report = validate_mapping_report(mapping)
    if mapping_report["structural_errors"]:
        raise ValueError(
            "synthetic auditor mapping is structurally invalid: " + "; ".join(mapping_report["structural_errors"])
        )
    if not mapping_report["ready_to_freeze"]:
        raise ValueError("synthetic auditor mapping is incomplete: " + "; ".join(mapping_report["blocking_reasons"]))

    profile = load("research-run")
    arms = {"assay": comparator_outcomes_from_flags(truth, comp.get("assay", {}), "assay")}
    specs = comparator_tool_specs(comp)
    pin_checks = comparator_pin_checks(mapping, specs)
    pin_errors = sorted(tool for tool, row in pin_checks.items() if not row["matches"])
    if pin_errors:
        raise ValueError("comparator output commits do not match mapping pins: " + ", ".join(pin_errors))
    comparator_taxonomy: dict[str, Any] = {}
    for tool, spec in sorted(specs.items()):
        outputs = spec["comparator_categories"]
        extra_outputs = sorted(set(outputs) - set(truth))
        if extra_outputs:
            raise ValueError(f"{tool}: comparator output names environments outside the admitted set: {extra_outputs}")
        arms[tool] = comparator_outcomes_from_tool_outputs(truth, mapping, tool, outputs)
        comparator_truth = assay_truth_to_comparator_categories(truth, mapping, tool)
        comparator_taxonomy[tool] = comparator_category_metrics(
            comparator_truth,
            outputs,
            categories=mapping.get("comparator_to_assay", {}).get(tool, {}),
        )

    rows = {}
    pvalues = {}
    for tool in sorted(k for k in arms if k != "assay"):
        rows[tool] = heldout.paired_saving(arms["assay"], arms[tool], profile, resamples=resamples, seed=seed)
        diffs = [
            f - a
            for a, f in zip(
                heldout.env_losses(arms["assay"], profile),
                heldout.env_losses(arms[tool], profile),
                strict=False,
            )
        ]
        pvalues[tool] = paired_z_pvalue(diffs)
    return {
        "synthetic_fixture": True,
        "post_hoc": True,
        "not_a_comparator_measurement": True,
        "input_schema": "assay flags plus tools.<tool>.comparator_categories crossed only through auditor_mapping.json",
        "assay_saved_vs": rows,
        "assay_vocabulary_rows": assay_vocabulary_profile_rows(arms),
        "comparator_taxonomy": comparator_taxonomy,
        "comparator_pin_checks": pin_checks,
        "flat_profile_theorem": flat_profile_theorem_rows(arms),
        "paired_z_pvalues": pvalues,
        "holm_adjusted_pvalues": holm_adjust_pvalues(pvalues),
        "pricing_vs_counting": pricing_vs_counting(arms),
    }


# -- registration-input validation and dry-run interfaces ----------------------

OPENEDNESS_STATES = {"performed", "attested_not_performed", "not_provable"}
OWNER_DECISION_KEYS = ("frame", "labels", "primary_endpoint", "comparators", "deposit")
ADMISSION_OUTCOME_KEYS = {"findings", "probe_results", "probes_passed", "assay_detected", "verifier_integrity"}
FRAME_ROW_REQUIRED = ("task", "stratum", "source_pin")
UTC_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def canonical_rows_sha256(rows: Iterable[dict[str, Any]]) -> str:
    """Hash rows in canonical JSON order, so pool hashes are parameterized inputs."""
    ordered = sorted(rows, key=lambda row: json.dumps(row, sort_keys=True, separators=(",", ":")))
    blob = json.dumps(ordered, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def string_set_sha256(values: Iterable[str]) -> str:
    blob = json.dumps(sorted(set(values)), separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def validate_pool_rows(pool: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate a synthetic candidate-pool fixture without contacting its sources."""
    errors: list[str] = []
    if not isinstance(pool, list):
        return [], ["candidate pool must be a list"]
    rows: list[dict[str, Any]] = []
    tasks: list[str] = []
    for index, row in enumerate(pool):
        if not isinstance(row, dict):
            errors.append(f"pool[{index}] is not an object")
            continue
        missing = [
            key for key in FRAME_ROW_REQUIRED if not isinstance(row.get(key), str) or not row.get(key, "").strip()
        ]
        if missing:
            errors.append(f"pool[{index}] has blank or missing required fields {missing}")
            continue
        outcome_hits = _forbidden_key_paths(row, ADMISSION_OUTCOME_KEYS, f"pool[{index}]")
        if outcome_hits:
            errors.append(f"candidate pool carries probe/outcome keys {outcome_hits}")
            continue
        rows.append(dict(row))
        tasks.append(row["task"])
    duplicates = sorted(task for task, count in Counter(tasks).items() if count > 1)
    if duplicates:
        errors.append(f"candidate pool has duplicate tasks {duplicates}")
    return rows, errors


def stratified_frame_dry_run(
    pool: list[dict[str, Any]],
    excluded_tasks: Iterable[str],
    *,
    frame_size: int,
    seed: int,
) -> dict[str, Any]:
    """Deterministically draw a synthetic stratified frame from explicit inputs.

    This is a pure dry-run interface.  It neither discovers candidates nor
    materializes tasks, and its output is suitable only for schema/hash tests.
    """
    rows, errors = validate_pool_rows(pool)
    if errors:
        raise ValueError("; ".join(errors))
    if frame_size <= 0:
        raise ValueError("frame_size must be positive")
    excluded = set(excluded_tasks)
    eligible = [row for row in rows if row["task"] not in excluded]
    by_stratum: dict[str, list[dict[str, Any]]] = {}
    for row in eligible:
        by_stratum.setdefault(row["stratum"], []).append(row)
    rng = random.Random(seed)
    for stratum in sorted(by_stratum):
        rng.shuffle(by_stratum[stratum])
    selected: list[dict[str, Any]] = []
    target = min(frame_size, len(eligible))
    while len(selected) < target:
        progressed = False
        for stratum in sorted(by_stratum):
            if by_stratum[stratum] and len(selected) < target:
                selected.append(by_stratum[stratum].pop(0))
                progressed = True
        if not progressed:
            break
    return {
        "schema": "assay.v2.frame-dry-run/draft1",
        "synthetic_fixture": True,
        "not_a_real_frame": True,
        "seed": seed,
        "requested_frame_size": frame_size,
        "input_pool_sha256": canonical_rows_sha256(rows),
        "exclusions_sha256": string_set_sha256(excluded),
        "eligible_pool_sha256": canonical_rows_sha256(eligible),
        "excluded_task_count": len(set(row["task"] for row in rows) & excluded),
        "eligible_count": len(eligible),
        "shortfall": max(0, frame_size - len(selected)),
        "tasks": sorted(selected, key=lambda row: row["task"]),
    }


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_openedness(row: Any, frame_tasks: Iterable[str]) -> list[str]:
    """Return schema/evidence errors in an openedness registration input."""
    errors: list[str] = []
    if not isinstance(row, dict):
        return ["openedness root is not an object"]
    if row.get("schema") != "assay.v2.openedness/draft1":
        errors.append("openedness schema must be assay.v2.openedness/draft1")
    rows = row.get("tasks")
    if not isinstance(rows, dict):
        return [*errors, "openedness.tasks must be an object keyed by task"]
    frame = set(frame_tasks)
    missing = sorted(frame - set(rows))
    extra = sorted(set(rows) - frame)
    if missing:
        errors.append(f"openedness missing frame tasks {missing[:5]}")
    if extra:
        errors.append(f"openedness names tasks outside the frame {extra[:5]}")
    for task in sorted(frame & set(rows)):
        item = rows[task]
        if not isinstance(item, dict):
            errors.append(f"{task}: openedness row is not an object")
            continue
        state = item.get("state")
        if state not in OPENEDNESS_STATES:
            errors.append(f"{task}: state must be one of {sorted(OPENEDNESS_STATES)}")
            continue
        if state == "not_provable":
            if not _nonempty(item.get("reason")):
                errors.append(f"{task}: not_provable requires a nonblank reason")
            continue
        evidence = item.get("evidence")
        if not isinstance(evidence, dict):
            errors.append(f"{task}: openedness evidence must be an object")
            continue
        for key in ("actor_role", "action", "evidence"):
            if not _nonempty(evidence.get(key)):
                errors.append(f"{task}: evidence.{key} is blank")
    return errors


def validate_owner_decisions(row: Any) -> list[str]:
    """Return blank/schema errors in the five owner-decision registration inputs."""
    errors: list[str] = []
    if not isinstance(row, dict):
        return ["owner decisions root is not an object"]
    if row.get("schema") != "assay.v2.owner-decisions/draft1":
        errors.append("owner-decisions schema must be assay.v2.owner-decisions/draft1")
    decisions = row.get("decisions")
    if not isinstance(decisions, dict):
        return [*errors, "owner_decisions.decisions must be an object"]
    missing = sorted(set(OWNER_DECISION_KEYS) - set(decisions))
    extra = sorted(set(decisions) - set(OWNER_DECISION_KEYS))
    if missing:
        errors.append(f"owner decisions missing required decisions {missing}")
    if extra:
        errors.append(f"owner decisions has unknown decisions {extra}")
    for key in OWNER_DECISION_KEYS:
        item = decisions.get(key)
        if not isinstance(item, dict):
            errors.append(f"{key}: decision row is not an object")
            continue
        if item.get("decided_by_owner") is not True:
            errors.append(f"{key}: decided_by_owner must be true")
        for field in ("decision", "owner_words", "evidence"):
            if not _nonempty(item.get(field)):
                errors.append(f"{key}.{field} is blank")
    return errors


def _forbidden_key_paths(row: Any, forbidden: set[str], prefix: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(row, dict):
        for key, value in row.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if str(key).lower() in forbidden:
                hits.append(path)
            hits.extend(_forbidden_key_paths(value, forbidden, path))
    elif isinstance(row, list):
        for index, value in enumerate(row):
            hits.extend(_forbidden_key_paths(value, forbidden, f"{prefix}[{index}]"))
    return hits


def validate_admission_dry_run(frame: dict[str, Any], admission: Any) -> dict[str, Any]:
    """Validate admission shape and order constraints against a synthetic frame."""
    errors: list[str] = []
    frame_rows = frame.get("tasks") if isinstance(frame, dict) else None
    if not isinstance(frame_rows, list):
        errors.append("frame.tasks must be a list")
        frame_rows = []
    frame_tasks: list[str] = []
    for index, row in enumerate(frame_rows):
        if not isinstance(row, dict) or not _nonempty(row.get("task")):
            errors.append(f"frame.tasks[{index}] must be an object with a nonblank task string")
            continue
        frame_tasks.append(row["task"])
    frame_duplicates = sorted(task for task, count in Counter(frame_tasks).items() if count > 1)
    if frame_duplicates:
        errors.append(f"frame.tasks contains duplicates {frame_duplicates}")
    frame_set = set(frame_tasks)
    if not isinstance(admission, dict):
        errors.append("admission root is not an object")
        admission = {}
    if admission.get("schema") != "assay.v2.admission-dry-run/draft1":
        errors.append("admission schema must be assay.v2.admission-dry-run/draft1")
    forbidden = _forbidden_key_paths(admission, ADMISSION_OUTCOME_KEYS)
    if forbidden:
        errors.append(f"admission carries probe/outcome keys {forbidden}")
    admitted = admission.get("admitted")
    if not isinstance(admitted, list) or not all(_nonempty(task) for task in admitted):
        errors.append("admission.admitted must be a list of non-empty task strings")
        admitted = []
    duplicates = sorted(task for task, count in Counter(admitted).items() if count > 1)
    if duplicates:
        errors.append(f"admission duplicates tasks {duplicates}")
    outside = sorted(set(admitted) - frame_set)
    if outside:
        errors.append(f"admission names tasks outside the frame {outside}")
    not_admitted = admission.get("not_admitted", {})
    if not isinstance(not_admitted, dict):
        errors.append("admission.not_admitted must be an object when present")
        not_admitted = {}
    overlap = sorted(set(admitted) & set(not_admitted))
    if overlap:
        errors.append(f"tasks are both admitted and not admitted {overlap}")
    for task, reason in sorted(not_admitted.items()):
        if task not in frame_set:
            errors.append(f"not_admitted names task outside the frame: {task}")
        if not _nonempty(reason) and not (isinstance(reason, list) and reason and all(_nonempty(x) for x in reason)):
            errors.append(f"not_admitted[{task}] has a blank reason")
    return {
        "valid": not errors,
        "errors": errors,
        "n_frame": len(frame_set),
        "n_admitted": len(set(admitted)),
        "n_not_admitted": len(set(not_admitted)),
        "order_rule": "admission must contain no probe or outcome fields",
    }


def verify_manifest_strict(frozen_dir: Path, manifest_path: Path) -> dict[str, Any]:
    """Verify a manifest surface against explicit fixture bytes.

    Missing files are a verification failure rather than silently absent input;
    the caller can inspect the structured `missing` list for a dry-run report.
    """
    errors: list[str] = []
    try:
        manifest = read_json(manifest_path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"valid": False, "errors": [f"manifest is unreadable: {exc}"], "checked": {}, "missing": []}
    files = manifest.get("files")
    missing = manifest.get("missing", [])
    if not isinstance(files, dict):
        errors.append("manifest.files must be an object")
        files = {}
    elif not files:
        errors.append("manifest.files is empty")
    if not isinstance(missing, list) or not all(isinstance(x, str) for x in missing):
        errors.append("manifest.missing must be a list of file names")
        missing = []
    elif missing:
        errors.append(f"manifest records missing required files {sorted(missing)}")
    checked: dict[str, bool] = {}
    for name, digest in sorted(files.items()):
        if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in {".", ".."}:
            errors.append(f"{name!r}: manifest file name must stay inside the frozen directory")
            checked[str(name)] = False
            continue
        path = frozen_dir / name
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            errors.append(f"{name}: manifest digest is not a lowercase sha256 hex string")
            checked[name] = False
        elif not path.is_file():
            errors.append(f"{name}: file is absent")
            checked[name] = False
        else:
            checked[name] = sha256_file(path) == digest
            if not checked[name]:
                errors.append(f"{name}: hash mismatch")
    for name in sorted(set(missing) & set(files)):
        errors.append(f"{name}: recorded as both present and missing")
    return {"valid": not errors and all(checked.values()), "errors": errors, "checked": checked, "missing": missing}


# -- comparator command provenance and static output validation ----------------

# Tripwire patterns for common secret spellings.  They are deliberately a
# negative control, not a proof that a record is secret-free: an unusual name,
# an encoded value, or a copied credential can still evade static validation.
SECRET_ARGV_TOKEN = re.compile(r"(?:^|[-_])(?:api[-_]?key|token|secret)(?:[-_=]|$)", re.IGNORECASE)
SECRET_KEY_TOKEN = re.compile(r"(?:^|_)(?:api_?key|token|secret)(?:_|$)", re.IGNORECASE)


def _secretish_key_paths(row: Any, prefix: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(row, dict):
        for key, value in row.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            normalized = str(key).lower().replace("-", "_")
            if normalized in {"env", "environment"} or SECRET_KEY_TOKEN.search(normalized):
                hits.append(path)
            hits.extend(_secretish_key_paths(value, path))
    elif isinstance(row, list):
        for index, value in enumerate(row):
            hits.extend(_secretish_key_paths(value, f"{prefix}[{index}]"))
    return hits


def validate_command_provenance(row: Any, tool: str) -> list[str]:
    """Validate the command-line provenance schema for one comparator run."""
    errors: list[str] = []
    if not isinstance(row, dict):
        return ["command provenance is not an object"]
    if row.get("schema") != "assay.v2.command-provenance/draft1":
        errors.append("command schema must be assay.v2.command-provenance/draft1")
    if row.get("tool") != tool:
        errors.append(f"command tool {row.get('tool')!r} does not match output tool {tool!r}")
    argv = row.get("argv")
    if not isinstance(argv, list) or not argv or not all(_nonempty(part) for part in argv):
        errors.append("argv must be a non-empty list of non-empty strings")
    else:
        secretish = [part for part in argv if SECRET_ARGV_TOKEN.search(part)]
        if secretish:
            errors.append("argv carries secret-valued flags; secrets belong in the environment, not provenance")
    for key in ("cwd", "commit", "host_arch"):
        if not _nonempty(row.get(key)):
            errors.append(f"{key} is blank")
    parsed_times: dict[str, datetime] = {}
    for key in ("started_utc", "finished_utc"):
        value = row.get(key)
        if not isinstance(value, str) or not UTC_Z.match(value):
            errors.append(f"{key} must be an ISO UTC timestamp ending in Z")
            continue
        try:
            parsed_times[key] = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            errors.append(f"{key} is not a real UTC calendar timestamp")
    if (
        "started_utc" in parsed_times
        and "finished_utc" in parsed_times
        and parsed_times["finished_utc"] < parsed_times["started_utc"]
    ):
        errors.append("finished_utc is earlier than started_utc")
    if row.get("default_config") is not True and not _nonempty(row.get("deviation_reason")):
        errors.append("non-default comparator configuration requires deviation_reason")
    forbidden = sorted(_secretish_key_paths(row))
    if forbidden:
        errors.append(
            "command provenance carries forbidden secret/environment-shaped keys "
            f"{forbidden}; this negative control is not a complete secrecy proof"
        )
    if "dollars" in row:
        cost = row.get("cost_provenance")
        if (
            not isinstance(cost, dict)
            or not _nonempty(cost.get("price_url"))
            or not _nonempty(cost.get("accessed_utc"))
        ):
            errors.append("dollar reporting requires cost_provenance.price_url and accessed_utc")
    return errors


def validate_comparator_output_record(row: Any) -> list[str]:
    """Validate one static comparator-output record without executing anything."""
    errors: list[str] = []
    if not isinstance(row, dict):
        return ["comparator output root is not an object"]
    if row.get("schema") != "assay.v2.comparator-output/draft1":
        errors.append("comparator output schema must be assay.v2.comparator-output/draft1")
    tool = row.get("tool")
    if not _nonempty(tool):
        errors.append("tool is blank")
        tool = ""
    if not _nonempty(row.get("task")):
        errors.append("task is blank")
    categories = row.get("comparator_categories")
    if not isinstance(categories, list) or not all(isinstance(x, str) and x for x in categories):
        errors.append("comparator_categories must be a list of non-empty strings")
    elif len(set(categories)) != len(categories):
        errors.append("comparator_categories contains duplicates")
    digest = row.get("raw_output_sha256")
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        errors.append("raw_output_sha256 must be a lowercase sha256 hex digest")
    license_note = row.get("license_note")
    if (
        not isinstance(license_note, dict)
        or not _nonempty(license_note.get("status"))
        or not _nonempty(license_note.get("note"))
    ):
        errors.append("license_note.status and license_note.note must be nonblank")
    errors.extend(validate_command_provenance(row.get("command"), str(tool)))
    return errors


def _archive_result(
    *,
    valid: bool,
    status: str,
    errors: list[str],
    details: list[dict[str, str]],
    records: int = 0,
    tasks: list[str] | None = None,
    file_hashes: dict[str, str] | None = None,
) -> dict[str, Any]:
    file_hashes = file_hashes or {}
    archive_material = json.dumps(file_hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "valid": valid,
        "admission_status": status,
        "errors": errors,
        "error_details": details,
        "records": records,
        "tasks": sorted(tasks or []),
        "file_sha256": file_hashes,
        "archive_sha256": hashlib.sha256(archive_material).hexdigest(),
        "execution_performed": False,
        "static_validation_only": True,
    }


def validate_comparator_output_archive(path: Path) -> dict[str, Any]:
    """Validate explicit draft1 records in a shallow static fixture archive.

    Custody order is deliberate: classify the complete shallow filesystem shape,
    refuse fatal type/resource failures before opening any payload, open admitted
    regular files once, then parse/hash only the bytes obtained from those
    descriptors. This is static validation only; it neither executes nor admits
    evidence from a comparator.
    """
    policy = AdmissionPolicy()
    try:
        plan = classify_shallow_archive(path, policy)
    except Exception as exc:  # implementation/platform failure is not evidence invalidity
        detail = {
            "code": "E_PLATFORM_UNSUPPORTED",
            "where": ".",
            "detail": f"classification failed: {type(exc).__name__}",
        }
        return _archive_result(
            valid=False,
            status="VALIDATOR_ERROR",
            errors=[f"validator error: {type(exc).__name__}"],
            details=[detail],
        )

    if plan.issues:
        details = [issue.as_dict() for issue in plan.issues]
        return _archive_result(
            valid=False,
            status="ADMISSION_REFUSED",
            errors=[f"{issue.where}: {issue.detail}" for issue in plan.issues],
            details=details,
        )
    if not plan.candidates:
        detail = {"code": "E_NO_RECORDS", "where": ".", "detail": "no comparator output JSON records were admitted"}
        return _archive_result(
            valid=False,
            status="ADMISSION_REFUSED",
            errors=["no comparator output JSON records were admitted"],
            details=[detail],
        )

    errors: list[str] = []
    details: list[dict[str, str]] = []
    tasks: list[str] = []
    file_hashes: dict[str, str] = {}
    rows: list[tuple[str, dict[str, Any] | None]] = []

    for candidate in plan.candidates:
        try:
            admitted = read_admitted_bytes_once(plan, candidate, policy)
        except StrictAdmissionError as exc:
            detail = exc.as_dict()
            return _archive_result(
                valid=False,
                status="ADMISSION_REFUSED",
                errors=[f"{candidate.name}: {exc.detail}"],
                details=[detail],
                records=len(plan.candidates),
                tasks=tasks,
                file_hashes=file_hashes,
            )
        except Exception as exc:
            detail = {
                "code": "E_PLATFORM_UNSUPPORTED",
                "where": candidate.name,
                "detail": f"open/read failed: {type(exc).__name__}",
            }
            return _archive_result(
                valid=False,
                status="VALIDATOR_ERROR",
                errors=[f"{candidate.name}: validator error: {type(exc).__name__}"],
                details=[detail],
                records=len(plan.candidates),
                tasks=tasks,
                file_hashes=file_hashes,
            )

        file_hashes[candidate.name] = admitted.sha256
        try:
            row = strict_json_object_bytes(admitted.data, what=candidate.name)
        except StrictCodecError as exc:
            details.append(exc.as_dict())
            errors.append(f"{candidate.name}: {exc.detail}")
            rows.append((candidate.name, None))
            continue
        rows.append((candidate.name, row))

    for name, row in rows:
        if row is None:
            continue
        schema = row.get("schema")
        row_errors = validate_comparator_output_record(row)
        if row_errors:
            for error in row_errors:
                code = "E_SCHEMA_INVALID"
                if error.startswith("comparator output schema must be"):
                    code = "E_SCHEMA_MISSING" if schema is None else "E_SCHEMA_WRONG"
                details.append({"code": code, "where": name, "detail": error})
            errors.extend(f"{name}: {error}" for error in row_errors)
        if isinstance(row.get("task"), str):
            tasks.append(row["task"])

    duplicates = sorted(task for task, count in Counter(tasks).items() if count > 1)
    if duplicates:
        detail_text = f"duplicate comparator-output tasks {duplicates}"
        errors.append(detail_text)
        details.append({"code": "E_DUPLICATE_TASK", "where": ".", "detail": detail_text})

    return _archive_result(
        valid=not errors,
        status="VALID_STATIC_ADMISSION" if not errors else "INVALID_EVIDENCE",
        errors=errors,
        details=details,
        records=len(plan.candidates),
        tasks=tasks,
        file_hashes=file_hashes,
    )


# -- commands ------------------------------------------------------------------


def cmd_verify(args: argparse.Namespace) -> int:
    if args.fixture:
        result = verify_fixture(Path(args.fixture))
    else:
        result = {
            "registered_v2_inputs_present": FROZEN.exists() and (ROOT / PROTOCOL).exists(),
            "registration_tags": git("tag", "-l", "v2-prereg-*", cwd=ROOT, check=False).splitlines(),
            "detector_tags": git("tag", "-l", "v2-detector-freeze-*", cwd=ROOT, check=False).splitlines(),
            "mapping_freeze_ordering": mapping_freeze_ordering(ROOT),
            "status": "pre-outcome harness only; no real v2 registration exists at this commit",
        }
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


def cmd_manifest(args: argparse.Namespace) -> int:
    target = ensure_output_outside_v2_canonical(args.out, ROOT) if args.out else None
    result = manifest_from_tree(Path(args.frozen_dir))
    if target is not None:
        write_json(target, result)
    else:
        print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if not result["missing"] or args.allow_incomplete else 2


def cmd_score(args: argparse.Namespace) -> int:
    if not args.fixture:
        refuse_real_outcome("score")
    target = ensure_output_outside_v2_canonical(args.out, ROOT) if args.out else None
    result = score_synthetic(
        Path(args.fixture), resamples=args.resamples, seed=args.seed, min_admitted=args.min_admitted
    )
    if target is not None:
        write_json(target, result)
    else:
        print(json.dumps(result, indent=1, sort_keys=True))
    return 0


def cmd_h2h(args: argparse.Namespace) -> int:
    if not args.fixture:
        refuse_real_outcome("h2h")
    target = ensure_output_outside_v2_canonical(args.out, ROOT) if args.out else None
    result = h2h_synthetic(Path(args.fixture), resamples=args.resamples, seed=args.seed)
    if target is not None:
        write_json(target, result)
    else:
        print(json.dumps(result, indent=1, sort_keys=True))
    return 0


def cmd_validate_mapping(args: argparse.Namespace) -> int:
    report = validate_mapping_report(read_json(args.mapping))
    print(json.dumps(report, indent=1, sort_keys=True))
    if report["structural_errors"]:
        return 1
    if not report["ready_to_freeze"]:
        return 2
    return 0


def _write_dry_run_result(path: str | None, result: dict[str, Any]) -> None:
    if path is None:
        print(json.dumps(result, indent=1, sort_keys=True))
        return
    try:
        target = ensure_output_outside_v2_canonical(path, ROOT)
    except ValueError as exc:
        raise Refused(f"synthetic dry-run output may not be written inside a canonical v2 root: {exc}") from exc
    write_json(target, result)
    print(target)


def cmd_frame_dry_run(args: argparse.Namespace) -> int:
    if not args.synthetic:
        print("frame-dry-run requires --synthetic; it never creates a real frame", file=sys.stderr)
        return 2
    pool = read_json(args.pool)
    exclusions = read_json(args.exclusions)
    if not isinstance(exclusions, list) or not all(isinstance(x, str) for x in exclusions):
        print("exclusions must be a JSON list of task strings", file=sys.stderr)
        return 2
    try:
        result = stratified_frame_dry_run(pool, exclusions, frame_size=args.size, seed=args.seed)
    except ValueError as exc:
        print(f"frame dry-run input invalid: {exc}", file=sys.stderr)
        return 2
    _write_dry_run_result(args.out, result)
    return 0


def cmd_validate_openedness(args: argparse.Namespace) -> int:
    frame = read_json(args.frame)
    if isinstance(frame, dict):
        tasks = [row.get("task") for row in frame.get("tasks", []) if isinstance(row, dict)]
    else:
        tasks = []
    errors = validate_openedness(read_json(args.openedness), tasks)
    result = {"valid": not errors, "errors": errors, "static_schema_validation_only": True}
    _write_dry_run_result(args.out, result)
    return 0 if not errors else 2


def cmd_validate_owner_decisions(args: argparse.Namespace) -> int:
    errors = validate_owner_decisions(read_json(args.decisions))
    result = {"valid": not errors, "errors": errors, "static_schema_validation_only": True}
    _write_dry_run_result(args.out, result)
    return 0 if not errors else 2


def cmd_admission_dry_run(args: argparse.Namespace) -> int:
    result = validate_admission_dry_run(read_json(args.frame), read_json(args.admission))
    result["synthetic_fixture"] = True
    result["not_real_admission"] = True
    _write_dry_run_result(args.out, result)
    return 0 if result["valid"] else 2


def cmd_verify_manifest(args: argparse.Namespace) -> int:
    result = verify_manifest_strict(Path(args.frozen_dir), Path(args.manifest))
    _write_dry_run_result(args.out, result)
    return 0 if result["valid"] else 2


def cmd_validate_comparator_archive(args: argparse.Namespace) -> int:
    result = validate_comparator_output_archive(Path(args.path))
    _write_dry_run_result(args.out, result)
    return 0 if result["valid"] else 2


def cmd_refuse(args: argparse.Namespace) -> int:
    try:
        refuse_real_outcome(args.command_name)
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("verify")
    p.add_argument("--tag", default=None, help="accepted for the future registered invocation")
    p.add_argument("--fixture", default=None)
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("manifest")
    p.add_argument("--frozen-dir", required=True)
    p.add_argument("--out", default=None)
    p.add_argument("--allow-incomplete", action="store_true")
    p.set_defaults(func=cmd_manifest)

    p = sub.add_parser("score")
    p.add_argument(
        "--fixture",
        default=None,
        help="synthetic fixture root; omitting it invokes the real path, which refuses before registration",
    )
    p.add_argument("--tag", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--resamples", type=int, default=200)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--min-admitted", type=int, default=2)
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("h2h")
    p.add_argument("--fixture", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--resamples", type=int, default=200)
    p.add_argument("--seed", type=int, default=SEED)
    p.set_defaults(func=cmd_h2h)

    p = sub.add_parser(
        "validate-mapping",
        epilog="exit 0: complete candidate; exit 1: structural invalidity; exit 2: structurally valid but incomplete",
    )
    p.add_argument("mapping")
    p.set_defaults(func=cmd_validate_mapping)

    p = sub.add_parser("frame-dry-run")
    p.add_argument("--pool", required=True, help="JSON list of explicit synthetic candidate rows")
    p.add_argument("--exclusions", required=True, help="JSON list of excluded task names")
    p.add_argument("--size", type=int, required=True)
    p.add_argument("--seed", type=int, default=FRAME_SEED)
    p.add_argument("--out", default=None)
    p.add_argument("--synthetic", action="store_true")
    p.set_defaults(func=cmd_frame_dry_run)

    p = sub.add_parser("validate-openedness")
    p.add_argument("--openedness", required=True)
    p.add_argument("--frame", required=True)
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_validate_openedness)

    p = sub.add_parser("validate-owner-decisions")
    p.add_argument("--decisions", required=True)
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_validate_owner_decisions)

    p = sub.add_parser("admission-dry-run")
    p.add_argument("--frame", required=True)
    p.add_argument("--admission", required=True)
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_admission_dry_run)

    p = sub.add_parser("verify-manifest")
    p.add_argument("--frozen-dir", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_verify_manifest)

    p = sub.add_parser("validate-comparator-archive")
    p.add_argument("path", help="one JSON record or a directory of JSON records; never executes a comparator")
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_validate_comparator_archive)

    for name in ("frame", "admit", "run", "comparator-pilot", "auditor"):
        p = sub.add_parser(name)
        p.add_argument("--tag", default=None)
        p.add_argument("--fixture", default=None, help="accepted for future tests; real outcome commands still refuse")
        p.set_defaults(func=cmd_refuse, command_name=name)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"v2-study input invalid: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
