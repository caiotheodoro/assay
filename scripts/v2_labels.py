"""Pre-outcome machinery for the v2 blind human labels.

The command interfaces are real, but this script does not and cannot create
human labels.  Raw annotator files arrive only after two independent non-author
annotators are recruited under an owner-signed frozen codebook.  Tests use
synthetic raters only.  UNDETERMINABLE is treated as missing for the primary
nominal alpha; it is retained as a category in the three-category secondary.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import random
import sys
import tarfile
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from _harness import commit_for_path, read_json, read_jsonl, sha256_file, write_json  # noqa: E402

from assay.agreement import Cell, cohen_kappa  # noqa: E402
from assay.types import DefectClass  # noqa: E402

LABELS = {"PRESENT", "ABSENT", "UNDETERMINABLE"}
DETERMINATE = {"PRESENT", "ABSENT"}
FORBIDDEN = (
    "results/",
    "cards/",
    ".assay",
    "assay_detected",
    "Environment Card",
    "probe_results",
    "assay_outcome",
    "known_wrong",
)
RATERS = {"A", "B"}
RESAMPLES = 10_000
SEED = 11
REGISTERED_THRESHOLD = {"alpha_point_at_least": 0.667, "alpha_ci95_lower_at_least": 0.50}
CLASSES = [c.value for c in DefectClass]


def krippendorff_alpha_nominal(units: list[list[str | None]]) -> float | None:
    """Nominal Krippendorff alpha for coincident units.

    `units` is one entry per cell.  Each entry holds the raters' values, with
    `None` for missing/UNDETERMINABLE.  The implementation follows the weighting
    sketched in the issue exactly: within a unit of m coincident values every
    ordered pair contributes 1/(m-1).
    """
    pairs: Counter[tuple[str, str]] = Counter()
    for vals in units:
        vals = [x for x in vals if x is not None]
        m = len(vals)
        if m < 2:
            continue
        for i, a in enumerate(vals):
            for j, b in enumerate(vals):
                if i != j:
                    pairs[(a, b)] += 1 / (m - 1)
    n = sum(pairs.values())
    if not n:
        return None
    totals: Counter[str] = Counter()
    for (a, _), w in pairs.items():
        totals[a] += w
    d_obs = sum(w for (a, b), w in pairs.items() if a != b) / n
    d_exp = sum(totals[a] * totals[b] for a in totals for b in totals if a != b) / (n * (n - 1))
    return None if d_exp == 0 else 1 - d_obs / d_exp


def _round(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(float(value), digits)


def validate_label_row(row: dict[str, Any], lineno: int, classes: Iterable[str] = CLASSES) -> None:
    missing = {"env", "class", "label", "evidence", "minutes_logged"} - set(row)
    if missing:
        raise ValueError(f"row {lineno}: missing {sorted(missing)}")
    if not isinstance(row["env"], str) or not row["env"].strip():
        raise ValueError(f"row {lineno}: env must be a non-empty string")
    if row["class"] not in set(classes):
        raise ValueError(f"row {lineno}: unknown class {row['class']!r}")
    if row["label"] not in LABELS:
        raise ValueError(f"row {lineno}: unknown label {row['label']!r}")
    if not isinstance(row["evidence"], str) or not row["evidence"].strip():
        raise ValueError(f"row {lineno}: evidence must be a non-empty string")
    if not isinstance(row["minutes_logged"], int) or row["minutes_logged"] < 0:
        raise ValueError(f"row {lineno}: minutes_logged must be a non-negative integer")


def validate_label_file(path: Path, envs: list[str] | None = None) -> dict[str, Any]:
    rows = read_jsonl(path)
    for i, row in enumerate(rows, 1):
        validate_label_row(row, i)
    seen = Counter((r["env"], r["class"]) for r in rows)
    duplicate = sorted(k for k, n in seen.items() if n != 1)
    if duplicate:
        raise ValueError(f"{path}: duplicate cells: {duplicate[:5]}")
    problems = []
    if envs is not None:
        want = {(e, c) for e in envs for c in CLASSES}
        got = set(seen)
        missing = sorted(want - got)
        extra = sorted(got - want)
        if missing:
            problems.append(f"missing {len(missing)} cells, first {missing[:5]}")
        if extra:
            problems.append(f"extra {len(extra)} cells, first {extra[:5]}")
    if problems:
        raise ValueError(f"{path}: " + "; ".join(problems))
    return {"path": str(path), "rows": len(rows), "envs": sorted({r["env"] for r in rows}), "valid": True}


def rows_by_rater(a_path: Path, b_path: Path) -> tuple[dict[tuple[str, str], dict], dict[tuple[str, str], dict]]:
    def keyed(path: Path) -> dict[tuple[str, str], dict]:
        rows = read_jsonl(path)
        for i, row in enumerate(rows, 1):
            validate_label_row(row, i)
        return {(r["env"], r["class"]): r for r in rows}

    return keyed(a_path), keyed(b_path)


def _grid(
    a: dict[tuple[str, str], dict], b: dict[tuple[str, str], dict]
) -> tuple[list[str], list[tuple[str, str, str | None, str | None]]]:
    keys = sorted(set(a) & set(b))
    envs = sorted({k[0] for k in keys})
    return envs, [(e, c, a[(e, c)]["label"], b[(e, c)]["label"]) for e, c in keys]


def _alpha_units(
    grid: list[tuple[str, str, str | None, str | None]], missing_as_none: bool = True
) -> list[list[str | None]]:
    units = []
    for _, _, av, bv in grid:
        if missing_as_none:
            units.append([None if av == "UNDETERMINABLE" else av, None if bv == "UNDETERMINABLE" else bv])
        else:
            units.append([av, bv])
    return units


def _determinate_cells(grid: list[tuple[str, str, str | None, str | None]]) -> list[Cell]:
    out = []
    for env, cls, av, bv in grid:
        if av in DETERMINATE and bv in DETERMINATE:
            out.append(Cell(env, DefectClass(cls), av == "PRESENT", bv == "PRESENT"))
    return out


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    idx = (len(ordered) - 1) * q
    lo, hi = int(idx), min(int(idx) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo)


def agreement_from_rows(a_path: Path, b_path: Path, resamples: int = RESAMPLES, seed: int = SEED) -> dict[str, Any]:
    if resamples <= 0:
        raise ValueError("resamples must be positive")
    a, b = rows_by_rater(a_path, b_path)
    only_a = sorted(set(a) - set(b))
    only_b = sorted(set(b) - set(a))
    if only_a or only_b:
        raise ValueError(f"rater grids differ; only_A={only_a[:3]} only_B={only_b[:3]}")
    envs, grid = _grid(a, b)
    _alpha_units(grid, missing_as_none=True)
    _alpha_units(grid, missing_as_none=False)
    _determinate_cells(grid)

    def compute(
        sub_grid: list[tuple[str, str, str | None, str | None]],
    ) -> tuple[float | None, float | None, float | None]:
        return (
            krippendorff_alpha_nominal(_alpha_units(sub_grid, True)),
            krippendorff_alpha_nominal(_alpha_units(sub_grid, False)),
            cohen_kappa(_determinate_cells(sub_grid)),
        )

    alpha, alpha3, kappa = compute(grid)
    rng = random.Random(seed)
    boot_a: list[float] = []
    boot_k: list[float] = []
    by_env: dict[str, list[tuple[str, str, str | None, str | None]]] = defaultdict(list)
    for row in grid:
        by_env[row[0]].append(row)
    if envs:
        for _ in range(resamples):
            picked = [envs[rng.randrange(len(envs))] for _ in envs]
            sub = [r for env in picked for r in by_env[env]]
            ba, _, bk = compute(sub)
            if ba is not None:
                boot_a.append(ba)
            if bk is not None:
                boot_k.append(bk)

    per_class: dict[str, Any] = {}
    for cls in CLASSES:
        sub = [r for r in grid if r[1] == cls]
        ca, ca3, ck = compute(sub)
        per_class[cls] = {
            "alpha": _round(ca),
            "alpha_three_category": _round(ca3),
            "kappa": _round(ck),
            "n_environments": len({r[0] for r in sub}),
        }

    confusion = Counter()
    for _, _, av, bv in grid:
        confusion[f"{av or 'MISSING'}|{bv or 'MISSING'}"] += 1
    return {
        "n_environments": len(envs),
        "n_cells": len(grid),
        "overall": {
            "alpha": _round(alpha),
            "alpha_ci95": [_round(_percentile(boot_a, 0.025)), _round(_percentile(boot_a, 0.975))]
            if boot_a
            else [None, None],
            "alpha_three_category": _round(alpha3),
            "kappa": _round(kappa),
            "kappa_ci95": [_round(_percentile(boot_k, 0.025)), _round(_percentile(boot_k, 0.975))]
            if boot_k
            else [None, None],
        },
        "per_class": per_class,
        "undeterminable_rate": {
            "A": round(sum(1 for r in grid if r[2] == "UNDETERMINABLE") / len(grid), 4) if grid else None,
            "B": round(sum(1 for r in grid if r[3] == "UNDETERMINABLE") / len(grid), 4) if grid else None,
        },
        "confusion": dict(sorted(confusion.items())),
        "resamples": resamples,
        "seed": seed,
        "registered_threshold": REGISTERED_THRESHOLD,
        "synthetic_or_real": (
            "whatever input files were supplied; this field is intentionally not evidence of human labelling"
        ),
    }


def packet_has_forbidden_bytes(data: bytes) -> list[str]:
    text = data.decode("utf-8", errors="ignore").lower()
    return [token for token in FORBIDDEN if token.lower() in text]


def packet_has_forbidden_path(path: str) -> list[str]:
    """Return forbidden leakage tokens visible in a packet member path."""
    lowered = path.lower()
    return [token for token in FORBIDDEN if token.lower() in lowered]


def build_packet(source_dir: Path, out_tar: Path) -> dict[str, Any]:
    """Build a deterministic tar.gz packet from caller-supplied task materials.

    This helper deliberately does not know how to materialize real frame tasks;
    that integration is part of the registered run and cannot occur before a
    signed registration.  Synthetic fixtures can use any local directory.
    """
    if not source_dir.is_dir():
        raise FileNotFoundError(source_dir)
    hits: dict[str, list[str]] = {}
    files = []
    for path in sorted(p for p in source_dir.rglob("*") if p.is_file()):
        if path.is_symlink():
            raise ValueError(f"packet member must not be a symlink: {path.relative_to(source_dir)}")
        data = path.read_bytes()
        rel = str(path.relative_to(source_dir))
        bad = sorted(set(packet_has_forbidden_bytes(data)) | set(packet_has_forbidden_path(rel)))
        if bad:
            hits[rel] = bad
        files.append((rel, data))
    if hits:
        raise ValueError(f"packet contains forbidden Assay-output tokens: {hits}")
    out_tar.parent.mkdir(parents=True, exist_ok=True)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for rel, data in files:
            info = tarfile.TarInfo(rel)
            info.size = len(data)
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    blob = gzip.compress(raw.getvalue(), mtime=0)
    out_tar.write_bytes(blob)
    return {"path": str(out_tar), "sha256": hashlib.sha256(blob).hexdigest(), "files": [r for r, _ in files]}


def select_label_environments(
    frame_tasks: Iterable[str],
    admitted: Iterable[str],
    corpus_envs: Iterable[str] = (),
    *,
    seed: int = 20261210,
    n_nonadmitted: int = 20,
) -> dict[str, Any]:
    """Select the label-packet environment set from explicit synthetic inputs.

    The function implements the registered sampling rule as a pure driver:
    every admitted frame environment, a seeded sample of non-admitted frame
    environments, plus the explicit corpus comparison environments.  It does
    not look at outcomes, packets, labels, or real frame material.
    """
    frame_list = list(frame_tasks)
    if len(set(frame_list)) != len(frame_list):
        raise ValueError("frame input contains duplicates")
    if n_nonadmitted < 0:
        raise ValueError("n_nonadmitted must be non-negative")
    frame = sorted(set(frame_list))
    admitted_list = list(admitted)
    admitted_set = set(admitted_list)
    if len(admitted_set) != len(admitted_list):
        raise ValueError("admitted input contains duplicates")
    if not admitted_set <= set(frame):
        raise ValueError(f"admitted environments absent from frame: {sorted(admitted_set - set(frame))}")
    corpus = sorted(set(corpus_envs))
    rest = sorted(set(frame) - admitted_set)
    rng = random.Random(seed)
    nonadmitted = sorted(rng.sample(rest, min(n_nonadmitted, len(rest))))
    corpus_overlap = sorted(set(corpus) & (admitted_set | set(nonadmitted)))
    selected = sorted(admitted_set | set(nonadmitted) | set(corpus))
    return {
        "schema": "assay.v2.packet-selection/draft1",
        "synthetic_fixture": True,
        "not_human_labels": True,
        "seed": seed,
        "n_nonadmitted_requested": n_nonadmitted,
        "frame_size": len(frame),
        "admitted": sorted(admitted_set),
        "nonadmitted_sample": nonadmitted,
        "corpus_comparison": corpus,
        "corpus_overlap_deduplicated": corpus_overlap,
        "selected": selected,
        "n_selected": len(selected),
        "selection_rule": (
            "all admitted frame tasks; seeded non-admitted frame sample; explicit corpus comparison environments; "
            "selected before packet construction and blind to outcomes"
        ),
    }


def frame_task_names(frame: dict[str, Any]) -> list[str]:
    rows = frame.get("tasks") if isinstance(frame, dict) else None
    if not isinstance(rows, list):
        raise ValueError("frame.tasks must be a list")
    names: list[str] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("task"), str) or not row["task"]:
            raise ValueError(f"frame.tasks[{index}] must be an object with a non-empty task string")
        names.append(row["task"])
    if len(set(names)) != len(names):
        raise ValueError("frame.tasks contains duplicates")
    return names


def cmd_select_packets(args: argparse.Namespace) -> int:
    if not args.synthetic:
        print("select-packets requires --synthetic; it never creates real packets or labels", file=sys.stderr)
        return 2
    frame = read_json(Path(args.frame))
    admission = read_json(Path(args.admission))
    admitted = admission.get("admitted") if isinstance(admission, dict) else None
    if not isinstance(admitted, list) or not all(isinstance(x, str) for x in admitted):
        print("admission.admitted must be a JSON list of task strings", file=sys.stderr)
        return 2
    corpus = read_json(Path(args.corpus_envs)) if args.corpus_envs else []
    if not isinstance(corpus, list) or not all(isinstance(x, str) for x in corpus):
        print("corpus env input must be a JSON list of environment strings", file=sys.stderr)
        return 2
    try:
        result = select_label_environments(
            frame_task_names(frame), admitted, corpus, seed=args.seed, n_nonadmitted=args.n_nonadmitted
        )
    except ValueError as exc:
        print(f"packet selection input invalid: {exc}", file=sys.stderr)
        return 2
    target = Path(args.out).expanduser().resolve()
    canonical = (ROOT / "results" / "v2_labels").resolve()
    try:
        target.relative_to(canonical)
    except ValueError:
        pass
    else:
        print("select-packets refuses to write inside canonical results/v2_labels", file=sys.stderr)
        return 2
    write_json(target, result)
    print(target)
    return 0


def _inside_canonical_labels(path: str | Path) -> bool:
    target = Path(path).expanduser().resolve()
    canonical = (ROOT / "results" / "v2_labels").resolve()
    try:
        target.relative_to(canonical)
    except ValueError:
        return False
    return True


def _refuse_prefreeze_canonical_label_output(path: str | Path) -> bool:
    return _inside_canonical_labels(path) and not label_registration_inputs_present()


def cmd_ingest(args: argparse.Namespace) -> int:
    if _refuse_prefreeze_canonical_label_output(args.out):
        print(
            "ingest refuses canonical label output before a registered protocol and frozen codebook exist",
            file=sys.stderr,
        )
        return 2
    envs = read_json(Path(args.envs)) if args.envs else None
    result = {
        "A": validate_label_file(Path(args.a), envs),
        "B": validate_label_file(Path(args.b), envs),
    }
    write_json(args.out, result)
    print(args.out)
    return 0


def cmd_agreement(args: argparse.Namespace) -> int:
    if args.self_test:
        same = krippendorff_alpha_nominal([["PRESENT", "PRESENT"], ["ABSENT", "ABSENT"]])
        known = krippendorff_alpha_nominal([["PRESENT", "PRESENT"], ["ABSENT", "ABSENT"], ["PRESENT", "ABSENT"]])
        single = krippendorff_alpha_nominal([["PRESENT", "PRESENT"], ["PRESENT", "PRESENT"]])
        result = {"full_agreement": same, "constructed": known, "single_category": single}
        print(json.dumps(result, sort_keys=True))
        return 0 if same == 1.0 and single is None and known is not None and known < 1.0 else 1
    artifact = agreement_from_rows(Path(args.a), Path(args.b), args.resamples, args.seed)
    if args.check:
        existing = read_json(args.out)
        if existing != artifact:
            print(f"agreement artifact differs from {args.out}", file=sys.stderr)
            return 1
        print("agreement artifact reproduces")
        return 0
    if _refuse_prefreeze_canonical_label_output(args.out):
        print(
            "agreement refuses canonical label output before a registered protocol and frozen codebook exist",
            file=sys.stderr,
        )
        return 2
    write_json(args.out, artifact)
    print(args.out)
    return 0


def label_registration_inputs_present() -> bool:
    """Minimum local artifacts needed before label machinery may leave synthetic mode."""
    return (ROOT / "docs/PRE-REGISTRATION-V2.md").is_file() and (ROOT / "results/v2/frozen/codebook.md").is_file()


def cmd_packet(args: argparse.Namespace) -> int:
    synthetic = bool(args.synthetic)
    if not synthetic and not label_registration_inputs_present():
        print(
            "packet refuses real-mode input before a registered protocol and frozen codebook exist; "
            "use --synthetic only for explicit fixtures",
            file=sys.stderr,
        )
        return 2
    canonical = (ROOT / "results" / "v2_labels").resolve()
    for value in (args.out, args.manifest):
        target = Path(value).expanduser().resolve()
        try:
            target.relative_to(canonical)
        except ValueError:
            continue
        if synthetic:
            print("packet refuses to write synthetic output inside canonical results/v2_labels", file=sys.stderr)
            return 2
    source = Path(args.source_dir)
    result = build_packet(source, Path(args.out))
    write_json(
        args.manifest,
        {"packets": {args.env: result["sha256"]}, "seed": 20261210, "synthetic_fixture": synthetic},
    )
    print(result["sha256"])
    return 0


def cmd_freeze(args: argparse.Namespace) -> int:
    adjudicated = Path(args.adjudicated)
    if not adjudicated.exists():
        print("adjudicated labels do not exist; never fabricate them", file=sys.stderr)
        return 2
    if _refuse_prefreeze_canonical_label_output(args.out):
        print(
            "freeze refuses canonical label output before a registered protocol and frozen codebook exist",
            file=sys.stderr,
        )
        return 2
    commit = commit_for_path(str(adjudicated), cwd=ROOT)
    artifact = {
        "adjudicated": str(adjudicated),
        "adjudicated_sha256": sha256_file(adjudicated),
        "commit": commit,
        "commit_recorded_at_runtime": commit is not None,
        "note": (
            "a file written by this command is not evidence that human labelling happened; "
            "provenance is in the raw/adjudication records"
        ),
    }
    write_json(args.out, artifact)
    print(args.out)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("packet")
    p.add_argument("--env", required=True)
    p.add_argument("--source-dir", required=True, help="local synthetic or pre-materialized packet contents")
    p.add_argument("--out", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--synthetic", action="store_true")
    p.set_defaults(func=cmd_packet)

    p = sub.add_parser("select-packets")
    p.add_argument("--frame", required=True)
    p.add_argument("--admission", required=True)
    p.add_argument("--corpus-envs", default=None)
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=20261210)
    p.add_argument("--n-nonadmitted", type=int, default=20)
    p.add_argument("--synthetic", action="store_true")
    p.set_defaults(func=cmd_select_packets)

    p = sub.add_parser("ingest")
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--envs", default=None, help="optional JSON list of environments required to form a complete grid")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("agreement")
    p.add_argument("--a")
    p.add_argument("--b")
    p.add_argument("--out", default=str(ROOT / "results/v2_labels/agreement.json"))
    p.add_argument("--check", action="store_true")
    p.add_argument("--resamples", type=int, default=RESAMPLES)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--self-test", action="store_true")
    p.set_defaults(func=cmd_agreement)

    p = sub.add_parser("freeze")
    p.add_argument("--adjudicated", default=str(ROOT / "results/v2_labels/adjudicated.json"))
    p.add_argument("--out", default=str(ROOT / "results/v2_labels/freeze.json"))
    p.set_defaults(func=cmd_freeze)

    args = ap.parse_args(argv)
    if args.cmd == "agreement" and not args.self_test and (not args.a or not args.b):
        ap.error("agreement requires --a and --b unless --self-test is used")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
