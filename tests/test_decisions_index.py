"""The generated decision index must regenerate byte-for-byte."""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DATE = "2026-01-02"


def test_decisions_index_reproduces():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/decisions_index.py"), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_every_fragment_has_exactly_one_row():
    index = (ROOT / "docs/DECISIONS.md").read_text()
    fragments = sorted(p.name for p in (ROOT / "docs/changelog").glob("*.md") if re.match(r"\d+-", p.name))
    assert fragments
    for name in fragments:
        assert index.count(f"changelog/{name}") == 1, name


def test_index_is_generated():
    test_decisions_index_reproduces()


def test_index_marks_retracted_rows_as_historical_context():
    index = (ROOT / "docs/DECISIONS.md").read_text()
    assert "A retracted phrase inside a row is historical context, not a live claim" in index


def test_every_changelog_fragment_has_a_row():
    test_every_fragment_has_exactly_one_row()


def test_dates_and_superseded_cells_are_present():
    rows = [line for line in (ROOT / "docs/DECISIONS.md").read_text().splitlines() if line.startswith("| [")]
    assert len(rows) >= 90
    assert all(re.search(r"\| \d{4}-\d{2}-\d{2} \|", row) for row in rows)
    sup = json.loads((ROOT / "docs/decisions_superseded.json").read_text())["superseded_by"]
    for name, later in sup.items():
        row = next(row for row in rows if f"changelog/{name}" in row)
        cells = [x.strip() for x in row.strip("|").split("|")]
        assert len(cells) >= 5
        assert later.split()[0] in cells[3]


# ---- provenance portability fixtures -------------------------------------


def fixture_digest(date: str, fragment_bytes: bytes) -> str:
    h = hashlib.sha256()
    h.update(b"assay.decision-date/v1\0")
    h.update(date.encode("ascii"))
    h.update(b"\0")
    h.update(fragment_bytes)
    return h.hexdigest()


def write_cache(path: Path, entries: dict[str, dict[str, str]]) -> None:
    payload = {
        "schema": "assay.decision-dates/v1",
        "provenance_digest": "sha256(assay.decision-date/v1 NUL date NUL fragment-bytes)",
        "fragments": entries,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def run_index(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(root / "scripts/decisions_index.py"), *args],
        cwd=root,
        text=True,
        capture_output=True,
    )


def run_git(root: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, env=env, check=True)


def make_fixture_repo(path: Path) -> Path:
    """A one-decision repository with a committed cache and generated output."""

    source = path / "source"
    (source / "scripts").mkdir(parents=True)
    (source / "docs/changelog").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts/decisions_index.py", source / "scripts/decisions_index.py")

    fragment_text = (
        "## Fixture decision\n\n**Decision.** Date provenance must survive shallow clones. "
        "See `results/present.json`, `results/missing.json`, `results/untracked.json`, "
        "and `results/pattern-*.json`.\n"
    )
    fragment = source / "docs/changelog/001-fixture.md"
    fragment.write_text(fragment_text, encoding="utf-8")
    (source / "results").mkdir()
    (source / "results/present.json").write_text("{}\n", encoding="utf-8")
    write_cache(
        source / "docs/decision_dates.json",
        {
            "001-fixture.md": {
                "date": FIXTURE_DATE,
                "provenance_sha256": fixture_digest(FIXTURE_DATE, fragment_text.encode("utf-8")),
            }
        },
    )
    proc = run_index(source)
    assert proc.returncode == 0, proc.stderr

    run_git(source, "init", "-q")
    run_git(source, "add", ".")
    env = dict(os.environ)
    env["GIT_AUTHOR_DATE"] = f"{FIXTURE_DATE}T00:00:00+00:00"
    env["GIT_COMMITTER_DATE"] = f"{FIXTURE_DATE}T00:00:00+00:00"
    run_git(
        source,
        "-c",
        "user.name=Decision Test",
        "-c",
        "user.email=decision-test@example.invalid",
        "commit",
        "-qm",
        "fixture",
        env=env,
    )
    return source


def clone_repo(source: Path, dest: Path, shallow: bool = False) -> Path:
    args = ["git", "clone", "-q"]
    if shallow:
        args += ["--depth", "1"]
    args += [source.as_uri(), str(dest)]
    subprocess.run(args, text=True, capture_output=True, check=True)
    return dest


def export_archive(source: Path, dest: Path) -> Path:
    proc = subprocess.run(
        ["git", "archive", "--format=tar", "HEAD"],
        cwd=source,
        capture_output=True,
        check=True,
    )
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as archive:
        archive.extractall(dest)
    return dest


git_required = pytest.mark.skipif(
    shutil.which("git") is None,
    reason="git is required for provenance portability tests",
)


def fixture_row(root: Path) -> str:
    generated = (root / "docs/DECISIONS.md").read_text(encoding="utf-8")
    return next(line for line in generated.splitlines() if "changelog/001-fixture.md" in line)


@git_required
def test_absent_literal_artifacts_are_marked_but_patterns_are_not(tmp_path):
    source = make_fixture_repo(tmp_path)
    row = fixture_row(source)
    assert "`results/present.json`" in row
    assert "`results/present.json` (absent)" not in row
    assert "`results/missing.json` (absent)" in row
    assert "`results/untracked.json` (absent)" in row
    assert "`results/pattern-*.json`" in row
    assert "`results/pattern-*.json` (absent)" not in row


