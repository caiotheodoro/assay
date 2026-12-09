"""Synthetic ordering and power-input tests for the unregistered v2 study."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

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
