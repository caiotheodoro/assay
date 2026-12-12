"""Adversarial tests for the narrow decision byte/date consistency cache."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "decision_custody.py"
CACHE_SCHEMA = "assay.decision-dates/v1"
DIGEST_FORMAT = "sha256(assay.decision-date/v1 NUL date NUL fragment-bytes)"
DATE = "2026-01-02"


def digest(date: str, fragment_bytes: bytes) -> str:
    out = hashlib.sha256()
    out.update(b"assay.decision-date/v1\0")
    out.update(date.encode("ascii"))
    out.update(b"\0")
    out.update(fragment_bytes)
    return out.hexdigest()


def run_custody(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, "--root", str(root)],
        text=True,
        capture_output=True,
    )


def write_cache(root: Path, entries: dict[str, dict[str, str]]) -> None:
    payload = {
        "schema": CACHE_SCHEMA,
        "provenance_digest": DIGEST_FORMAT,
        "fragments": entries,
    }
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs/decision_dates.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_fragment(root: Path, name: str, text: str) -> None:
    directory = root / "docs/changelog"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(text, encoding="utf-8")


def make_valid_root(root: Path, fragment_text: str = "whole fixture prose\n") -> dict[str, dict[str, str]]:
    write_fragment(root, "001-fixture.md", fragment_text)
    entries = {
        "001-fixture.md": {
            "date": DATE,
            "provenance_sha256": digest(DATE, fragment_text.encode()),
        }
    }
    write_cache(root, entries)
    return entries


def test_committed_cache_validates() -> None:
    proc = run_custody(ROOT, "check")
    assert proc.returncode == 0, proc.stderr


def test_valid_positive_control_works_in_an_archive_without_git(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    assert not (root / ".git").exists()

    proc = run_custody(root, "check")
    assert proc.returncode == 0, proc.stderr


def test_duplicate_numeric_prefixes_do_not_fail_when_full_filenames_differ(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    entries = make_valid_root(root)
    second_text = "another decision with the same numeric prefix\n"
    write_fragment(root, "001-other.md", second_text)
    entries["001-other.md"] = {
        "date": DATE,
        "provenance_sha256": digest(DATE, second_text.encode()),
    }
    write_cache(root, entries)

    proc = run_custody(root, "check")
    assert proc.returncode == 0, proc.stderr


def test_duplicate_json_keys_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    cache = root / "docs/decision_dates.json"
    text = cache.read_text(encoding="utf-8")
    duplicate = text.replace(
        '"schema": "assay.decision-dates/v1",',
        '"schema": "x",\n  "schema": "assay.decision-dates/v1",',
        1,
    )
    cache.write_text(duplicate, encoding="utf-8")

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert "duplicate JSON object key" in proc.stderr


def test_duplicate_entry_keys_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    cache = root / "docs/decision_dates.json"
    text = cache.read_text(encoding="utf-8")
    duplicate = text.replace(f'"date": "{DATE}",', f'"date": "{DATE}",\n      "date": "{DATE}",', 1)
    cache.write_text(duplicate, encoding="utf-8")

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert "duplicate JSON object key" in proc.stderr


@pytest.mark.parametrize(
    ("top_level_mutation", "message"),
    [
        (lambda payload: payload.update({"extra": True}), "top-level keys"),
        (lambda payload: payload.pop("schema"), "top-level keys"),
        (lambda payload: payload.__setitem__("schema", "wrong"), "schema"),
        (lambda payload: payload.__setitem__("provenance_digest", "wrong"), "digest declaration"),
    ],
)
def test_top_level_shape_is_exact(tmp_path: Path, top_level_mutation, message: str) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    cache = root / "docs/decision_dates.json"
    payload = json.loads(cache.read_text(encoding="utf-8"))
    top_level_mutation(payload)
    cache.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert message in proc.stderr


@pytest.mark.parametrize(
    ("entry_mutation", "message"),
    [
        (lambda entry: entry.update({"extra": True}), "exactly date and provenance_sha256"),
        (lambda entry: entry.pop("date"), "exactly date and provenance_sha256"),
        (lambda entry: entry.__setitem__("date", "2026-02-30"), "invalid calendar date"),
        (lambda entry: entry.__setitem__("date", "02 Jan 2026"), "invalid calendar date"),
        (lambda entry: entry.__setitem__("provenance_sha256", "0" * 63), "invalid digest shape"),
        (lambda entry: entry.__setitem__("provenance_sha256", "A" * 64), "invalid digest shape"),
    ],
)
def test_entry_shape_dates_and_digests_are_exact(tmp_path: Path, entry_mutation, message: str) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    cache = root / "docs/decision_dates.json"
    payload = json.loads(cache.read_text(encoding="utf-8"))
    entry_mutation(payload["fragments"]["001-fixture.md"])
    cache.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert message in proc.stderr


def test_missing_fragment_is_an_orphan_cache_entry(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    (root / "docs/changelog/001-fixture.md").unlink()

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert "cache entries without fragment files" in proc.stderr


def test_uncached_fragment_fails_closed_without_clock_or_git_inference(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    write_fragment(root, "002-new.md", "new uncached prose\n")

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert "fragment files without cache entries" in proc.stderr


def test_fragment_byte_mutation_fails_closed(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    write_fragment(root, "001-fixture.md", "mutated bytes\n")

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert "digest mismatch" in proc.stderr


def test_date_mutation_fails_closed_even_when_date_remains_valid(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    cache = root / "docs/decision_dates.json"
    payload = json.loads(cache.read_text(encoding="utf-8"))
    payload["fragments"]["001-fixture.md"]["date"] = "2026-01-03"
    cache.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    proc = run_custody(root, "check")
    assert proc.returncode == 2
    assert "digest mismatch" in proc.stderr


def test_add_appends_only_for_a_previously_uncached_fragment(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    entries = make_valid_root(root)
    new_text = "a genuinely new fragment\n"
    write_fragment(root, "002-new.md", new_text)

    proc = run_custody(root, "add", "002-new.md", "--date", "2026-01-04")
    assert proc.returncode == 0, proc.stderr

    payload = json.loads((root / "docs/decision_dates.json").read_text(encoding="utf-8"))
    assert payload["fragments"]["001-fixture.md"] == entries["001-fixture.md"]
    assert payload["fragments"]["002-new.md"] == {
        "date": "2026-01-04",
        "provenance_sha256": digest("2026-01-04", new_text.encode()),
    }
    assert run_custody(root, "check").returncode == 0


def test_add_refuses_to_update_an_existing_entry(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    before = (root / "docs/decision_dates.json").read_bytes()

    proc = run_custody(root, "add", "001-fixture.md", "--date", DATE)
    assert proc.returncode == 2
    assert "refusing to update" in proc.stderr
    assert (root / "docs/decision_dates.json").read_bytes() == before


def test_add_uses_no_current_time_default(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    root.mkdir()
    make_valid_root(root)
    write_fragment(root, "002-new.md", "new uncached prose\n")

    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "add", "002-new.md", "--root", str(root)],
        text=True,
        capture_output=True,
    )
    assert proc.returncode != 0
    assert "--date" in proc.stderr


def test_extraction_and_merge_machinery_is_deleted() -> None:
    for rel in (
        "scripts/decisions_index.py",
        "tests/test_decisions_index.py",
        "docs/decisions_superseded.json",
        "scripts/merge_changelog.py",
        "tests/test_changelog.py",
    ):
        assert not (ROOT / rel).exists(), rel


def test_static_decisions_guide_has_no_generated_index_surface() -> None:
    text = (ROOT / "docs/DECISIONS.md").read_text(encoding="utf-8")
    assert "There is no extracted decision index." in text
    assert "byte/date consistency cache" in text
    assert "Generated by `scripts/decisions_index.py`" not in text
    assert "| # | Date (UTC) | Decision | Superseded by | Artifacts |" not in text
    assert "changelog/" not in "\n".join(line for line in text.splitlines() if line.startswith("| ["))


def test_changelog_has_no_generated_fragment_duplication_tail() -> None:
    text = (ROOT / "docs/CHANGELOG.md").read_text(encoding="utf-8")
    assert "<!-- fragments below; edit docs/changelog/, not here -->" not in text
    assert "<!-- from " not in text
    assert "Continuation history lives in `docs/changelog/`." in text
