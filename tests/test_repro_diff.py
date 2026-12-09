"""Exact semantic comparison for reproduction output."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import repro_diff  # noqa: E402


def base():
    run = json.loads((ROOT / "results/full_run.json").read_text())
    intervals = json.loads((ROOT / "results/intervals.json").read_text())
    return run, intervals


def test_volatile_fields_are_ignored_everywhere():
    run, _ = base()
    assert repro_diff.strip(run) == repro_diff.strip({**run, "assay_revision": "other", "generated_at": "later"})
    nested = {"x": [{"seconds": 1, "keep": 2}]}
    assert repro_diff.strip(nested) == {"x": [{"keep": 2}]}


def test_committed_artifacts_compare_equal_to_themselves(tmp_path):
    run, intervals = base()
    fresh_run = tmp_path / "run.json"
    fresh_intervals = tmp_path / "intervals.json"
    fresh_run.write_text(json.dumps(run))
    fresh_intervals.write_text(json.dumps(intervals))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/repro_diff.py"),
            "--fresh-run",
            str(fresh_run),
            "--fresh-intervals",
            str(fresh_intervals),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "reproduced" in proc.stdout


def test_detection_drift_is_an_exact_failure(tmp_path):
    run, intervals = base()
    env = sorted(run["per_env"])[0]
    run["per_env"][env]["assay_detected"] = sorted(set(run["per_env"][env]["assay_detected"]) | {"wrong-right-answer"})
    fresh_run = tmp_path / "run.json"
    fresh_intervals = tmp_path / "intervals.json"
    fresh_run.write_text(json.dumps(run))
    fresh_intervals.write_text(json.dumps(intervals))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/repro_diff.py"),
            "--fresh-run",
            str(fresh_run),
            "--fresh-intervals",
            str(fresh_intervals),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode != 0
    assert env in proc.stderr
    assert "wrong-right-answer" in proc.stderr


def test_volatile_key_list_is_the_exact_closed_list():
    assert repro_diff.VOLATILE == frozenset({"assay_revision", "seconds", "wall_seconds", "generated_at", "host"})


def test_same_commit_metadata_only_difference_compares_equal(tmp_path):
    """The closed volatile list is proven by same-content artifacts, not guessed."""
    run, intervals = base()
    run["assay_revision"] = "same-content-checkout-a"
    run["generated_at"] = "2026-12-09T00:00:00Z"
    run["arms"]["assay"]["wall_seconds"] = 12.5
    intervals["host"] = "runner-a"
    intervals["arms"]["assay"]["expected_loss"]["seconds"] = 0.1
    fresh_run = tmp_path / "run.json"
    fresh_intervals = tmp_path / "intervals.json"
    fresh_run.write_text(json.dumps(run))
    fresh_intervals.write_text(json.dumps(intervals))
    committed_run = tmp_path / "committed_run.json"
    committed_intervals = tmp_path / "committed_intervals.json"
    original_run, original_intervals = base()
    committed_run.write_text(json.dumps(original_run))
    committed_intervals.write_text(json.dumps(original_intervals))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/repro_diff.py"),
            "--fresh-run",
            str(fresh_run),
            "--fresh-intervals",
            str(fresh_intervals),
            "--committed-run",
            str(committed_run),
            "--committed-intervals",
            str(committed_intervals),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_a_missing_deterministic_arm_is_a_negative_control(tmp_path):
    run, intervals = base()
    del run["arms"]["assay"]
    fresh_run = tmp_path / "run.json"
    fresh_intervals = tmp_path / "intervals.json"
    fresh_run.write_text(json.dumps(run))
    fresh_intervals.write_text(json.dumps(intervals))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/repro_diff.py"),
            "--fresh-run",
            str(fresh_run),
            "--fresh-intervals",
            str(fresh_intervals),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode != 0
    assert "missing deterministic arms" in proc.stderr
    assert "assay" in proc.stderr


def test_model_only_paired_rows_do_not_make_a_bare_deterministic_run_fail():
    run, intervals = base()
    model = {"agent_with_tools", "direct_prompt", "assay+auditor"}
    for key in ("arms", "arm_detections", "arm_logs"):
        for name in model:
            run.get(key, {}).pop(name, None)
    for name in model:
        intervals["arms"].pop(name, None)
    for row in intervals["arms"].values():
        for name in model:
            row.get("loss_saved_vs", {}).pop(name, None)
    committed_run, committed_intervals = base()
    assert repro_diff.compare(run, committed_run, intervals, committed_intervals) == []
