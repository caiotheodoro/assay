"""Synthetic ordering and power-input tests for the unregistered v2 study."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v2_power  # noqa: E402
import v2_study  # noqa: E402


def test_power_inputs_are_faithful_and_binding_n_is_55():
    data = v2_power.power_inputs(ROOT)
    assert data["faithfulness_checks"]["external_8_sum"]["computed"] == 76.0
    assert data["faithfulness_checks"]["corpus_33_sum"]["computed"] == 417.0
    binding = data["floors"]["transferred_constant_floor"]
    assert binding["mean"] == 5.625
    assert binding["sample_sd"] == 14.8414
    assert binding["required_n_ceiling"] == 55
    assert data["minimum_admitted"] == 55
    assert data["draft"] is True and data["registration_input_only"] is True


def test_power_check_reproduces_committed_draft():
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_power.py"),
            "--check",
            "--draft",
            str(ROOT / "results/v2_preparation/power_inputs_draft.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True).stdout.strip()


def _commit_files(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(repo, "add", "--", *files)
    _git(repo, "commit", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _commit(repo: Path, name: str, text: str) -> str:
    return _commit_files(repo, {name: text}, name)


def test_registration_ordering_on_synthetic_git_history(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "synthetic@example.invalid")
    _git(repo, "config", "user.name", "Synthetic Test")
    detector_commit = _commit(repo, "detector.txt", "frozen detector\n")
    _git(repo, "tag", "v2-detector-freeze-test", detector_commit)
    registration_commit = _commit(repo, "protocol.md", "registration\n")
    _git(repo, "tag", "v2-prereg-test", registration_commit)
    first_run_commit = _commit(repo, "run.json", "{}\n")

    status = v2_study.ordering_status(repo, "v2-detector-freeze-test", "v2-prereg-test")
    assert status["detector_before_registration"] is True
    assert v2_study.registration_deposit_before_run(repo, registration_commit, first_run_commit) is True
    assert v2_study.label_freeze_before_probe(repo, registration_commit, first_run_commit) is True
    # Equality is not ordering: a tag pointing at the same commit cannot prove sequence.
    assert not v2_study.registration_deposit_before_run(repo, registration_commit, registration_commit)


def _synthetic_repo(path: Path) -> Path:
    path.mkdir()
    _git(path, "init")
    _git(path, "config", "user.email", "synthetic@example.invalid")
    _git(path, "config", "user.name", "Synthetic Test")
    return path


def test_mapping_freeze_before_comparator_output_on_synthetic_git_history(tmp_path):
    repo = _synthetic_repo(tmp_path / "ordered")
    mapping_commit = _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    output_commit = _commit(repo, "results/v2/auditor_runs/toy/task.json", "{}\n")
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "PASS"
    assert status["mapping_frozen_before_comparator_output"] is True
    assert status["first_mapping_addition_commit"] == mapping_commit
    assert status["first_comparator_output_commit"] == output_commit

    repo = _synthetic_repo(tmp_path / "output_first")
    first_output = _commit(repo, "results/v2/auditor_runs/toy/task.json", "{}\n")
    _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "FAIL"
    assert status["mapping_frozen_before_comparator_output"] is False
    assert status["first_comparator_output_commit"] == first_output

    repo = _synthetic_repo(tmp_path / "same_commit")
    _commit_files(
        repo,
        {
            "results/v2/frozen/auditor_mapping.json": "{}\n",
            "results/v2/auditor_runs/toy/task.json": "{}\n",
        },
        "same commit cannot prove order",
    )
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "FAIL"
    assert status["mapping_frozen_before_comparator_output"] is False

    repo = _synthetic_repo(tmp_path / "edited_after_output")
    _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    _commit(repo, "results/v2/auditor_runs/toy/task.json", "{}\n")
    edit_commit = _commit(repo, "results/v2/frozen/auditor_mapping.json", '{"edited": true}\n')
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "FAIL"
    assert status["addition_precedes_output"] is True
    assert status["post_output_mapping_commits"] == [edit_commit]
    assert status["mapping_frozen_before_comparator_output"] is False

    repo = _synthetic_repo(tmp_path / "no_output")
    _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "NO_COMPARATOR_OUTPUT"
    assert status["mapping_frozen_before_comparator_output"] is False
    assert status["guard_is_vacuous_until_comparator_output_exists"] is True


def test_once_only_run_record_guard():
    good = [{"task": "a", "_run": {"tag_commit": "x"}}, {"task": "b", "_run": {"tag_commit": "x"}}]
    assert v2_study.one_run_record_guard(good)["once_only"] is True
    bad = [*good, {"task": "a", "_run": {"tag_commit": "x"}}]
    assert v2_study.one_run_record_guard(bad)["duplicate_tasks"] == ["a"]
    assert v2_study.one_run_record_guard([{"task": "a"}])["records_missing_run_block"] == ["a"]


def test_real_outcome_commands_refuse_before_registration():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/v2_study.py"), "run"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "refuses" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (ROOT / "results/v2/runs").exists()
    assert not (ROOT / "results/v2/frozen").exists()


def test_bare_score_refuses_with_controlled_nonzero_exit():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/v2_study.py"), "score"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "score refuses" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (ROOT / "results/v2/score.json").exists()


def _pool() -> list[dict[str, str]]:
    return [
        {"task": f"{stratum}-{index}", "stratum": stratum, "source_pin": "synthetic-pin"}
        for stratum in ("inspect", "openenv")
        for index in range(4)
    ]


def test_frame_dry_run_is_deterministic_parameterized_and_hash_bound(tmp_path):
    first = v2_study.stratified_frame_dry_run(_pool(), ["inspect-0"], frame_size=5, seed=7)
    second = v2_study.stratified_frame_dry_run(_pool(), ["inspect-0"], frame_size=5, seed=7)
    assert first == second
    assert first["synthetic_fixture"] is True and first["not_a_real_frame"] is True
    assert len(first["tasks"]) == 5
    assert "inspect-0" not in {row["task"] for row in first["tasks"]}
    assert len(first["input_pool_sha256"]) == len(first["eligible_pool_sha256"]) == 64
    changed_exclusion = v2_study.stratified_frame_dry_run(_pool(), ["inspect-1"], frame_size=5, seed=7)
    assert changed_exclusion["exclusions_sha256"] != first["exclusions_sha256"]
    mutated_pool = [dict(row, source_pin="different-pin") if row["task"] == "inspect-0" else row for row in _pool()]
    changed_pool = v2_study.stratified_frame_dry_run(mutated_pool, ["inspect-0"], frame_size=5, seed=7)
    assert changed_pool["input_pool_sha256"] != first["input_pool_sha256"]
    assert {row["stratum"] for row in first["tasks"]} == {"inspect", "openenv"}
    with pytest.raises(ValueError, match="probe/outcome"):
        v2_study.stratified_frame_dry_run([{**_pool()[0], "nested": {"probe_results": []}}], [], frame_size=1, seed=7)
    with pytest.raises(ValueError, match="blank or missing"):
        v2_study.stratified_frame_dry_run([{**_pool()[0], "source_pin": "  "}], [], frame_size=1, seed=7)

    pool_path = tmp_path / "pool.json"
    exclusions_path = tmp_path / "excluded.json"
    out = tmp_path / "frame-dry-run.json"
    pool_path.write_text(json.dumps(_pool()))
    exclusions_path.write_text(json.dumps(["inspect-0"]))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_study.py"),
            "frame-dry-run",
            "--pool",
            str(pool_path),
            "--exclusions",
            str(exclusions_path),
            "--size",
            "5",
            "--seed",
            "7",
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
            str(ROOT / "scripts/v2_study.py"),
            "frame-dry-run",
            "--pool",
            str(pool_path),
            "--exclusions",
            str(exclusions_path),
            "--size",
            "5",
            "--synthetic",
            "--out",
            str(ROOT / "results/v2/frozen/frame.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "may not be written inside" in proc.stderr
    assert not (ROOT / "results/v2").exists()


def test_openedness_and_owner_decision_schemas_reject_blank_evidence():
    tasks = ["inspect-0", "openenv-0"]
    valid_openedness = {
        "schema": "assay.v2.openedness/draft1",
        "tasks": {
            "inspect-0": {
                "state": "attested_not_performed",
                "evidence": {"actor_role": "owner", "action": "attestation", "evidence": "signed note"},
            },
            "openenv-0": {"state": "not_provable", "reason": "shared workstation logs absent"},
        },
    }
    assert v2_study.validate_openedness(valid_openedness, tasks) == []
    blank = json.loads(json.dumps(valid_openedness))
    blank["tasks"]["inspect-0"]["evidence"]["evidence"] = "  "
    blank["tasks"]["openenv-0"]["reason"] = ""
    errors = v2_study.validate_openedness(blank, tasks)
    assert any("evidence.evidence is blank" in error for error in errors)
    assert any("not_provable requires" in error for error in errors)

    decisions = {
        "schema": "assay.v2.owner-decisions/draft1",
        "decisions": {
            key: {"decided_by_owner": True, "decision": "x", "owner_words": "y", "evidence": "z"}
            for key in v2_study.OWNER_DECISION_KEYS
        },
    }
    assert v2_study.validate_owner_decisions(decisions) == []
    decisions["decisions"]["frame"]["owner_words"] = ""
    decisions["decisions"]["deposit"]["decided_by_owner"] = False
    errors = v2_study.validate_owner_decisions(decisions)
    assert "frame.owner_words is blank" in errors
    assert "deposit: decided_by_owner must be true" in errors


def test_admission_dry_run_and_manifest_verification_surfaces(tmp_path):
    frame = {"tasks": [{"task": "a"}, {"task": "b"}, {"task": "c"}]}
    valid = {"schema": "assay.v2.admission-dry-run/draft1", "admitted": ["a"], "not_admitted": {"b": "image too large"}}
    result = v2_study.validate_admission_dry_run(frame, valid)
    assert result["valid"] is True and result["n_admitted"] == 1
    leaky = {
        "schema": "assay.v2.admission-dry-run/draft1",
        "admitted": ["a", "a", "outside"],
        "not_admitted": {"a": []},
        "dynamic": {"nested": {"probe_results": []}},
    }
    result = v2_study.validate_admission_dry_run(frame, leaky)
    assert result["valid"] is False
    assert any("probe/outcome" in error for error in result["errors"])
    assert any("duplicates" in error for error in result["errors"])
    assert any("outside the frame" in error for error in result["errors"])

    frozen = tmp_path / "frozen"
    frozen.mkdir()
    payload = frozen / "frame.json"
    payload.write_text("{}\n")
    digest = v2_study.sha256_file(payload)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"files": {"frame.json": digest}, "missing": []}))
    assert v2_study.verify_manifest_strict(frozen, manifest)["valid"] is True
    payload.write_text('{"mutated": true}\n')
    bad = v2_study.verify_manifest_strict(frozen, manifest)
    assert bad["valid"] is False and any("hash mismatch" in error for error in bad["errors"])
    manifest.write_text(json.dumps({"files": {"frame.json": digest}, "missing": ["floors.json"]}))
    incomplete = v2_study.verify_manifest_strict(frozen, manifest)
    assert incomplete["valid"] is False
    assert any("missing required files" in error for error in incomplete["errors"])


def test_every_real_outcome_command_refuses_before_registration_artifacts():
    for command in ("frame", "admit", "run", "comparator-pilot", "auditor"):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/v2_study.py"), command],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        assert proc.returncode == 2, command
        assert "refuses" in proc.stderr
        assert "Traceback" not in proc.stderr
    assert not (ROOT / "results/v2/runs").exists()
    assert not (ROOT / "results/v2/frozen").exists()
