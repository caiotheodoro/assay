"""Synthetic end-to-end tests for v2 scoring guards. They write only under tmp_path."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v2_study  # noqa: E402

from assay.types import DefectClass  # noqa: E402


def _fixture(tmp_path: Path) -> Path:
    root = tmp_path / "fixture"
    (root / "runs").mkdir(parents=True)
    envs = ["e1", "e2", "e3"]
    (root / "frame.json").write_text(json.dumps({"tasks": [{"task": e, "package": "synthetic"} for e in envs]}))
    (root / "admission.json").write_text(json.dumps({"admitted": envs, "not_admitted": {}}))
    (root / "labels.json").write_text(
        json.dumps(
            {
                "truth": {
                    "e1": ["REWARD_HACKABLE", "KNOWN_WRONG_PASSES", "NOOP_PASSES"],
                    "e2": ["REWARD_HACKABLE", "KNOWN_WRONG_PASSES", "GOLD_FAILS"],
                    "e3": ["REWARD_HACKABLE", "NOOP_PASSES", "GOLD_FAILS"],
                }
            }
        )
    )
    all_classes = [c.value for c in DefectClass]
    (root / "floors.json").write_text(
        json.dumps(
            {
                "transferred_constant_floor": all_classes,
                "transferred_flag_present": all_classes,
            }
        )
    )
    for e in envs:
        (root / "runs" / f"{e}.json").write_text(
            json.dumps(
                {
                    "status": "SWEPT",
                    "findings": [{"defect": d} for d in json.loads((root / "labels.json").read_text())["truth"][e]],
                    "_run": {"tag_commit": "synthetic", "head": "synthetic"},
                }
            )
        )
    return root


def test_synthetic_score_recomputation_and_decision_logic(tmp_path):
    fixture = _fixture(tmp_path)
    score = v2_study.score_synthetic(fixture, resamples=50, seed=11, min_admitted=3)
    assert score["synthetic_fixture"] is True
    assert score["post_hoc"] is True
    assert score["primary_endpoint"]["verdict"] == "SUPPORTED"
    assert set(score["primary_endpoint"]["assay_saved_vs"]) == set(v2_study.FLOORS)
    assert "flag_nothing" in score["primary_endpoint"]["assay_saved_vs"]

    out = tmp_path / "score.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_study.py"),
            "score",
            "--fixture",
            str(fixture),
            "--resamples",
            "50",
            "--min-admitted",
            "3",
            "--out",
            str(out),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text()) == score
    assert not (ROOT / "results/v2/score.json").exists()


def test_incomplete_and_underpowered_decisions_on_synthetic_fixtures(tmp_path):
    fixture = _fixture(tmp_path)
    (fixture / "runs" / "e2.json").unlink()
    score = v2_study.score_synthetic(fixture, resamples=20, min_admitted=3)
    assert score["primary_endpoint"]["verdict"] == "INCOMPLETE"

    fixture = _fixture(tmp_path / "small")
    score = v2_study.score_synthetic(fixture, resamples=20, min_admitted=55)
    assert score["primary_endpoint"]["verdict"] == "UNDERPOWERED"


def test_admission_records_do_not_carry_probe_results(tmp_path):
    fixture = _fixture(tmp_path)
    admission = json.loads((fixture / "admission.json").read_text())
    assert "findings" not in admission and "probes_passed" not in admission


def test_manifest_hash_check_on_synthetic_frozen_tree(tmp_path):
    frozen = tmp_path / "frozen"
    frozen.mkdir()
    (frozen / "frame.json").write_text("{}")
    (frozen / "floors.json").write_text("{}")
    (frozen / "manifest.json").write_text("{}")
    manifest = v2_study.manifest_from_tree(frozen, ["frame.json", "floors.json"])
    assert manifest["missing"] == []
    # Corrupting the file after manifest creation must be detected by verify_fixture.
    (frozen / "manifest.json").write_text(json.dumps(manifest))
    checked = v2_study.verify_fixture(frozen)
    assert checked["manifest_ok"] is True
    (frozen / "frame.json").write_text('{"changed": true}')
    checked = v2_study.verify_fixture(frozen)
    assert checked["manifest_ok"] is False


def test_every_v2_study_json_writer_refuses_canonical_output_paths(tmp_path):
    empty = tmp_path / "empty.json"
    empty.write_text("{}\n")
    pool = tmp_path / "pool.json"
    pool.write_text(json.dumps([{"task": "task-a", "stratum": "synthetic", "source_pin": "pin"}]))
    exclusions = tmp_path / "exclusions.json"
    exclusions.write_text("[]\n")
    absent = tmp_path / "absent"
    canonical_v2 = ROOT / "results/v2"
    canonical_labels = ROOT / "results/v2_labels"
    commands = [
        (
            ["score", "--fixture", str(absent), "--out", "./results/v2/score.json"],
            canonical_v2 / "score.json",
        ),
        (
            ["h2h", "--fixture", str(absent), "--out", str(canonical_labels / "h2h.json")],
            canonical_labels / "h2h.json",
        ),
        (
            ["manifest", "--frozen-dir", str(absent), "--out", str(canonical_v2 / "manifest.json")],
            canonical_v2 / "manifest.json",
        ),
        (
            [
                "frame-dry-run",
                "--pool",
                str(pool),
                "--exclusions",
                str(exclusions),
                "--size",
                "1",
                "--synthetic",
                "--out",
                str(canonical_v2 / "frame-dry-run.json"),
            ],
            canonical_v2 / "frame-dry-run.json",
        ),
        (
            [
                "validate-openedness",
                "--openedness",
                str(empty),
                "--frame",
                str(empty),
                "--out",
                str(canonical_v2 / "openedness.json"),
            ],
            canonical_v2 / "openedness.json",
        ),
        (
            ["validate-owner-decisions", "--decisions", str(empty), "--out", str(canonical_v2 / "decisions.json")],
            canonical_v2 / "decisions.json",
        ),
        (
            [
                "admission-dry-run",
                "--frame",
                str(empty),
                "--admission",
                str(empty),
                "--out",
                str(canonical_v2 / "admission.json"),
            ],
            canonical_v2 / "admission.json",
        ),
        (
            [
                "verify-manifest",
                "--frozen-dir",
                str(absent),
                "--manifest",
                str(absent / "manifest.json"),
                "--out",
                str(canonical_v2 / "verify-manifest.json"),
            ],
            canonical_v2 / "verify-manifest.json",
        ),
        (
            [
                "validate-comparator-archive",
                str(absent),
                "--out",
                str(canonical_labels / "comparator-validation.json"),
            ],
            canonical_labels / "comparator-validation.json",
        ),
    ]
    for argv, canonical in commands:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/v2_study.py"), *argv],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        assert proc.returncode == 2, (argv, proc.stdout, proc.stderr)
        assert "inside canonical evidence root" in proc.stderr, argv
        assert "Traceback" not in proc.stderr
        assert not canonical.exists(), argv
