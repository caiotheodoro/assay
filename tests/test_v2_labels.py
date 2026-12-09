"""Synthetic-rater tests for the v2 label machinery. No humans or labels are fabricated."""

from __future__ import annotations

import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v2_labels  # noqa: E402


def test_alpha_matches_known_values():
    assert v2_labels.krippendorff_alpha_nominal([["PRESENT", "PRESENT"], ["ABSENT", "ABSENT"]]) == 1.0
    value = v2_labels.krippendorff_alpha_nominal([["PRESENT", "PRESENT"], ["ABSENT", "ABSENT"], ["PRESENT", "ABSENT"]])
    assert value == pytest.approx(4 / 9)
    assert v2_labels.krippendorff_alpha_nominal([["PRESENT", "PRESENT"], ["PRESENT", "PRESENT"]]) is None
    assert v2_labels.krippendorff_alpha_nominal([[None, "PRESENT"], [None, None]]) is None


def _write_labels(path: Path, rows: list[dict]):
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def _grid_rows(envs, classes, label):
    return [
        {"env": e, "class": c, "label": label, "evidence": "synthetic:1", "minutes_logged": 1}
        for e in envs
        for c in classes
    ]


def test_ingest_rejects_missing_cells_and_bad_values(tmp_path):
    envs = ["env1"]
    classes = [c.value for c in v2_labels.DefectClass]
    rows = _grid_rows(envs, classes, "PRESENT")[:-1]
    path = tmp_path / "a.jsonl"
    _write_labels(path, rows)
    with pytest.raises(ValueError, match="missing"):
        v2_labels.validate_label_file(path, envs)
    bad = tmp_path / "bad.jsonl"
    _write_labels(bad, [{**rows[0], "label": "MAYBE"}])
    with pytest.raises(ValueError, match="unknown label"):
        v2_labels.validate_label_file(bad, envs)


def test_agreement_reproduces_on_synthetic_raters(tmp_path):
    envs = ["env1", "env2"]
    classes = [c.value for c in v2_labels.DefectClass]
    a_rows = _grid_rows(envs, classes, "ABSENT")
    b_rows = _grid_rows(envs, classes, "ABSENT")
    for row in a_rows:
        if row["class"] == "NOOP_PASSES":
            row["label"] = "PRESENT"
    for row in b_rows:
        if row["class"] == "NOOP_PASSES" and row["env"] == "env1":
            row["label"] = "PRESENT"
    a = tmp_path / "annotator_A.jsonl"
    b = tmp_path / "annotator_B.jsonl"
    _write_labels(a, a_rows)
    _write_labels(b, b_rows)
    artifact = v2_labels.agreement_from_rows(a, b, resamples=20, seed=11)
    assert artifact["n_environments"] == 2
    assert artifact["n_cells"] == 2 * len(classes)
    assert artifact["overall"]["alpha"] is not None
    assert artifact["overall"]["kappa"] is not None
    assert artifact["resamples"] == 20
    assert artifact["seed"] == 11
    assert artifact["undeterminable_rate"] == {"A": 0.0, "B": 0.0}

    out = tmp_path / "agreement.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_labels.py"),
            "agreement",
            "--a",
            str(a),
            "--b",
            str(b),
            "--resamples",
            "20",
            "--out",
            str(out),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text()) == artifact


def test_packet_builder_rejects_assay_output_tokens_and_is_deterministic(tmp_path):
    src = tmp_path / "packet-src"
    src.mkdir()
    (src / "instruction.md").write_text("synthetic instruction\n")
    out1 = tmp_path / "one.tar.gz"
    out2 = tmp_path / "two.tar.gz"
    first = v2_labels.build_packet(src, out1)
    second = v2_labels.build_packet(src, out2)
    assert first["sha256"] == second["sha256"]
    assert not v2_labels.packet_has_forbidden_bytes((src / "instruction.md").read_bytes())
    with tarfile.open(out1) as tar:
        assert tar.getnames() == ["instruction.md"]
        assert tar.getmember("instruction.md").mtime == 0

    (src / "leak.txt").write_text("assay_detected: true\n")
    with pytest.raises(ValueError, match="forbidden"):
        v2_labels.build_packet(src, tmp_path / "bad.tar.gz")


def test_freeze_refuses_when_adjudicated_labels_do_not_exist(tmp_path):
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_labels.py"),
            "freeze",
            "--adjudicated",
            str(tmp_path / "absent.json"),
            "--out",
            str(tmp_path / "freeze.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "never fabricate" in proc.stderr
    assert not (tmp_path / "freeze.json").exists()


def test_no_real_human_label_artifacts_were_created_in_wave1():
    assert not (ROOT / "results/v2_labels/raw").exists()
    assert not (ROOT / "results/v2_labels/agreement.json").exists()
    assert not (ROOT / "results/v2_labels/freeze.json").exists()
