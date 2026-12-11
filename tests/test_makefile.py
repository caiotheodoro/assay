"""Static checks for the reproduction entry points."""

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def lines(target: str) -> list[str]:
    text = (ROOT / "Makefile").read_text()
    m = re.search(rf"^{re.escape(target)}:.*?(?=^\S|\Z)", text, flags=re.M | re.S)
    assert m, target
    return [
        line.strip() for line in m.group(0).splitlines()[1:] if line.strip().startswith(("uv ", "ASSAY_", "python "))
    ]


def test_makefile_exposes_the_documented_targets():
    text = (ROOT / "Makefile").read_text()
    for target in ("lint", "fetch", "test", "validate", "validate-corpus", "reproduce", "reproduce-v2"):
        assert re.search(rf"^{target}:", text, flags=re.M)


def test_lint_uses_the_separate_locked_project_not_the_frozen_root_lock():
    text = (ROOT / "Makefile").read_text()
    assert "--project tools/lint" in text
    assert "--locked" in text
    assert "uv lock --project tools/lint" not in text
    assert (ROOT / "tools/lint/uv.lock").exists()
    assert "ruff==0.14.8" in (ROOT / "tools/lint/pyproject.toml").read_text()
    assert "mypy==1.18.1" in (ROOT / "tools/lint/pyproject.toml").read_text()


def test_reproduce_is_one_command_and_exact_comparison():
    steps = "\n".join(lines("reproduce"))
    assert "scripts/tau2_fetch.py" in "\n".join(lines("fetch"))
    assert "scripts/full_run.py" in steps
    assert "--resamples 10000 --seed 11" in steps
    assert "scripts/repro_diff.py" in steps
    assert "ASSAY_APPROVE_ALL" in steps


def target_block(target: str) -> str:
    text = (ROOT / "Makefile").read_text()
    m = re.search(rf"^{re.escape(target)}:.*?(?=^\S|\Z)", text, flags=re.M | re.S)
    assert m, target
    return m.group(0)


def test_reproduce_v2_is_coherent_about_absent_future_outcome_and_present_artifact():
    block = target_block("reproduce-v2")
    assert "results/v2/score.json" in block
    assert "scripts/v2_study.py" not in block
    assert "does not exist on this branch" in block
    assert "exists without the score artifact" in block
    assert "exists but is not an evidence directory" in block
    assert "no standalone safe scratch-output scorer" not in block
    assert "scripts/v2_score.py check" in block
    assert "--evidence-root results/v2" in block
    assert "--expected results/v2/score.json" in block
    assert "--scratch-dir" in block
    assert "--allow-synthetic" not in block
    assert "exit 0" in block
    assert "exit 1" in block
    assert not (ROOT / "results/v2").exists(), "this branch intentionally has no future-v2 evidence or outcome artifact"
    proc = subprocess.run(["make", "reproduce-v2"], cwd=ROOT, text=True, capture_output=True)
    assert proc.returncode == 0, proc.stderr
    assert "skipped" in proc.stdout
    assert "nothing to reproduce" in proc.stdout


def test_validate_corpus_is_structural_full_coverage_not_exact_stochastic_comparison():
    block = target_block("validate-corpus")
    assert "scripts/full_run.py" in block
    assert "scripts/check_full_corpus.py" in block
    assert "--expected-run results/full_run.json" in block
    assert "scripts/repro_diff.py" not in block
    assert "scripts/intervals.py" not in block
    assert "--allow-reduced" not in block


def test_ci_retires_the_impossible_exact_stochastic_reproduction_invariant():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "results-are-reproducible" not in workflow
    assert not re.search(r"^  exact-headline-reproduction:", workflow, flags=re.M)
    assert "--allow-reduced" not in workflow
    assert "continue-on-error" not in workflow
    assert not re.search(r"^\s*run: make reproduce$", workflow, flags=re.M)
    assert re.search(r"^\s*run: make reproduce-v2$", workflow, flags=re.M)
    assert "docs/changelog/148-wordle-reproduction-erratum.md" in workflow
    assert "make lint" in workflow
    assert re.search(r"^  full-corpus-validation:", workflow, flags=re.M)
    assert "run: make validate-corpus" in workflow
    assert not re.search(r"^\s*run: make reproduce$", workflow, flags=re.M)
    assert "scripts/check_full_corpus.py --help" in workflow
    assert "os: [ubuntu-latest, macos-latest]" in workflow
    assert "actions/cache@v4" in workflow


