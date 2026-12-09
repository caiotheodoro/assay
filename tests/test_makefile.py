"""Static checks for the reproduction entry points."""

import re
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
    for target in ("lint", "fetch", "test", "validate", "reproduce", "reproduce-v2"):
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


def test_reproduce_v2_fails_closed_instead_of_calling_an_absent_script():
    block = target_block("reproduce-v2")
    assert "scripts/v2_study.py" not in block
    assert "results/v2/score.json" not in block
    assert "fails closed" in block
    assert "canonical artifact in place" in block
    assert "exit 1" in block
