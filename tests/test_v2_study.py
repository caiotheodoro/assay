"""Synthetic end-to-end tests for v2 scoring guards. They write only under tmp_path."""

from __future__ import annotations

import json
import os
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


# -- fresh comparator draft1 archive admission tests ---------------------------


def _draft1_record(task: str = "task-a") -> dict:
    return {
        "schema": "assay.v2.comparator-output/draft1",
        "tool": "toy_comparator",
        "task": task,
        "comparator_categories": ["synthetic-category"],
        "raw_output_sha256": "0" * 64,
        "license_note": {"status": "synthetic", "note": "no comparator output is distributed"},
        "command": {
            "schema": "assay.v2.command-provenance/draft1",
            "tool": "toy_comparator",
            "argv": ["toy-comparator", "audit", task],
            "cwd": "/synthetic",
            "commit": "synthetic-pin",
            "host_arch": "x86_64",
            "started_utc": "2026-01-01T00:00:00Z",
            "finished_utc": "2026-01-01T00:00:01Z",
            "default_config": True,
        },
    }


def _write_draft1(path: Path, task: str, **changes) -> bytes:
    row = _draft1_record(task)
    row.update(changes)
    data = (json.dumps(row, sort_keys=True) + "\n").encode("utf-8")
    path.write_bytes(data)
    return data


def test_valid_flat_draft1_archive_preserves_digest_and_static_nonclaims(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    first_bytes = _write_draft1(archive / "b.json", "task-b")
    second_bytes = _write_draft1(archive / "a.json", "task-a")
    result = v2_study.validate_comparator_output_archive(archive)
    assert result["valid"] is True
    assert result["admission_status"] == "VALID_STATIC_ADMISSION"
    assert result["error_details"] == []
    assert result["execution_performed"] is False
    assert result["static_validation_only"] is True
    assert result["records"] == 2
    assert result["tasks"] == ["task-a", "task-b"]
    import hashlib

    assert result["file_sha256"] == {
        "a.json": hashlib.sha256(second_bytes).hexdigest(),
        "b.json": hashlib.sha256(first_bytes).hexdigest(),
    }
    material = json.dumps(result["file_sha256"], sort_keys=True, separators=(",", ":")).encode()
    assert result["archive_sha256"] == hashlib.sha256(material).hexdigest()
    assert result == v2_study.validate_comparator_output_archive(archive)


def test_single_regular_file_root_remains_valid_compatibility_case(tmp_path):
    record = tmp_path / "one.record"
    _write_draft1(record, "task-a")
    result = v2_study.validate_comparator_output_archive(record)
    assert result["valid"] is True
    assert result["records"] == 1


def test_wrong_missing_schema_duplicate_task_and_strict_codec_invalidity(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    _write_draft1(archive / "wrong.json", "task-a", schema="assay.v2.comparator-output/draft2")
    row = _draft1_record("task-b")
    del row["schema"]
    (archive / "missing.json").write_text(json.dumps(row) + "\n", encoding="utf-8")
    result = v2_study.validate_comparator_output_archive(archive)
    assert result["valid"] is False
    assert result["admission_status"] == "INVALID_EVIDENCE"
    codes = {detail["code"] for detail in result["error_details"]}
    assert {"E_SCHEMA_WRONG", "E_SCHEMA_MISSING"} <= codes

    archive = tmp_path / "duplicates"
    archive.mkdir()
    _write_draft1(archive / "one.json", "task-a")
    _write_draft1(archive / "two.json", "task-a")
    result = v2_study.validate_comparator_output_archive(archive)
    assert result["admission_status"] == "INVALID_EVIDENCE"
    assert any(detail["code"] == "E_DUPLICATE_TASK" for detail in result["error_details"])

    archive = tmp_path / "duplicate-keys"
    archive.mkdir()
    original = json.loads(json.dumps(_draft1_record("task-a")))
    text = json.dumps(original, sort_keys=True, separators=(",", ":"))
    insertion = '"task":"task-a","task":"task-a",'
    assert '"task":"task-a"' in text
    (archive / "dup.json").write_text(text.replace('"task":"task-a",', insertion, 1), encoding="utf-8")
    result = v2_study.validate_comparator_output_archive(archive)
    assert result["admission_status"] == "INVALID_EVIDENCE"
    assert any(detail["code"] == "E_JSON_DUPLICATE_KEY" for detail in result["error_details"])


def test_archive_schema_still_rejects_bad_provenance_and_secret_spellings(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    bad_time = _draft1_record("bad-time")
    bad_time["command"]["started_utc"] = "not-a-timestamp"
    (archive / "bad-time.json").write_text(json.dumps(bad_time), encoding="utf-8")
    secret = _draft1_record("secret")
    secret["command"]["argv"].append("--api-key=redacted-shape")
    (archive / "secret.json").write_text(json.dumps(secret), encoding="utf-8")
    result = v2_study.validate_comparator_output_archive(archive)
    assert result["valid"] is False
    assert result["admission_status"] == "INVALID_EVIDENCE"
    assert any("started_utc" in error for error in result["errors"])
    assert any("secret-valued flags" in error for error in result["errors"])


def test_hostile_fifo_cli_is_prompt_structured_and_traceback_free(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    _write_draft1(archive / "valid.json", "task-a")
    os.mkfifo(archive / "zfifo.json")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/v2_study.py"), "validate-comparator-archive", str(archive)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=5,
    )
    assert proc.returncode == 2
    assert "Traceback" not in proc.stderr
    report = json.loads(proc.stdout)
    assert report["admission_status"] == "ADMISSION_REFUSED"
    assert any(detail["code"] == "E_ENTRY_SPECIAL" for detail in report["error_details"])
    assert report["file_sha256"] == {}
    assert report["execution_performed"] is False
    assert report["static_validation_only"] is True
    assert not (ROOT / "results/v2").exists()
    assert not (ROOT / "results/v2_labels").exists()
