"""Safe scratch-output scorer interface for the future registered v2 run.

This module is pre-registration machinery, not the v2 study.  It defines the
strict evidence layout and deterministic recomputation path that a future
registered scorer can use, while every current proof remains synthetic.  The
CLI writes caller-selected scratch outputs only: it refuses to write inside
the evidence root or inside the canonical ``results/v2`` evidence tree.  In
this unregistered repository, real-mode scoring always refuses before reading
the candidate evidence as an outcome: this branch has no honest way to verify
the required owner, signed-tag, and external-deposit registration proof, and
it does not pretend that a shallow tag-shaped object is one.  Tests must pass
``--allow-synthetic`` and the resulting artifact is marked as a synthetic
fixture.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import sha256_file, write_json  # noqa: E402

from assay import heldout  # noqa: E402
from assay.costs import all_profiles  # noqa: E402
from assay.metrics import ArmResult, Outcome  # noqa: E402
from assay.types import DEFAULT_SEVERITY, DefectClass  # noqa: E402

CANONICAL_EVIDENCE = ROOT / "results" / "v2"
CANONICAL_LABEL_EVIDENCE = ROOT / "results" / "v2_labels"
PROTOCOL = ROOT / "docs/PRE-REGISTRATION-V2.md"
SCHEMAS = {
    "admission": "assay.v2.admission/draft1",
    "frame": "assay.v2.frame/draft1",
    "floors": "assay.v2.floors/draft1",
    "labels": "assay.v2.labels/draft1",
    "run": "assay.v2.run-record/draft1",
    "score": "assay.v2.score/draft1",
}
FLOOR_NAMES = (
    "flag_nothing",
    "flag_everything",
    "transferred_constant_floor",
    "transferred_flag_present",
    "prevalence_floor_loo",
)
CORE_FROZEN_FILES = ("frame.json", "floors.json", "labels.json")
FROZEN_LAYOUT_FILES = frozenset((*CORE_FROZEN_FILES, "manifest.json"))
ROOT_LAYOUT_ENTRIES = frozenset(("admission.json", "frozen", "runs", "score.json"))
FORBIDDEN_ADMISSION_KEYS = {"findings", "probe_results", "probes_passed", "assay_detected", "run_records"}


class InputRefused(ValueError):
    """Input evidence is absent, malformed, inconsistent, or out of schema."""


class OutputRefused(ValueError):
    """The requested output is not a safe scratch output."""


class Refused(RuntimeError):
    """Real-mode scoring was requested before registration preconditions exist."""


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _resolved(path: Path) -> Path:
    return path.expanduser().resolve()


def ensure_safe_output(path: Path, evidence_root: Path) -> Path:
    """Resolve *path* after proving it cannot overwrite v2 evidence.

    The canonical-tree refusal is unconditional in this pre-registration
    harness.  A future registered integration may deliberately write evidence
    through a different writer, but this scorer never does.
    """

    out = _resolved(path)
    evidence = _resolved(evidence_root)
    canonical = _resolved(CANONICAL_EVIDENCE)
    canonical_labels = _resolved(CANONICAL_LABEL_EVIDENCE)
    if out == evidence or _inside(out, evidence):
        raise OutputRefused(f"output {out} is inside the evidence root {evidence}")
    for forbidden in (canonical, canonical_labels):
        if out == forbidden or _inside(out, forbidden):
            raise OutputRefused(f"output {out} is inside canonical evidence tree {forbidden}")
    return out


def require_scoring_mode(evidence_root: Path, allow_synthetic: bool) -> bool:
    """Return whether the output must be marked synthetic, or refuse.

    This prefreeze branch deliberately has no real-mode admission path.  The
    repository's v2 design requires owner decisions and predictions, a signed
    registration tag, and an external deposit whose clock is independent of
    git history.  No trusted owner key or deposit verifier exists in these
    bytes, so checking that a ``v2-prereg-*`` tag-shaped object exists would be
    forgery admission rather than proof.  A future registered integration must
    implement that proof model through the governance path before real-mode
    scoring can return ``False`` here.
    """

    del evidence_root  # real-mode admission never inspects candidate evidence first
    if allow_synthetic:
        return True
    raise Refused(
        "v2 scoring refuses real-mode input in this prefreeze harness: owner/signed/deposited "
        "registration proof is absent and cannot be admitted by this branch; use --allow-synthetic "
        "only for explicit fixtures"
    )


def canonical_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode("utf-8")


def _read_object(path: Path, what: str) -> dict[str, Any]:
    if not path.is_file():
        raise InputRefused(f"{what} is absent: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputRefused(f"{what} is not readable JSON: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputRefused(f"{what} is not a JSON object: {path}")
    return value


def _require_schema(row: dict[str, Any], kind: str, path: Path) -> None:
    if row.get("schema") != SCHEMAS[kind]:
        raise InputRefused(f"{path}: schema must be {SCHEMAS[kind]!r}")


def _require_string_list(value: Any, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(x, str) and x for x in value):
        raise InputRefused(f"{where} must be a list of non-empty strings")
    if len(set(value)) != len(value):
        raise InputRefused(f"{where} contains duplicates")
    return list(value)


def _require_hex(value: Any, where: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise InputRefused(f"{where} must be a lowercase sha256 hex digest")
    return value


def _classes(values: list[str], where: str) -> frozenset[DefectClass]:
    names = _require_string_list(values, where)
    try:
        return frozenset(DefectClass(v) for v in names)
    except ValueError as exc:
        raise InputRefused(f"{where} names an unknown defect class: {exc}") from exc


def _validate_admission(path: Path) -> tuple[dict[str, Any], list[str]]:
    row = _read_object(path, "admission")
    _require_schema(row, "admission", path)
    forbidden = sorted(FORBIDDEN_ADMISSION_KEYS & set(row))
    if forbidden:
        raise InputRefused(f"{path}: admission carries probe/outcome keys {forbidden}; admission must precede runs")
    admitted = _require_string_list(row.get("admitted"), f"{path}.admitted")
    for key in ("frame_sha256", "floors_sha256", "labels_sha256"):
        _require_hex(row.get(key), f"{path}.{key}")
    if "not_admitted" in row and not isinstance(row["not_admitted"], dict):
        raise InputRefused(f"{path}.not_admitted must be an object when present")
    return row, admitted


def _validate_frame(path: Path) -> tuple[dict[str, Any], list[str]]:
    row = _read_object(path, "frozen frame")
    _require_schema(row, "frame", path)
    tasks_raw = row.get("tasks")
    if not isinstance(tasks_raw, list):
        raise InputRefused(f"{path}.tasks must be a list")
    tasks: list[str] = []
    for index, item in enumerate(tasks_raw):
        if not isinstance(item, dict) or not isinstance(item.get("task"), str) or not item["task"]:
            raise InputRefused(f"{path}.tasks[{index}] must be an object with a non-empty task string")
        tasks.append(item["task"])
    if len(set(tasks)) != len(tasks):
        raise InputRefused(f"{path}.tasks contains duplicate task names")
    return row, tasks


def _validate_labels(path: Path) -> dict[str, frozenset[DefectClass]]:
    row = _read_object(path, "frozen labels")
    _require_schema(row, "labels", path)
    truth_raw = row.get("truth")
    if not isinstance(truth_raw, dict):
        raise InputRefused(f"{path}.truth must be an object")
    truth: dict[str, frozenset[DefectClass]] = {}
    for task, values in truth_raw.items():
        if not isinstance(task, str) or not task:
            raise InputRefused(f"{path}.truth has a blank or non-string task key")
        truth[task] = _classes(values, f"{path}.truth[{task!r}]")
    return truth


def _validate_floors(path: Path) -> dict[str, frozenset[DefectClass]]:
    row = _read_object(path, "frozen floors")
    _require_schema(row, "floors", path)
    out = {}
    for key in ("transferred_constant_floor", "transferred_flag_present"):
        out[key] = _classes(row.get(key), f"{path}.{key}")
    return out


def _validate_manifest(path: Path, actual_hashes: dict[str, str]) -> None:
    row = _read_object(path, "frozen manifest")
    files = row.get("files")
    if not isinstance(files, dict):
        raise InputRefused(f"{path}.files must be an object")
    missing = row.get("missing", [])
    if not isinstance(missing, list):
        raise InputRefused(f"{path}.missing must be a list when present")
    if missing:
        raise InputRefused(
            f"{path}: manifest records missing entries although strict frozen bytes are present {sorted(missing)}"
        )
    expected_names = set(actual_hashes)
    recorded_names = set(files)
    unexpected = sorted(recorded_names - expected_names)
    absent = sorted(expected_names - recorded_names)
    if unexpected:
        raise InputRefused(f"{path}: manifest records unexpected entries {unexpected}")
    if absent:
        raise InputRefused(f"{path}: manifest omits core evidence entries {absent}")
    for name, digest in actual_hashes.items():
        recorded = files.get(name)
        _require_hex(recorded, f"{path}.files[{name!r}]")
        if recorded != digest:
            raise InputRefused(f"{path}: manifest hash for {name} does not match the frozen bytes")
        if name in missing:
            raise InputRefused(f"{path}: manifest simultaneously records {name} present and missing")


def _validate_run(path: Path, task_name: str) -> dict[str, Any]:
    row = _read_object(path, f"run record {task_name}")
    _require_schema(row, "run", path)
    if row.get("task") != task_name:
        raise InputRefused(f"{path}: filename task {task_name!r} does not match record task {row.get('task')!r}")
    if not isinstance(row.get("status"), str) or not row["status"]:
        raise InputRefused(f"{path}.status must be a non-empty string")
    findings = row.get("findings")
    if not isinstance(findings, list):
        raise InputRefused(f"{path}.findings must be a list")
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            raise InputRefused(f"{path}.findings[{index}] must be an object")
        defect = finding.get("defect")
        if not isinstance(defect, str):
            raise InputRefused(f"{path}.findings[{index}].defect must be a string")
        try:
            DefectClass(defect)
        except ValueError as exc:
            raise InputRefused(f"{path}.findings[{index}] names unknown defect class {defect!r}") from exc
    run = row.get("_run")
    if not isinstance(run, dict):
        raise InputRefused(f"{path}._run must be an object carrying provenance and hash bindings")
    for key in ("tag_commit", "head"):
        if not isinstance(run.get(key), str) or not run[key]:
            raise InputRefused(f"{path}._run.{key} must be a non-empty string")
    for key in ("frame_sha256", "floors_sha256", "labels_sha256", "admission_sha256"):
        _require_hex(run.get(key), f"{path}._run.{key}")
    return row


def load_evidence(evidence_root: Path) -> dict[str, Any]:
    """Load the strict draft evidence layout, refusing malformed input."""

    root = _resolved(evidence_root)
    if not root.is_dir():
        raise InputRefused(f"evidence root is absent or not a directory: {root}")
    unexpected_root = sorted(entry.name for entry in root.iterdir() if entry.name not in ROOT_LAYOUT_ENTRIES)
    if unexpected_root:
        raise InputRefused(f"unexpected entries in evidence root: {unexpected_root}")

    frozen = root / "frozen"
    if not frozen.is_dir():
        raise InputRefused(f"frozen evidence path is absent or not a directory: {frozen}")
    unexpected_frozen = sorted(entry.name for entry in frozen.iterdir() if entry.name not in FROZEN_LAYOUT_FILES)
    if unexpected_frozen:
        raise InputRefused(f"unexpected entries in frozen evidence: {unexpected_frozen}")

    admission_path = root / "admission.json"
    frame_path = frozen / "frame.json"
    floors_path = frozen / "floors.json"
    labels_path = frozen / "labels.json"
    manifest_path = frozen / "manifest.json"

    admission, admitted = _validate_admission(admission_path)
    _, frame_tasks = _validate_frame(frame_path)
    truth = _validate_labels(labels_path)
    floors = _validate_floors(floors_path)

    actual_hashes = {name: sha256_file(frozen / name) for name in CORE_FROZEN_FILES}
    _validate_manifest(manifest_path, actual_hashes)
    binding_keys = {"frame.json": "frame_sha256", "floors.json": "floors_sha256", "labels.json": "labels_sha256"}
    for name, key in binding_keys.items():
        if admission[key] != actual_hashes[name]:
            raise InputRefused(f"admission {key} does not match frozen/{name}")

    frame_set = set(frame_tasks)
    admitted_set = set(admitted)
    if not admitted_set <= frame_set:
        raise InputRefused(f"admitted tasks are absent from the frozen frame: {sorted(admitted_set - frame_set)}")
    if set(truth) != frame_set:
        missing = sorted(frame_set - set(truth))
        extra = sorted(set(truth) - frame_set)
        raise InputRefused(
            f"frozen label grid does not exactly cover the frame: missing={missing[:5]} extra={extra[:5]}"
        )

    runs_root = root / "runs"
    records: dict[str, dict[str, Any]] = {}
    record_hashes: dict[str, str] = {}
    duplicate_tasks: list[str] = []
    if runs_root.exists():
        if not runs_root.is_dir():
            raise InputRefused(f"runs path exists but is not a directory: {runs_root}")
        paths = sorted(p for p in runs_root.rglob("*") if p.is_file())
        for path in paths:
            if path.suffix != ".json":
                raise InputRefused(f"unexpected non-JSON file in run evidence: {path}")
            task_name = path.relative_to(runs_root).with_suffix("").as_posix()
            record = _validate_run(path, task_name)
            logical_task = record["task"]
            if logical_task in records:
                duplicate_tasks.append(logical_task)
            records[logical_task] = record
            record_hashes[path.relative_to(root).as_posix()] = sha256_file(path)
    if duplicate_tasks:
        raise InputRefused(f"duplicate logical run records are refused: {sorted(set(duplicate_tasks))}")

    extra_runs = sorted(set(records) - admitted_set)
    if extra_runs:
        raise InputRefused(f"run records exist for tasks not admitted first: {extra_runs}")

    admission_hash = hashlib.sha256(admission_path.read_bytes()).hexdigest()
    for task, record in records.items():
        run = record["_run"]
        for key, expected in (
            ("frame_sha256", actual_hashes["frame.json"]),
            ("floors_sha256", actual_hashes["floors.json"]),
            ("labels_sha256", actual_hashes["labels.json"]),
            ("admission_sha256", admission_hash),
        ):
            if run[key] != expected:
                raise InputRefused(f"run record {task}: _run.{key} does not match the committed input evidence")

    return {
        "root": root,
        "admission": admission,
        "admitted": admitted,
        "frame_tasks": frame_tasks,
        "truth": truth,
        "floors": floors,
        "records": records,
        "input_hashes": {
            "admission.json": admission_hash,
            "frozen/frame.json": actual_hashes["frame.json"],
            "frozen/floors.json": actual_hashes["floors.json"],
            "frozen/labels.json": actual_hashes["labels.json"],
            "runs": dict(sorted(record_hashes.items())),
        },
    }


def write_run_record_once(path: Path, record: dict[str, Any], *, allow_canonical_evidence: bool = False) -> None:
    """Write one run record with create-new semantics, never overwriting.

    The default refuses the canonical v2 evidence tree because this repository
    is pre-registration.  The flag exists only so a later lawful integration can
    make an explicit choice after its registered preconditions exist; no CLI in
    this harness exposes it.
    """

    target = _resolved(path)
    if not allow_canonical_evidence and _inside(target, _resolved(CANONICAL_EVIDENCE)):
        raise OutputRefused("prefreeze harness never writes canonical v2 run evidence")
    if not isinstance(record, dict) or not isinstance(record.get("task"), str) or not record["task"]:
        raise InputRefused("run record must be an object with a non-empty task string")
    try:
        with target.open("x", encoding="utf-8") as handle:
            handle.write(canonical_json_bytes(record).decode("utf-8"))
    except FileExistsError:
        raise FileExistsError(f"run record already exists and will not be overwritten: {target}") from None


def prevalence_loo_flags(truth: dict[str, frozenset[DefectClass]], profile) -> dict[str, frozenset[DefectClass]]:
    envs = sorted(truth)
    n = len(envs)
    counts = {d: sum(1 for e in envs if d in truth[e]) for d in DefectClass}
    out = {}
    for env in envs:
        flags = set()
        for defect in DefectClass:
            if n <= 1:
                continue
            prevalence = (counts[defect] - (1 if defect in truth[env] else 0)) / (n - 1)
            miss = profile.cost_of_miss(DEFAULT_SEVERITY[defect])
            if prevalence * miss > (1 - prevalence) * profile.false_alarm:
                flags.add(defect)
        out[env] = frozenset(flags)
    return out


def score_evidence(
    evidence_root: Path,
    *,
    resamples: int = 10_000,
    seed: int = 11,
    min_admitted: int = 55,
    synthetic_fixture: bool,
) -> dict[str, Any]:
    """Compute the deterministic draft score artifact from validated evidence."""

    if resamples <= 0:
        raise InputRefused("resamples must be positive")
    data = load_evidence(evidence_root)
    admitted = list(data["admitted"])
    truth: dict[str, frozenset[DefectClass]] = data["truth"]
    records: dict[str, dict[str, Any]] = data["records"]

    missing = sorted(t for t in admitted if t not in records)
    not_swept = sorted(t for t in admitted if t in records and records[t]["status"] != heldout.ADMITTED_STATUS)
    complete = not missing and not not_swept

    assay = ArmResult("assay", [heldout.assay_outcome(task, truth[task], records.get(task)) for task in admitted])
    constant_flags = {
        "flag_nothing": frozenset(),
        "flag_everything": frozenset(DefectClass),
        "transferred_constant_floor": data["floors"]["transferred_constant_floor"],
        "transferred_flag_present": data["floors"]["transferred_flag_present"],
    }

    profiles: dict[str, Any] = {}
    for profile_name, profile in sorted(all_profiles().items()):
        rows: dict[str, Any] = {}
        losses = {"assay": round(assay.expected_loss(profile), 4)}
        for floor_name, flags in constant_flags.items():
            floor = heldout.constant_arm(floor_name, admitted, truth, flags)
            losses[floor_name] = round(floor.expected_loss(profile), 4)
            rows[floor_name] = heldout.paired_saving(assay, floor, profile, resamples=resamples, seed=seed)
        loo_flags = prevalence_loo_flags({task: truth[task] for task in admitted}, profile)
        loo = ArmResult(
            "prevalence_floor_loo",
            [Outcome(task, truth[task], loo_flags[task]) for task in admitted],
        )
        losses["prevalence_floor_loo"] = round(loo.expected_loss(profile), 4)
        rows["prevalence_floor_loo"] = heldout.paired_saving(assay, loo, profile, resamples=resamples, seed=seed)
        profiles[profile_name] = {"loss": losses, "assay_saved_vs": rows}

    research_rows = profiles["research-run"]["assay_saved_vs"]
    if not complete:
        verdict = "INCOMPLETE"
    elif len(admitted) < min_admitted:
        verdict = "UNDERPOWERED"
    elif all(row["ci95"][0] is not None and row["ci95"][0] > 0 for row in research_rows.values()):
        verdict = "SUPPORTED"
    else:
        verdict = "NOT_SUPPORTED"
    lows = {name: (row["ci95"][0] if row["ci95"][0] is not None else -math.inf) for name, row in research_rows.items()}

    return {
        "schema": SCHEMAS["score"],
        "draft_scorer_interface": True,
        "synthetic_fixture": synthetic_fixture,
        "post_hoc": synthetic_fixture,
        "not_the_registered_v2_result": synthetic_fixture,
        "input_schema_versions": dict(sorted((k, v) for k, v in SCHEMAS.items() if k != "score")),
        "input_hashes": data["input_hashes"],
        "admitted": admitted,
        "frame_size": len(data["frame_tasks"]),
        "n_admitted": len(admitted),
        "n_run_records": len(records),
        "missing_admitted_run_records": missing,
        "incomplete_run_records": not_swept,
        "profiles": profiles,
        "primary_endpoint": {
            "verdict": verdict,
            "profile": "research-run",
            "definition": (
                "draft prefreeze arithmetic: paired environment bootstrap expected-loss saving of assay "
                "over each of the five floors; supported only when complete, sufficiently powered, and "
                "every floor's lower 95% bound is above zero"
            ),
            "assay_saved_vs": research_rows,
            "binding_floor": min(lows, key=lows.get) if lows else None,
        },
        "resamples": resamples,
        "seed": seed,
        "min_admitted": min_admitted,
        "limitations": [
            "hash binding proves input identity, not the wall-clock order of label freeze, admission, or execution",
            "this interface is not registration, labels, admission, a probe execution, or an outcome",
            "the verdict arithmetic is draft prefreeze semantics until the owner-signed v2 registration exists",
        ],
    }


def validate_score_object(path: Path) -> dict[str, Any]:
    row = _read_object(path, "score artifact")
    _require_schema(row, "score", path)
    required = {
        "input_hashes",
        "primary_endpoint",
        "profiles",
        "resamples",
        "seed",
        "synthetic_fixture",
        "missing_admitted_run_records",
        "incomplete_run_records",
    }
    missing = sorted(required - set(row))
    if missing:
        raise InputRefused(f"{path}: score artifact is missing required keys {missing}")
    if not isinstance(row["synthetic_fixture"], bool):
        raise InputRefused(f"{path}: synthetic_fixture must be boolean")
    if not isinstance(row["input_hashes"], dict) or not isinstance(row["profiles"], dict):
        raise InputRefused(f"{path}: input_hashes and profiles must be objects")
    return row


def compare_recomputed(
    evidence_root: Path, expected_path: Path, scratch_dir: Path, *, synthetic_fixture: bool
) -> tuple[bool, Path]:
    validate_score_object(expected_path)
    recomputed = score_evidence(evidence_root, synthetic_fixture=synthetic_fixture)
    out = ensure_safe_output(Path(scratch_dir) / "recomputed-score.json", evidence_root)
    write_json(out, recomputed)
    return _resolved(expected_path).read_bytes() == canonical_json_bytes(recomputed), out


def cmd_score(args: argparse.Namespace) -> int:
    synthetic = require_scoring_mode(Path(args.evidence_root), args.allow_synthetic)
    result = score_evidence(
        Path(args.evidence_root),
        resamples=args.resamples,
        seed=args.seed,
        min_admitted=args.min_admitted,
        synthetic_fixture=synthetic,
    )
    if args.out:
        write_json(ensure_safe_output(Path(args.out), Path(args.evidence_root)), result)
        print(args.out)
    else:
        sys.stdout.write(canonical_json_bytes(result).decode("utf-8"))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    synthetic = require_scoring_mode(Path(args.evidence_root), args.allow_synthetic)
    same, out = compare_recomputed(
        Path(args.evidence_root),
        Path(args.expected),
        Path(args.scratch_dir),
        synthetic_fixture=synthetic,
    )
    if not same:
        print(f"recomputed v2 score differs from {args.expected}; scratch copy is {out}", file=sys.stderr)
        return 1
    print(f"recomputed v2 score matches {args.expected}; scratch copy is {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    score = sub.add_parser("score")
    score.add_argument("--evidence-root", required=True)
    score.add_argument("--out")
    score.add_argument("--resamples", type=int, default=10_000)
    score.add_argument("--seed", type=int, default=11)
    score.add_argument("--min-admitted", type=int, default=55)
    score.add_argument(
        "--allow-synthetic",
        action="store_true",
        help="required for pre-registration fixture scoring; the output is explicitly marked synthetic",
    )
    score.set_defaults(func=cmd_score)

    check = sub.add_parser("check")
    check.add_argument("--evidence-root", required=True)
    check.add_argument("--expected", required=True)
    check.add_argument("--scratch-dir", required=True)
    check.add_argument(
        "--allow-synthetic",
        action="store_true",
        help="required for pre-registration fixture recomputation checks",
    )
    check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (InputRefused, OutputRefused, Refused) as exc:
        print(f"v2-score refuses: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
