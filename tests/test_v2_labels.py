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

    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/v2_labels.py"), "agreement", "--a", str(a), "--b", str(b)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "refuses canonical label output" in proc.stderr
    assert not (ROOT / "results/v2_labels/agreement.json").exists()


def test_packet_builder_rejects_assay_output_tokens_and_is_deterministic(tmp_path):
    src = tmp_path / "packet-src"
    src.mkdir()
    (src / "instruction.md").write_text("synthetic instruction\n")
    out1 = tmp_path / "one.tar.gz"
    out2 = tmp_path / "two.tar.gz"
    first = v2_labels.build_packet(src, out1)
    second = v2_labels.build_packet(src, out2)
    assert first["sha256"] == second["sha256"]
    assert out1.read_bytes()[:2] == b"\x1f\x8b"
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


def test_alpha_edge_properties_are_stable_under_permutation_and_missingness():
    units = [["PRESENT", "PRESENT"], ["ABSENT", "ABSENT"], ["PRESENT", "ABSENT"], [None, "ABSENT"]]
    value = v2_labels.krippendorff_alpha_nominal(units)
    assert value == v2_labels.krippendorff_alpha_nominal(list(reversed(units)))
    assert v2_labels.krippendorff_alpha_nominal(units + [[None, None], [None]]) == value
    assert v2_labels.krippendorff_alpha_nominal([]) is None
    swapped_raters = [[b, a] for a, b in units]
    assert v2_labels.krippendorff_alpha_nominal(swapped_raters) == value


def test_agreement_rejects_rater_grid_mismatch_and_empty_grid_is_inert(tmp_path):
    row = {"env": "env1", "class": "NOOP_PASSES", "label": "PRESENT", "evidence": "synthetic:1", "minutes_logged": 1}
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_labels(a, [row])
    _write_labels(b, [{**row, "env": "env2"}])
    with pytest.raises(ValueError, match="rater grids differ"):
        v2_labels.agreement_from_rows(a, b, resamples=2, seed=11)
    empty_a = tmp_path / "empty-a.jsonl"
    empty_b = tmp_path / "empty-b.jsonl"
    empty_a.write_text("")
    empty_b.write_text("")
    artifact = v2_labels.agreement_from_rows(empty_a, empty_b, resamples=2, seed=11)
    assert artifact["n_cells"] == 0
    assert artifact["overall"]["alpha_ci95"] == [None, None]


def test_environment_bootstrap_is_deterministic_for_synthetic_raters(tmp_path):
    envs = ["env1", "env2", "env3"]
    classes = [c.value for c in v2_labels.DefectClass]
    a_rows = _grid_rows(envs, classes, "ABSENT")
    b_rows = _grid_rows(envs, classes, "ABSENT")
    for row in a_rows:
        if row["env"] == "env1" and row["class"] == "NOOP_PASSES":
            row["label"] = "PRESENT"
        if row["env"] == "env2" and row["class"] == "NONDETERMINISM":
            row["label"] = "UNDETERMINABLE"
    for row in b_rows:
        if row["env"] == "env3" and row["class"] == "NOOP_PASSES":
            row["label"] = "PRESENT"
    a = tmp_path / "annotator_A.jsonl"
    b = tmp_path / "annotator_B.jsonl"
    _write_labels(a, a_rows)
    _write_labels(b, b_rows)
    first = v2_labels.agreement_from_rows(a, b, resamples=30, seed=11)
    second = v2_labels.agreement_from_rows(a, b, resamples=30, seed=11)
    assert first == second
    lo, hi = first["overall"]["alpha_ci95"]
    assert lo is None or lo <= hi
    assert first["undeterminable_rate"]["A"] > 0


def test_packet_selection_driver_is_deterministic_and_blind_to_outcomes(tmp_path):
    frame_names = [f"frame-{index}" for index in range(8)]
    admitted = ["frame-1", "frame-3"]
    corpus = ["corpus-a", "frame-1"]
    first = v2_labels.select_label_environments(frame_names, admitted, corpus, seed=5, n_nonadmitted=3)
    second = v2_labels.select_label_environments(frame_names, admitted, corpus, seed=5, n_nonadmitted=3)
    assert first == second
    assert first["synthetic_fixture"] is True and first["not_human_labels"] is True
    assert first["admitted"] == admitted
    assert len(first["nonadmitted_sample"]) == 3
    assert set(first["nonadmitted_sample"]).isdisjoint(admitted)
    assert first["corpus_overlap_deduplicated"] == ["frame-1"]
    assert first["n_selected"] == len(set(first["selected"]))

    frame = tmp_path / "frame.json"
    admission = tmp_path / "admission.json"
    corpus_path = tmp_path / "corpus.json"
    out = tmp_path / "selection.json"
    frame.write_text(json.dumps({"tasks": [{"task": name} for name in frame_names]}))
    admission.write_text(json.dumps({"admitted": admitted}))
    corpus_path.write_text(json.dumps(corpus))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_labels.py"),
            "select-packets",
            "--frame",
            str(frame),
            "--admission",
            str(admission),
            "--corpus-envs",
            str(corpus_path),
            "--seed",
            "5",
            "--n-nonadmitted",
            "3",
            "--synthetic",
            "--out",
            str(out),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text()) == first

    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_labels.py"),
            "select-packets",
            "--frame",
            str(frame),
            "--admission",
            str(admission),
            "--out",
            str(tmp_path / "unsigned.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "requires --synthetic" in proc.stderr


def test_packet_builder_rejects_leaky_filenames_as_well_as_contents(tmp_path):
    src = tmp_path / "packet-src"
    src.mkdir()
    (src / "known_wrong.txt").write_text("synthetic but leaky filename\n")
    with pytest.raises(ValueError, match="forbidden"):
        v2_labels.build_packet(src, tmp_path / "bad.tar.gz")
    assert v2_labels.packet_has_forbidden_path("x/probe_results/task.json") == ["results/", "probe_results"]
    linked_src = tmp_path / "linked-src"
    linked_src.mkdir()
    (tmp_path / "outside.txt").write_text("outside\n")
    (linked_src / "linked.txt").symlink_to(tmp_path / "outside.txt")
    with pytest.raises(ValueError, match="symlink"):
        v2_labels.build_packet(linked_src, tmp_path / "linked.tar.gz")


def test_packet_cli_requires_explicit_synthetic_mode(tmp_path):
    src = tmp_path / "packet-src"
    src.mkdir()
    (src / "instruction.md").write_text("synthetic instruction\n")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_labels.py"),
            "packet",
            "--env",
            "synthetic-env",
            "--source-dir",
            str(src),
            "--out",
            str(tmp_path / "packet.tar.gz"),
            "--manifest",
            str(tmp_path / "manifest.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "use --synthetic" in proc.stderr
    assert not (tmp_path / "packet.tar.gz").exists()
    assert not (tmp_path / "manifest.json").exists()