def test_intervals_args_match_the_committed_artifact():
    recipe = "\n".join(lines("reproduce"))
    intervals = json.loads((ROOT / "results/intervals.json").read_text())
    assert f"--resamples {intervals['resamples']} --seed {intervals['seed']}" in recipe
    assert (intervals["resamples"], intervals["seed"]) == (10000, 11)


def test_reproduce_v2_fails_closed_on_partial_future_evidence(tmp_path):
    makefile = tmp_path / "Makefile"
    makefile.write_text((ROOT / "Makefile").read_text())
    evidence = tmp_path / "results" / "v2"
    evidence.mkdir(parents=True)
    proc = subprocess.run(["make", "-f", str(makefile), "reproduce-v2"], cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode != 0
    assert "exists without the score artifact" in proc.stderr


def test_reproduce_v2_fails_closed_when_evidence_path_is_not_a_directory(tmp_path):
    makefile = tmp_path / "Makefile"
    makefile.write_text((ROOT / "Makefile").read_text())
    results = tmp_path / "results"
    results.mkdir()
    (results / "v2").write_text("not a directory")
    proc = subprocess.run(["make", "-f", str(makefile), "reproduce-v2"], cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode != 0
    assert "not an evidence directory" in proc.stderr


def test_reproduce_v2_refuses_a_dangling_symlink_at_the_evidence_path(tmp_path):
    makefile = tmp_path / "Makefile"
    makefile.write_text((ROOT / "Makefile").read_text())
    results = tmp_path / "results"
    results.mkdir()
    (results / "v2").symlink_to(tmp_path / "absent-target")
    proc = subprocess.run(["make", "-f", str(makefile), "reproduce-v2"], cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode != 0
    assert "symlink" in proc.stderr
    assert "anomalous partial evidence" in proc.stderr
    assert "does not exist on this branch" not in proc.stdout


def test_reproduce_v2_refuses_a_symlink_even_when_it_resolves_to_a_real_directory(tmp_path):
    makefile = tmp_path / "Makefile"
    makefile.write_text((ROOT / "Makefile").read_text())
    results = tmp_path / "results"
    results.mkdir()
    real = tmp_path / "real-v2"
    real.mkdir()
    (real / "score.json").write_text("{}")
    (results / "v2").symlink_to(real)
    proc = subprocess.run(["make", "-f", str(makefile), "reproduce-v2"], cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode != 0
    assert "symlink" in proc.stderr


def test_reproduce_v2_refuses_a_dangling_symlink_at_the_score_artifact(tmp_path):
    makefile = tmp_path / "Makefile"
    makefile.write_text((ROOT / "Makefile").read_text())
    evidence = tmp_path / "results" / "v2"
    evidence.mkdir(parents=True)
    (evidence / "score.json").symlink_to(tmp_path / "absent-target")
    proc = subprocess.run(["make", "-f", str(makefile), "reproduce-v2"], cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode != 0
    assert "score.json is a symlink" in proc.stderr


def test_reproduce_v2_refuses_a_symlinked_score_artifact_that_resolves(tmp_path):
    makefile = tmp_path / "Makefile"
    makefile.write_text((ROOT / "Makefile").read_text())
    evidence = tmp_path / "results" / "v2"
    evidence.mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text("{}")
    (evidence / "score.json").symlink_to(elsewhere)
    proc = subprocess.run(["make", "-f", str(makefile), "reproduce-v2"], cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode != 0
    assert "score.json is a symlink" in proc.stderr
