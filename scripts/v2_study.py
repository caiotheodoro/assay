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
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from assay import heldout  # noqa: E402
from assay.costs import load  # noqa: E402
from assay.metrics import ArmResult, Outcome  # noqa: E402
from assay.types import DEFAULT_SEVERITY, DefectClass  # noqa: E402

from _harness import git, is_ancestor, read_json, sha256_file, write_json  # noqa: E402

OUT = ROOT / "results" / "v2"
FROZEN = OUT / "frozen"
PROTOCOL = "docs/PRE-REGISTRATION-V2.md"
FROZEN_PATHS = [
    "src/assay", "scripts/v2_study.py", "scripts/v2_power.py",
    "results/v2/frozen", PROTOCOL, "pyproject.toml", "uv.lock",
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


def one_run_record_guard(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Validate that task names are unique and records carry creation provenance."""
    tasks = [r.get("task") or r.get("env") or r.get("task_id") for r in records]
    dup = sorted(t for t, n in Counter(tasks).items() if t is not None and n > 1)
    missing = [t for t, r in zip(tasks, records) if not r.get("_run")]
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
    return {"fixture": str(fixture), "required_present": present, "manifest_ok": manifest_ok, "file_hashes_match": detail}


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
    runs = {p.stem: read_json(p) for p in sorted((fixture / "runs").glob("*.json"))} if (fixture / "runs").exists() else {}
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
    """Bidirectional mapping validation; null is allowed only with a reason."""
    errors: list[str] = []
    classes = {c.value for c in DefectClass}
    c2a = mapping.get("comparator_to_assay")
    a2c = mapping.get("assay_to_comparator")
    if not isinstance(c2a, dict):
        errors.append("missing comparator_to_assay")
    if not isinstance(a2c, dict):
        errors.append("missing assay_to_comparator")
    if isinstance(c2a, dict):
        for tool, entries in c2a.items():
            if not isinstance(entries, dict) or not entries:
                errors.append(f"{tool}: no comparator taxonomy entries")
                continue
            for category, row in entries.items():
                if not isinstance(row, dict):
                    errors.append(f"{tool}/{category}: row is not an object")
                    continue
                mapped = row.get("assay_classes", "missing")
                reason = row.get("reason")
                if mapped in (None, []) and not reason:
                    errors.append(f"{tool}/{category}: null/empty mapping lacks a reason")
                if mapped not in (None, []):
                    unknown = sorted(set(mapped) - classes)
                    if unknown:
                        errors.append(f"{tool}/{category}: unknown Assay classes {unknown}")
    if isinstance(a2c, dict):
        missing_classes = sorted(classes - set(a2c))
        if missing_classes:
            errors.append(f"assay_to_comparator missing classes {missing_classes}")
        for cls, row in (a2c or {}).items():
            if cls not in classes:
                errors.append(f"unknown Assay class key {cls}")
            if not isinstance(row, dict) or not row:
                errors.append(f"{cls}: no comparator direction entries")
                continue
            for tool, entry in row.items():
                if entry in (None, [], {}) and not (isinstance(entry, dict) and entry.get("reason")):
                    errors.append(f"{cls}/{tool}: null comparator mapping lacks a reason")
    sev = mapping.get("severity_rules")
    if not isinstance(sev, dict) or not sev:
        errors.append("missing severity_rules")
    pins = mapping.get("pins")
    if not isinstance(pins, dict) or not pins:
        errors.append("missing pins")
    return errors


def env_error_count(outcome: Outcome) -> int:
    return len(outcome.missed) + len(outcome.unchecked) + len(outcome.spurious)


def pricing_vs_counting(arms: dict[str, ArmResult]) -> list[dict[str, Any]]:
    """Environments where fewer errors do not mean lower research-run loss."""
    flat, rr = load("flat"), load("research-run")
    rows: list[dict[str, Any]] = []
    if not arms:
        return rows
    first = next(iter(arms.values()))
    for i, outcome in enumerate(first.outcomes):
        per = {}
        for name, arm in arms.items():
            o = arm.outcomes[i]
            per[name] = (float(env_error_count(o)), float(ArmResult(name, [o]).expected_loss(rr)))
        by_count = min(per, key=lambda k: (per[k][0], k))
        by_price = min(per, key=lambda k: (per[k][1], k))
        if per[by_count][0] < per[by_price][0] and per[by_price][1] < per[by_count][1]:
            rows.append({
                "env": outcome.env_id,
                "fewer_errors": by_count,
                "lower_loss": by_price,
                "errors": {k: v[0] for k, v in per.items()},
                "loss_research_run": {k: v[1] for k, v in per.items()},
            })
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


def comparator_outcomes_from_flags(truth: dict[str, frozenset[DefectClass]], flags: dict[str, Iterable[str]], arm: str) -> ArmResult:
    return ArmResult(arm, [Outcome(env, truth[env], _classes(flags.get(env, []))) for env in sorted(truth)])


def h2h_synthetic(fixture: Path, resamples: int = 200, seed: int = SEED) -> dict[str, Any]:
    """Toy comparator scoring primitive, explicitly not a comparator outcome."""
    data = load_synthetic_fixture(fixture)
    truth = {t: data["truth"][t] for t in sorted(data["admission"].get("admitted", []))}
    comp = read_json(fixture / "comparator_flags.json")
    profile = load("research-run")
    arms = {"assay": comparator_outcomes_from_flags(truth, comp.get("assay", {}), "assay")}
    for tool in sorted(k for k in comp if k != "assay"):
        arms[tool] = comparator_outcomes_from_flags(truth, comp[tool], tool)
    rows = {}
    pvalues = {}
    for tool in sorted(k for k in arms if k != "assay"):
        rows[tool] = heldout.paired_saving(arms["assay"], arms[tool], profile, resamples=resamples, seed=seed)
        diffs = [f - a for a, f in zip(heldout.env_losses(arms["assay"], profile), heldout.env_losses(arms[tool], profile))]
        pvalues[tool] = paired_z_pvalue(diffs)
    return {
        "synthetic_fixture": True,
        "post_hoc": True,
        "not_a_comparator_measurement": True,
        "assay_saved_vs": rows,
        "paired_z_pvalues": pvalues,
        "holm_adjusted_pvalues": holm_adjust_pvalues(pvalues),
        "pricing_vs_counting": pricing_vs_counting(arms),
    }


# -- commands ------------------------------------------------------------------


def cmd_verify(args: argparse.Namespace) -> int:
    if args.fixture:
        result = verify_fixture(Path(args.fixture))
    else:
        result = {
            "registered_v2_inputs_present": FROZEN.exists() and (ROOT / PROTOCOL).exists(),
            "registration_tags": git("tag", "-l", "v2-prereg-*", cwd=ROOT, check=False).splitlines(),
            "detector_tags": git("tag", "-l", "v2-detector-freeze-*", cwd=ROOT, check=False).splitlines(),
            "status": "pre-outcome harness only; no real v2 registration exists at this commit",
        }
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


def cmd_manifest(args: argparse.Namespace) -> int:
    result = manifest_from_tree(Path(args.frozen_dir))
    if args.out:
        write_json(args.out, result)
    else:
        print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if not result["missing"] or args.allow_incomplete else 2


def cmd_score(args: argparse.Namespace) -> int:
    if not args.fixture:
        refuse_real_outcome("score")
    result = score_synthetic(Path(args.fixture), resamples=args.resamples, seed=args.seed, min_admitted=args.min_admitted)
    if args.out:
        write_json(args.out, result)
    else:
        print(json.dumps(result, indent=1, sort_keys=True))
    return 0


def cmd_h2h(args: argparse.Namespace) -> int:
    if not args.fixture:
        refuse_real_outcome("h2h")
    result = h2h_synthetic(Path(args.fixture), resamples=args.resamples, seed=args.seed)
    if args.out:
        write_json(args.out, result)
    else:
        print(json.dumps(result, indent=1, sort_keys=True))
    return 0


def cmd_validate_mapping(args: argparse.Namespace) -> int:
    errors = validate_mapping(read_json(args.mapping))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("mapping validates")
    return 0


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
    p.add_argument("--fixture", default=None, help="synthetic fixture root; omitting it invokes the real path, which refuses before registration")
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

    p = sub.add_parser("validate-mapping")
    p.add_argument("mapping")
    p.set_defaults(func=cmd_validate_mapping)

    for name in ("frame", "admit", "run", "comparator-pilot", "auditor"):
        p = sub.add_parser(name)
        p.add_argument("--tag", default=None)
        p.add_argument("--fixture", default=None, help="accepted for future tests; real outcome commands still refuse")
        p.set_defaults(func=cmd_refuse, command_name=name)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
