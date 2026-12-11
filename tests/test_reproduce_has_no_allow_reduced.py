"""Reproduction lanes must not hide corpus reduction or stochastic failure."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_reproduce_has_no_allow_reduced():
    for relative in ("Makefile", ".github/workflows/ci.yml", "README.md", "docs/REPRODUCTION.md"):
        text = (ROOT / relative).read_text()
        assert "--allow-reduced" not in text, relative


def test_the_impossible_exact_stochastic_ci_invariant_is_retired_not_hidden():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    assert not re.search(r"^  exact-headline-reproduction:", workflow, flags=re.M)
    assert not re.search(r"^  results-are-reproducible:", workflow, flags=re.M)
    assert not re.search(r"^\s*run: make reproduce$", workflow, flags=re.M)
    assert re.search(r"^\s*run: make reproduce-v2$", workflow, flags=re.M)
    assert "continue-on-error" not in workflow
    assert "docs/changelog/148-wordle-reproduction-erratum.md" in workflow

    makefile = (ROOT / "Makefile").read_text()
    assert "scripts/repro_diff.py" in makefile


def test_full_run_still_refuses_a_reduced_corpus_by_default():
    source = (ROOT / "scripts/full_run.py").read_text()
    refusal = source.index("refusing to write a headline from a reduced corpus")
    write = source.index("target.write_text")
    assert refusal < write
    assert "not args.allow_reduced" in source
