"""Synthetic-only tests for the safe prefreeze v2 scratch-output scorer."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v2_score  # noqa: E402


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_digest(root: Path) -> str:
    rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rows.append(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes())
    return hashlib.sha256(b"\0".join(rows)).hexdigest()


def _canonical_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def _fixture(tmp_path: Path) -> Path:
    root = tmp_path / "synthetic-v2-evidence"
    frozen = root / "frozen"
    runs = root / "runs"
    frozen.mkdir(parents=True)
    runs.mkdir()

    tasks = ["e1", "e2"]
    truth = {"e1": ["REWARD_HACKABLE"], "e2": []}
    frame = {
        "schema": v2_score.SCHEMAS["frame"],
        "tasks": [{"task": task, "package": "synthetic-fixture"} for task in tasks],
    }
    floors = {
        "schema": v2_score.SCHEMAS["floors"],
        "transferred_constant_floor": ["REWARD_HACKABLE"],
        "transferred_flag_present": ["GOLD_FAILS"],
    }
    labels = {"schema": v2_score.SCHEMAS["labels"], "truth": truth}
    _canonical_json(frozen / "frame.json", frame)
    _canonical_json(frozen / "floors.json", floors)
    _canonical_json(frozen / "labels.json", labels)
    hashes = {name: _sha(frozen / name) for name in ("frame.json", "floors.json", "labels.json")}
    _canonical_json(frozen / "manifest.json", {"files": hashes, "missing": []})

    admission = {
        "schema": v2_score.SCHEMAS["admission"],
        "admitted": tasks,
        "not_admitted": {},
        "frame_sha256": hashes["frame.json"],
        "floors_sha256": hashes["floors.json"],
        "labels_sha256": hashes["labels.json"],
    }
    _canonical_json(root / "admission.json", admission)
    admission_hash = _sha(root / "admission.json")

    for task in tasks:
        record = {
            "schema": v2_score.SCHEMAS["run"],
            "task": task,
            "status": "SWEPT",
            "findings": [{"defect": defect} for defect in truth[task]],
            "_run": {
                "tag_commit": "synthetic-tag",
                "head": "synthetic-head",
                "frame_sha256": hashes["frame.json"],
                "floors_sha256": hashes["floors.json"],
                "labels_sha256": hashes["labels.json"],
                "admission_sha256": admission_hash,
            },
        }
        v2_score.write_run_record_once(runs / f"{task}.json", record)
    return root


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/v2_score.py"), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_synthetic_end_to_end_scratch_scoring_and_exact_recomputation(tmp_path):
    fixture = _fixture(tmp_path)
    before = _tree_digest(fixture)
    expected = tmp_path / "scratch" / "score.json"
    proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(expected))
    assert proc.returncode == 0, proc.stderr
    assert expected.exists()
    assert _tree_digest(fixture) == before
    score = json.loads(expected.read_text())
    assert score["schema"] == v2_score.SCHEMAS["score"]
    assert score["synthetic_fixture"] is True
    assert score["not_the_registered_v2_result"] is True
    assert score["primary_endpoint"]["verdict"] == "UNDERPOWERED"

    scratch = tmp_path / "recompute-scratch"
    check = _cli(
        "check",
        "--evidence-root",
        str(fixture),
        "--expected",
        str(expected),
        "--scratch-dir",
        str(scratch),
        "--allow-synthetic",
    )
    assert check.returncode == 0, check.stderr
    assert (scratch / "recomputed-score.json").read_bytes() == expected.read_bytes()
    assert _tree_digest(fixture) == before
    assert not (ROOT / "results/v2/score.json").exists()
    assert not (ROOT / "results/v2/runs").exists()


def test_deterministic_floor_arithmetic_fixture_is_exact(tmp_path):
    fixture = _fixture(tmp_path)
    first = v2_score.score_evidence(fixture, synthetic_fixture=True)
    second = v2_score.score_evidence(fixture, synthetic_fixture=True)
    assert first == second
    rows = first["profiles"]["research-run"]["assay_saved_vs"]
    assert set(rows) == set(v2_score.FLOOR_NAMES)
    assert rows["flag_nothing"]["point"] == 120.0
    assert rows["flag_everything"]["point"] == 31.0
    assert rows["transferred_constant_floor"]["point"] == 1.0
    assert rows["transferred_flag_present"]["point"] == 122.0
    # LOO flags REWARD_HACKABLE only on clean e2: that false alarm costs 1,
    # while the same floor leaves e1's critical defect unflagged and costs 120.
    assert rows["prevalence_floor_loo"]["point"] == 121.0
    assert first["profiles"]["research-run"]["loss"]["assay"] == 0.0
    assert set(first["profiles"]) == {"benchmark-publication", "flat", "production-training", "research-run"}


def test_missing_or_not_swept_admitted_record_is_incomplete_not_success(tmp_path):
    fixture = _fixture(tmp_path)
    (fixture / "runs/e2.json").unlink()
    score = v2_score.score_evidence(fixture, synthetic_fixture=True, resamples=20)
    assert score["primary_endpoint"]["verdict"] == "INCOMPLETE"
    assert score["missing_admitted_run_records"] == ["e2"]

    fixture = _fixture(tmp_path / "not-swept")
    record_path = fixture / "runs/e2.json"
    record = json.loads(record_path.read_text())
    record["status"] = "CONTAINER_FAILED"
    _canonical_json(record_path, record)
    score = v2_score.score_evidence(fixture, synthetic_fixture=True, resamples=20)
    assert score["primary_endpoint"]["verdict"] == "INCOMPLETE"
    assert score["incomplete_run_records"] == ["e2"]


def test_once_only_writer_refuses_overwrite_and_canonical_evidence_writes(tmp_path):
    target = tmp_path / "runs/e1.json"
    target.parent.mkdir()
    record = {"task": "e1", "status": "SWEPT"}
    v2_score.write_run_record_once(target, record)
    original = target.read_bytes()
    with pytest.raises(FileExistsError, match="will not be overwritten"):
        v2_score.write_run_record_once(target, {**record, "status": "MUTATED"})
    assert target.read_bytes() == original

    canonical = ROOT / "results/v2/runs/e1.json"
    with pytest.raises(v2_score.OutputRefused, match="prefreeze"):
        v2_score.write_run_record_once(canonical, record)
    assert not canonical.exists()


def test_preregistration_real_mode_refuses_even_real_looking_input(tmp_path):
    fixture = _fixture(tmp_path)
    out = tmp_path / "score.json"
    proc = _cli("score", "--evidence-root", str(fixture), "--out", str(out))
    assert proc.returncode == 2
    assert "refuses real-mode input in this prefreeze harness" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not out.exists()


def test_blank_protocol_and_lightweight_prereg_tag_never_admit_real_mode(tmp_path, monkeypatch, capsys):
    fixture = _fixture(tmp_path / "fixture-source")
    repo = tmp_path / "forged-registration-repo"
    canonical = repo / "results/v2"
    shutil.copytree(fixture, canonical)
    protocol = repo / "docs/PRE-REGISTRATION-V2.md"
    protocol.parent.mkdir(parents=True)
    protocol.write_text("", encoding="utf-8")

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True)

    git("init")
    git("config", "user.email", "synthetic@example.invalid")
    git("config", "user.name", "Synthetic Test")
    git("commit", "--allow-empty", "-m", "synthetic empty commit")
    git("tag", "v2-prereg-arbitrary")
    assert "v2-prereg-arbitrary" in git("tag", "-l", "v2-prereg-*").stdout

    monkeypatch.setattr(v2_score, "ROOT", repo)
    monkeypatch.setattr(v2_score, "PROTOCOL", protocol)
    monkeypatch.setattr(v2_score, "CANONICAL_EVIDENCE", canonical)
    out = tmp_path / "forged-real-score.json"
    rc = v2_score.main(["score", "--evidence-root", str(canonical), "--out", str(out)])
    captured = capsys.readouterr()
    assert rc == 2
    assert "owner/signed/deposited registration proof" in captured.err
    assert "Traceback" not in captured.err
    assert not out.exists()
    assert "synthetic_fixture" not in captured.out


@pytest.mark.parametrize(
    ("relative", "match"),
    [
        ("extra.json", "unexpected entries in evidence root"),
        ("frozen/extra.json", "unexpected entries in frozen evidence"),
    ],
)
def test_unexpected_files_outside_runs_fail_closed(tmp_path, relative, match):
    fixture = _fixture(tmp_path)
    target = fixture / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{\n", encoding="utf-8")
    out = tmp_path / "score.json"
    proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(out))
    assert proc.returncode == 2
    assert match in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not out.exists()


def test_optional_root_score_artifact_is_layout_output_not_input(tmp_path):
    fixture = _fixture(tmp_path)
    scratch_score = tmp_path / "scratch-score.json"
    made = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(scratch_score))
    assert made.returncode == 0, made.stderr
    shutil.copy2(scratch_score, fixture / "score.json")
    before = json.loads(scratch_score.read_text())["input_hashes"]
    assert "score.json" not in before
    check = _cli(
        "check",
        "--evidence-root",
        str(fixture),
        "--expected",
        str(fixture / "score.json"),
        "--scratch-dir",
        str(tmp_path / "check-scratch"),
        "--allow-synthetic",
    )
    assert check.returncode == 0, check.stderr


def test_absent_runs_directory_is_legitimate_incomplete_evidence(tmp_path):
    fixture = _fixture(tmp_path)
    shutil.rmtree(fixture / "runs")
    score = v2_score.score_evidence(fixture, synthetic_fixture=True, resamples=20)
    assert score["primary_endpoint"]["verdict"] == "INCOMPLETE"
    assert score["missing_admitted_run_records"] == ["e1", "e2"]
    assert score["incomplete_run_records"] == []
    assert score["input_hashes"]["runs"] == {}


def test_admission_carrying_probe_output_is_an_ordering_violation(tmp_path):
    fixture = _fixture(tmp_path)
    admission_path = fixture / "admission.json"
    admission = json.loads(admission_path.read_text())
    admission["findings"] = []
    _canonical_json(admission_path, admission)
    out = tmp_path / "score.json"
    proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(out))
    assert proc.returncode == 2
    assert "admission must precede runs" in proc.stderr
    assert not out.exists()


def test_label_hash_binding_mutations_fail_closed(tmp_path):
    for mutated in ("manifest", "admission", "run"):
        fixture = _fixture(tmp_path / mutated)
        if mutated == "manifest":
            labels = fixture / "frozen/labels.json"
            row = json.loads(labels.read_text())
            row["truth"]["e2"] = ["GOLD_FAILS"]
            _canonical_json(labels, row)
            match = "manifest hash"
        elif mutated == "admission":
            path = fixture / "admission.json"
            row = json.loads(path.read_text())
            row["labels_sha256"] = "0" * 64
            _canonical_json(path, row)
            match = "admission labels_sha256"
        else:
            path = fixture / "runs/e1.json"
            row = json.loads(path.read_text())
            row["_run"]["labels_sha256"] = "0" * 64
            _canonical_json(path, row)
            match = "_run.labels_sha256"
        out = tmp_path / f"{mutated}-score.json"
        proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(out))
        assert proc.returncode == 2, mutated
        assert match in proc.stderr
        assert not out.exists()


def test_run_record_for_a_task_not_admitted_first_is_refused(tmp_path):
    fixture = _fixture(tmp_path)
    admission_path = fixture / "admission.json"
    admission = json.loads(admission_path.read_text())
    admission["admitted"] = ["e1"]
    _canonical_json(admission_path, admission)
    proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic")
    assert proc.returncode == 2
    assert "not admitted first" in proc.stderr


def test_run_to_admission_hash_binding_mutation_fails_closed(tmp_path):
    fixture = _fixture(tmp_path)
    path = fixture / "runs/e2.json"
    row = json.loads(path.read_text())
    row["_run"]["admission_sha256"] = "0" * 64
    _canonical_json(path, row)
    proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic")
    assert proc.returncode == 2
    assert "_run.admission_sha256" in proc.stderr


def test_malformed_and_out_of_schema_inputs_refuse_without_traceback(tmp_path):
    cases = []
    fixture = _fixture(tmp_path / "bad-json")
    (fixture / "frozen/labels.json").write_text("{not json", encoding="utf-8")
    cases.append((fixture, "not readable JSON"))

    fixture = _fixture(tmp_path / "wrong-schema")
    path = fixture / "frozen/floors.json"
    row = json.loads(path.read_text())
    row["schema"] = "assay.v2.floors/not-this-draft"
    _canonical_json(path, row)
    cases.append((fixture, "schema must be"))

    fixture = _fixture(tmp_path / "unknown-class")
    path = fixture / "frozen/labels.json"
    row = json.loads(path.read_text())
    row["truth"]["e1"] = ["NOT_A_DEFECT"]
    _canonical_json(path, row)
    cases.append((fixture, "unknown defect class"))

    fixture = _fixture(tmp_path / "unexpected-run-file")
    (fixture / "runs/notes.txt").write_text("not run evidence", encoding="utf-8")
    cases.append((fixture, "unexpected non-JSON file"))

    for index, (root, match) in enumerate(cases):
        proc = _cli("score", "--evidence-root", str(root), "--allow-synthetic")
        assert proc.returncode == 2, index
        assert match in proc.stderr
        assert "Traceback" not in proc.stderr


def test_malformed_score_artifact_and_exact_content_mutation_fail_closed(tmp_path):
    fixture = _fixture(tmp_path)
    expected = tmp_path / "score.json"
    made = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(expected))
    assert made.returncode == 0, made.stderr

    malformed = tmp_path / "malformed-score.json"
    malformed.write_text("{not json", encoding="utf-8")
    proc = _cli(
        "check",
        "--evidence-root",
        str(fixture),
        "--expected",
        str(malformed),
        "--scratch-dir",
        str(tmp_path / "scratch1"),
        "--allow-synthetic",
    )
    assert proc.returncode == 2
    assert "not readable JSON" in proc.stderr
    assert not (tmp_path / "scratch1/recomputed-score.json").exists()

    wrong_schema = tmp_path / "wrong-schema-score.json"
    wrong_schema.write_text(json.dumps({"schema": "assay.v2.score/not-this-draft"}), encoding="utf-8")
    proc = _cli(
        "check",
        "--evidence-root",
        str(fixture),
        "--expected",
        str(wrong_schema),
        "--scratch-dir",
        str(tmp_path / "scratch2"),
        "--allow-synthetic",
    )
    assert proc.returncode == 2
    assert "schema must be" in proc.stderr

    mutated = json.loads(expected.read_text())
    mutated["seed"] = 12
    mutated_path = tmp_path / "mutated-score.json"
    _canonical_json(mutated_path, mutated)
    proc = _cli(
        "check",
        "--evidence-root",
        str(fixture),
        "--expected",
        str(mutated_path),
        "--scratch-dir",
        str(tmp_path / "scratch3"),
        "--allow-synthetic",
    )
    assert proc.returncode == 1
    assert "differs" in proc.stderr
    assert (tmp_path / "scratch3/recomputed-score.json").exists()


def test_score_manifest_rejects_unexpected_extra_entries(tmp_path):
    fixture = _fixture(tmp_path)
    manifest_path = fixture / "frozen/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["nonexistent-extra.json"] = "0" * 64
    _canonical_json(manifest_path, manifest)
    out = tmp_path / "score.json"
    proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(out))
    assert proc.returncode == 2
    assert "manifest records unexpected entries" in proc.stderr
    assert "nonexistent-extra.json" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not out.exists()


def test_no_real_v2_outcome_evidence_exists_on_this_prefreeze_branch():
    assert not (ROOT / "results/v2/score.json").exists()
    assert not (ROOT / "results/v2/runs").exists()
    assert not (ROOT / "results/v2/frozen").exists()
    assert not (ROOT / "results/v2/admission.json").exists()


def test_output_inside_evidence_or_canonical_tree_is_refused(tmp_path):
    fixture = _fixture(tmp_path)
    for out in (
        fixture / "score.json",
        fixture / "runs/score.json",
        ROOT / "results/v2/score.json",
        ROOT / "results/v2_labels/score.json",
    ):
        proc = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(out))
        assert proc.returncode == 2, out
        assert "inside" in proc.stderr
        assert not out.exists()

    expected = tmp_path / "score.json"
    made = _cli("score", "--evidence-root", str(fixture), "--allow-synthetic", "--out", str(expected))
    assert made.returncode == 0, made.stderr
    proc = _cli(
        "check",
        "--evidence-root",
        str(fixture),
        "--expected",
        str(expected),
        "--scratch-dir",
        str(fixture / "scratch"),
        "--allow-synthetic",
    )
    assert proc.returncode == 2
    assert "inside the evidence root" in proc.stderr
    assert not (fixture / "scratch/recomputed-score.json").exists()
