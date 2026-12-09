"""Repository hygiene gates that inspect the branch, not only its working tree."""

from __future__ import annotations

import configparser
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = "8350a28d5d80991b048e89da71018a67e64b6ca9"

# These are either frozen measurement inputs/harnesses, or files in the active
# containment/approval lane that this branch must not edit. The actual frozen
# script names are pinned here; the older gate named files that do not exist.
FORBIDDEN_TOUCH = {
    "pyproject.toml",
    "uv.lock",
    "docs/PRE-REGISTRATION-V2-HELDOUT.md",
    "docs/PRE-REGISTRATION-R8-REBUILD.md",
    "docs/PRE-REGISTRATION-R9-REBUILD.md",
    "scripts/v2_heldout.py",
    "scripts/r8_rebuild_heldout.py",
    "scripts/r9_rebuild_register.py",
    "src/assay/heldout.py",
    "src/assay/rebuild.py",
    "src/assay/sweep.py",
    "src/assay/metrics.py",
    "src/assay/costs/__init__.py",
    "src/assay/sandbox.py",
    "src/assay/adapters/inspect_ai_adapter.py",
}

FORBIDDEN_PREFIXES = (
    "results/v2_heldout/frozen/",
    "results/v2_heldout/runs/",
    "results/r8_rebuild/frozen/",
    "results/r8_rebuild/runs/",
    "results/r9_rebuild_register/frozen/",
    "results/r9_rebuild_register/runs/",
)

FORBIDDEN_ARTIFACTS = {
    "results/v2_heldout/score.json",
    "results/v2_heldout/benchguard.json",
    "results/r8_rebuild/score.json",
    "results/r9_rebuild_register/score.json",
}

EXPECTED_RUFF_EXCLUDES = {
    "src/assay/heldout.py",
    "src/assay/rebuild.py",
    "src/assay/sweep.py",
    "src/assay/metrics.py",
    "src/assay/costs/__init__.py",
    "scripts/v2_heldout.py",
    "scripts/r8_rebuild_heldout.py",
    "scripts/r9_rebuild_register.py",
    "src/assay/sandbox.py",
    "src/assay/adapters/inspect_ai_adapter.py",
}

EXPECTED_MYPY_PROJECT_IGNORES = {
    "assay.heldout",
    "assay.rebuild",
    "assay.sweep",
    "assay.metrics",
    "assay.costs",
    "assay.costs.*",
    "assay.sandbox",
    "assay.adapters.inspect_ai_adapter",
}

EXPECTED_MYPY_OPTIONAL_IMPORT_IGNORES = {
    "inspect_ai.*",
    "inspect_evals.*",
    "openenv.*",
    "gradio.*",
    "torch.*",
    "transformers.*",
    "trl.*",
    "peft.*",
    "datasets.*",
    "nltk.*",
    "tau2.*",
    "pandas.*",
    "huggingface_hub.*",
    "echo_env.*",
    "textarena_env.*",
    "loguru.*",
}


def committed_branch_diff() -> list[str]:
    proc = subprocess.run(
        ["git", "diff", "--name-only", f"{BASE}...HEAD"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        pytest.skip(f"not a git checkout containing the branch base: {proc.stderr.strip()}")
    return proc.stdout.splitlines()


def test_committed_branch_diff_does_not_touch_frozen_or_active_lane_files():
    changed = committed_branch_diff()
    direct = set(changed) & (FORBIDDEN_TOUCH | FORBIDDEN_ARTIFACTS)
    prefixed = [path for path in changed if path.startswith(FORBIDDEN_PREFIXES)]
    assert not direct
    assert not prefixed


def test_hygiene_gate_names_the_real_frozen_scripts():
    for path in ("scripts/v2_heldout.py", "scripts/r8_rebuild_heldout.py", "scripts/r9_rebuild_register.py"):
        assert (ROOT / path).is_file(), path
    for wrong in ("scripts/run_v2_heldout.py", "scripts/freeze_v2_heldout.py", "scripts/r8_rebuild.py"):
        assert not (ROOT / wrong).exists(), wrong


def test_ruff_exclusion_set_is_exact_and_limited_to_frozen_or_active_lane_files():
    config = tomllib.loads((ROOT / "ruff.toml").read_text())
    assert set(config["extend-exclude"]) == EXPECTED_RUFF_EXCLUDES


def test_mypy_exclusion_sets_are_exact_and_do_not_hide_project_modules():
    parser = configparser.ConfigParser()
    parser.read(ROOT / "mypy.ini")
    project_ignores = set()
    optional_import_ignores = set()
    for section in parser.sections():
        if not section.startswith("mypy-"):
            continue
        module = section.removeprefix("mypy-")
        if parser[section].get("ignore_errors") == "True":
            project_ignores.add(module)
        if parser[section].get("ignore_missing_imports") == "True":
            optional_import_ignores.add(module)
    assert project_ignores == EXPECTED_MYPY_PROJECT_IGNORES
    assert optional_import_ignores == EXPECTED_MYPY_OPTIONAL_IMPORT_IGNORES


def logical_lines(path: str) -> int:
    return len((ROOT / path).read_text().splitlines())


GOVERNED_SIZE_DEFERRALS = {
    "src/assay/sweep.py": (
        "byte-frozen as registered detector evidence input; splitting it requires the owner-approved "
        "freeze-test amendment"
    ),
    "src/assay/sandbox.py": "active containment/approval lane; this branch may not edit it",
}


def test_no_module_over_800_lines():
    oversized = {}
    for path in sorted((ROOT / "src/assay").rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        lines = logical_lines(rel)
        if rel in GOVERNED_SIZE_DEFERRALS:
            assert lines > 800, f"{rel} can now be split or the deferral must be removed"
            continue
        if lines > 800:
            oversized[rel] = lines
    assert not oversized
    assert set(GOVERNED_SIZE_DEFERRALS) == {"src/assay/sweep.py", "src/assay/sandbox.py"}
    assert logical_lines("src/assay/auditor.py") <= 800
    assert logical_lines("src/assay/auditor_semantics.py") <= 800


def test_governed_module_size_boundaries_are_documented_exactly():
    changelog = ROOT / "docs/changelog/144-infra-provenance-and-reproduction-correction.md"
    assert changelog.is_file()
    text = changelog.read_text()
    for path, reason in GOVERNED_SIZE_DEFERRALS.items():
        assert path in text
        assert reason.split(";")[0] in text
    assert "src/assay/auditor.py" in text
    assert "byte-identical" in text


def test_lint_tools_are_locked():
    pyproject = tomllib.loads((ROOT / "tools/lint/pyproject.toml").read_text())
    dev = pyproject["dependency-groups"]["dev"]
    assert dev == ["ruff==0.14.8", "mypy==1.18.1", "types-PyYAML==6.0.12.20250915"]
    assert all("==" in dependency for dependency in dev)
    lock_path = ROOT / "tools/lint/uv.lock"
    assert lock_path.is_file()
    lock = tomllib.loads(lock_path.read_text())
    root_package = next(package for package in lock["package"] if package["name"] == "assay-lint-tools")
    specifiers = {
        requirement["name"]: requirement["specifier"] for requirement in root_package["metadata"]["requires-dev"]["dev"]
    }
    assert specifiers == {
        "ruff": "==0.14.8",
        "mypy": "==1.18.1",
        "types-pyyaml": "==6.0.12.20250915",
    }
