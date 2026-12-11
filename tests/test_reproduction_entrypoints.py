"""Archive-export and documentation consistency for reproduction entry points."""

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def materialize_clean_export(dest: Path) -> None:
    """Materialize the current tree without git metadata or local caches.

    The hosted CI job additionally performs the real `git archive HEAD` export;
    keeping this unit fixture working-tree based lets it test the bytes under
    review instead of the previous commit.
    """

    shutil.copytree(
        ROOT,
        dest,
        ignore=shutil.ignore_patterns(
            ".git", ".venv", ".tau2_cache", ".env", ".mypy_cache", ".ruff_cache", "__pycache__", ".pytest_cache"
        ),
    )


def test_reproduction_entrypoints_work_in_an_archive_like_export(tmp_path):
    export = tmp_path / "export"
    materialize_clean_export(export)
    assert (export / "Makefile").is_file()
    assert not (export / ".git").exists()

    dry_run = subprocess.run(
        ["make", "-n", "fetch", "validate", "validate-corpus", "reproduce", "reproduce-v2"],
        cwd=export,
        text=True,
        capture_output=True,
    )
    assert dry_run.returncode == 0, dry_run.stderr
    assert "scripts/tau2_fetch.py --fallback-mirror" in dry_run.stdout
    assert "scripts/check_full_corpus.py" in dry_run.stdout
    assert "scripts/repro_diff.py" in dry_run.stdout

    for script in ("scripts/repro_diff.py", "scripts/check_full_corpus.py", "scripts/tau2_fetch.py"):
        proc = subprocess.run(["python", script, "--help"], cwd=export, text=True, capture_output=True)
        assert proc.returncode == 0, proc.stderr


def test_public_make_commands_are_the_commands_the_entry_docs_advertise():
    readme = (ROOT / "README.md").read_text()
    agents = (ROOT / "AGENTS.md").read_text()
    reproduction = (ROOT / "docs/REPRODUCTION.md").read_text()
    for command in ("make fetch", "make validate", "make reproduce"):
        assert command in readme
        assert command in agents
    assert "make validate-corpus" in readme
    assert "make validate-corpus" in agents
    assert "make validate-corpus" in reproduction
    assert "make reproduce-v2" in reproduction
    assert "--allow-reduced" not in readme
    assert "--allow-reduced" not in reproduction


def test_ci_archive_job_executes_the_entrypoint_parse_check():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "git archive HEAD" in workflow
    assert "test ! -e .git" in workflow
    assert "make -n fetch validate validate-corpus reproduce reproduce-v2" in workflow
