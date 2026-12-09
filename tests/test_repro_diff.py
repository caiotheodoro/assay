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
