"""Repository hygiene gates that inspect the branch, not only its working tree."""

from __future__ import annotations

import configparser
import io
import subprocess
import tokenize
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = "8350a28d5d80991b048e89da71018a67e64b6ca9"

# These are either frozen measurement inputs/harnesses, or files in the active
# containment/approval adapter lane that this branch must not edit. The actual frozen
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
    "src/assay/metrics.py",
    "src/assay/costs/__init__.py",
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
    "src/assay/metrics.py",
    "src/assay/costs/__init__.py",
    "scripts/v2_heldout.py",
    "scripts/r8_rebuild_heldout.py",
    "scripts/r9_rebuild_register.py",
    "src/assay/adapters/inspect_ai_adapter.py",
}

EXPECTED_MYPY_PROJECT_IGNORES = {
    "assay.heldout",
    "assay.rebuild",
    "assay.metrics",
    "assay.costs",
    "assay.costs.*",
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


_TOKEN_IGNORED_FOR_SIZE = {
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
}


def logical_line_count(source: str) -> int:
    """Count token-bearing lines, so comments and whitespace cannot resize a module.

    Generated files receive no exemption: every Python file under `src/assay` is
    counted by the same token stream. The physical-line check below remains in
    force as well, so moving implementation text into comments cannot satisfy
    one metric while evading the other.
    """

    lines = set()
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token in tokens:
        if token.type not in _TOKEN_IGNORED_FOR_SIZE:
            lines.add(token.start[0])
    return len(lines)


def logical_lines(path: str) -> int:
    return logical_line_count((ROOT / path).read_text())


def physical_lines(path: str) -> int:
    return len((ROOT / path).read_text().splitlines())


def test_logical_line_accounting_ignores_comments_and_has_no_generated_file_escape():
    source = "x = 1\n# a comment\n\n# generated by a tool; do not edit\ny = 2\n"
    assert logical_line_count(source) == 2
    with_generated_marker = source.replace("# generated", "# code-generated")
    assert logical_line_count(with_generated_marker) == 2


def test_no_module_over_800_lines():
    oversized = {}
    for path in sorted((ROOT / "src/assay").rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        logical = logical_lines(rel)
        physical = physical_lines(rel)
        if logical > 800 or physical > 800:
            oversized[rel] = {"logical": logical, "physical": physical}
    assert not oversized
    assert not (ROOT / "src/assay/auditor.py").exists()
    assert logical_lines("src/assay/auditor_semantics.py") <= 800


def test_split_packages_are_real_packages_not_empty_reexport_shells():
    assert not (ROOT / "src/assay/sweep.py").exists()
    assert not (ROOT / "src/assay/sandbox.py").exists()
    assert not (ROOT / "src/assay/auditor.py").exists()
    for package, modules in {
        "sweep": {"__init__.py", "discovery.py", "filters.py", "execution.py"},
        "sandbox": {"__init__.py", "policy.py", "approval.py", "docker.py"},
        "auditor": {"__init__.py", "prompts.py", "parse.py", "core.py"},
    }.items():
        present = {path.name for path in (ROOT / "src/assay" / package).glob("*.py")}
        assert modules <= present
        for module in modules - {"__init__.py"}:
            path = ROOT / "src/assay" / package / module
            if module == "prompts.py":
                assert len(path.read_text()) > 3000
            else:
                assert logical_lines(f"src/assay/{package}/{module}") > 50
            assert physical_lines(f"src/assay/{package}/{module}") < 600


def test_module_split_closeout_is_documented_exactly():
    changelog = ROOT / "docs/changelog/157-module-split-freeze-amendment.md"
    assert changelog.is_file()
    text = changelog.read_text()
    for required in (
        "src/assay/sweep.py",
        "src/assay/sandbox.py",
        "tests/test_v2_heldout.py",
        "post-freeze amendment",
        "not re-made",
        "results/v2_heldout/deviations.json",
        "results/r8_rebuild/deviations.json",
    ):
        assert required in text

    correction = ROOT / "docs/changelog/158-auditor-split-compatibility-correction.md"
    assert correction.is_file()
    correction_text = correction.read_text()
    for required in (
        "src/assay/auditor.py",
        "prompts.py",
        "parse.py",
        "core.py",
        "dir()",
        "monkeypatch",
        "scripts/_harness.py",
        "results/v2_heldout/deviations.json",
        "results/r8_rebuild/deviations.json",
    ):
        assert required in correction_text


def test_lint_and_type_tools_fail_on_real_defects(tmp_path):
    ruff_defect = tmp_path / "ruff_defect.py"
    ruff_defect.write_text("def f():\n    return missing_name\n")
    type_defect = tmp_path / "type_defect.py"
    type_defect.write_text('def f() -> int:\n    return "not an int"\n')

    command_prefix = ["uv", "run", "--project", "tools/lint", "--group", "dev", "--locked"]
    ruff = subprocess.run(
        [*command_prefix, "ruff", "check", "--isolated", "--select", "F821", str(ruff_defect)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert ruff.returncode != 0
    assert "missing_name" in ruff.stdout + ruff.stderr

    mypy = subprocess.run(
        [*command_prefix, "mypy", "--strict", str(type_defect)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert mypy.returncode != 0
    assert "Incompatible return value type" in mypy.stdout + mypy.stderr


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