@git_required
def test_staged_uncommitted_artifact_does_not_count_as_present_for_a_reader(tmp_path):
    source = make_fixture_repo(tmp_path)
    full = clone_repo(source, tmp_path / "full-staged-artifact")
    (full / "results/untracked.json").write_text("{}\n", encoding="utf-8")
    run_git(full, "add", "results/untracked.json")

    proc = run_index(full)
    assert proc.returncode == 0, proc.stderr
    assert "`results/untracked.json` (absent)" in fixture_row(full)

    run_git(
        full,
        "-c",
        "user.name=Decision Test",
        "-c",
        "user.email=decision-test@example.invalid",
        "commit",
        "-qm",
        "add artifact",
    )
    proc = run_index(full)
    assert proc.returncode == 0, proc.stderr
    row = fixture_row(full)
    assert "`results/untracked.json`" in row
    assert "`results/untracked.json` (absent)" not in row


@git_required
def test_exact_head_artifact_is_reader_visible_even_when_the_worktree_file_is_deleted(tmp_path):
    source = make_fixture_repo(tmp_path)
    full = clone_repo(source, tmp_path / "full-deleted-artifact")
    (full / "results/present.json").unlink()

    proc = run_index(full)
    assert proc.returncode == 0, proc.stderr
    row = fixture_row(full)
    assert "`results/present.json`" in row
    assert "`results/present.json` (absent)" not in row


@git_required
def test_shallow_clone_reproduces_from_committed_cache(tmp_path):
    source = make_fixture_repo(tmp_path)
    clone = clone_repo(source, tmp_path / "shallow", shallow=True)
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=clone, text=True, capture_output=True, check=True
    )
    assert shallow.stdout.strip() == "true"
    proc = run_index(clone, "--check")
    assert proc.returncode == 0, proc.stderr


@git_required
def test_git_archive_export_reproduces_without_git_metadata(tmp_path):
    source = make_fixture_repo(tmp_path)
    export = export_archive(source, tmp_path / "export")
    assert not (export / ".git").exists()
    proc = run_index(export, "--check")
    assert proc.returncode == 0, proc.stderr


@git_required
def test_archive_uncached_fragment_fails_closed_instead_of_using_current_time(tmp_path):
    source = make_fixture_repo(tmp_path)
    export = export_archive(source, tmp_path / "export")
    (export / "docs/changelog/002-uncached.md").write_text(
        "## Uncached\n\n**Decision.** This must not acquire today's date silently.\n", encoding="utf-8"
    )
    proc = run_index(export, "--check")
    assert proc.returncode == 2
    assert "outside a working tree" in proc.stderr


@git_required
def test_missing_cache_file_and_missing_committed_entry_fail_closed(tmp_path):
    source = make_fixture_repo(tmp_path)

    export = export_archive(source, tmp_path / "missing-file")
    (export / "docs/decision_dates.json").unlink()
    proc = run_index(export, "--check")
    assert proc.returncode == 2
    assert "missing committed decision-date cache" in proc.stderr

    full = clone_repo(source, tmp_path / "full-missing-entry")
    write_cache(full / "docs/decision_dates.json", {})
    proc = run_index(full, "--check")
    assert proc.returncode == 2
    assert "committed fragment docs/changelog/001-fixture.md is missing" in proc.stderr
    assert "refusing current-time fallback" in proc.stderr


@git_required
def test_cache_metadata_and_fragment_mutation_fail_closed(tmp_path):
    source = make_fixture_repo(tmp_path)

    mutated_metadata = export_archive(source, tmp_path / "mutated-metadata")
    cache_path = mutated_metadata / "docs/decision_dates.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    cache["fragments"]["001-fixture.md"]["date"] = "2026-01-03"
    cache_path.write_text(json.dumps(cache, indent=2) + "\n", encoding="utf-8")
    proc = run_index(mutated_metadata, "--check")
    assert proc.returncode == 2
    assert "provenance digest mismatch" in proc.stderr

    mutated_fragment = export_archive(source, tmp_path / "mutated-fragment")
    fragment = mutated_fragment / "docs/changelog/001-fixture.md"
    fragment.write_text(fragment.read_text(encoding="utf-8") + "\nA later ungoverned edit.\n", encoding="utf-8")
    proc = run_index(mutated_fragment, "--check")
    assert proc.returncode == 2
    assert "provenance digest mismatch" in proc.stderr


@git_required
def test_rebound_cache_metadata_fails_reproduction_even_with_matching_digest(tmp_path):
    source = make_fixture_repo(tmp_path)
    full = clone_repo(source, tmp_path / "full-rebound")
    fragment_bytes = (full / "docs/changelog/001-fixture.md").read_bytes()
    write_cache(
        full / "docs/decision_dates.json",
        {
            "001-fixture.md": {
                "date": "2026-01-03",
                "provenance_sha256": fixture_digest("2026-01-03", fragment_bytes),
            }
        },
    )
    proc = run_index(full, "--check")
    assert proc.returncode == 1
    assert "not regenerated output" in proc.stderr


@git_required
def test_new_uncommitted_fragment_may_use_current_utc_only_in_a_real_work_tree(tmp_path):
    source = make_fixture_repo(tmp_path)
    full = clone_repo(source, tmp_path / "full-uncommitted")
    (full / "docs/changelog/002-uncommitted.md").write_text(
        "## Uncommitted fixture\n\n**Decision.** A local row may use today's date before governance commits it.\n",
        encoding="utf-8",
    )
    before = datetime.now(UTC).date().isoformat()
    proc = run_index(full)
    after = datetime.now(UTC).date().isoformat()
    assert proc.returncode == 0, proc.stderr
    generated = (full / "docs/DECISIONS.md").read_text(encoding="utf-8")
    row = next(line for line in generated.splitlines() if "changelog/002-uncommitted.md" in line)
    date = row.split("|")[2].strip()
    assert date in {before, after}
    assert "only a new uncommitted fragment in a real working tree may use the current UTC date" in generated
