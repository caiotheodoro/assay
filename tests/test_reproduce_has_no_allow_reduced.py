"""The documented/CI reproduction lane must be the full corpus, not a reduced one."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_reproduce_has_no_allow_reduced():
    for relative in ("Makefile", ".github/workflows/ci.yml", "README.md", "docs/REPRODUCTION.md"):
        text = (ROOT / relative).read_text()
        assert "--allow-reduced" not in text, relative


def test_the_reduced_reproduction_jobs_were_replaced_not_relabelled():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    assert not re.search(r"^  the-readme-command-works:", workflow, flags=re.M)
    assert not re.search(r"^  results-are-reproducible:", workflow, flags=re.M)
    assert re.search(r"^  exact-headline-reproduction:", workflow, flags=re.M)
    assert "run: make reproduce" in workflow


def test_full_run_still_refuses_a_reduced_corpus_by_default():
    source = (ROOT / "scripts/full_run.py").read_text()
    refusal = source.index("refusing to write a headline from a reduced corpus")
    write = source.index("target.write_text")
    assert refusal < write
    assert "not args.allow_reduced" in source
