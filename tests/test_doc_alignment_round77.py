"""Regression gates for the round-77 documentation alignment corrections.

These tests pin consistency invariants, not volatile counts: upstream defect lifecycle
language, disclosure status, the scoped v2 verification path, and command-conditioned
operational instructions.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_upstream_defects_are_historical_fixed_claims_not_current_main_claims():
    live_texts = {
        name: _text(name)
        for name in (
            "README.md",
            "docs/FOR_AGENTS.md",
            "docs/REPRODUCTION.md",
            "docs/RUBRIC.md",
            "docs/disclosures/README.md",
            "scripts/publish_hf.py",
        )
    }
    stale_phrases = (
        "in software shipping today",
        "current release of `inspect_evals`",
        "throws it away on `main` today",
        "accepts a seed and throws it away on `main` today",
        "live defects Assay did not plant",
    )
    offenders = [
        f"{name}: {phrase}"
        for name, text in live_texts.items()
        for phrase in stale_phrases
        if phrase in text
    ]
    assert not offenders

    readme = live_texts["README.md"]
    assert "## Two real defects, verified upstream and now fixed" in readme
    assert "inspect_evals/pull/2334" in readme
    assert "OpenEnv/pull/1127" in readme
    assert "not claims that current upstream `main` is still broken" in " ".join(readme.split())


def test_disclosure_index_has_one_consistent_lifecycle_status():
    text = _text("docs/disclosures/README.md")
    assert "filed on 2026-08-31" in text
    assert "fixed upstream" in text
    assert "inspect_evals/issues/2331" in text
    assert "OpenEnv/issues/1102" in text
    assert "inspect_evals/pull/2334" in text
    assert "OpenEnv/pull/1127" in text
    assert "Still not sent" not in text
    assert "Nothing has been submitted" not in text
    assert "not a claim that the defects remain unfixed now" in text


def test_v2_verification_instructions_separate_freeze_fidelity_from_current_head():
    repro = _text("docs/REPRODUCTION.md")
    assert "Freeze-fidelity of the original detector, at the freeze tag only" in repro
    assert "git worktree add /tmp/assay-v2-freeze v2-heldout-freeze-20261203T124237Z" in repro
    assert "expected to fail with `freeze violated: detector_sha256 differs`" in repro
    assert "Artifact consistency at the current HEAD" in repro
    assert "Do not use `verify` for this" in repro
    assert "tests/test_v2_heldout.py" in repro
    assert "frozen inputs, detector and script still match the tag" not in repro


def test_reproduction_arm_metrics_are_artifact_reads_not_copied_rows():
    repro = _text("docs/REPRODUCTION.md")
    assert "| direct_prompt |" not in repro
    assert "| agent_with_tools |" not in repro
    assert "replace the path with `/tmp/check.json`" in repro
    assert 'json.load(open("results/full_run.json"))' in repro

    full_run = json.loads((ROOT / "results/full_run.json").read_text(encoding="utf-8"))
    assay = full_run["arms"]["assay"]
    assert assay["n_missed"] == 0
    assert assay["n_unchecked"] == 1
    assert "records **zero missed** defects" in repro
    assert "**one unchecked**" in repro
    assert f"{assay['precision']:.4f}" in repro

    publisher = _text("scripts/publish_hf.py")
    assert "Three spurious findings remain" not in publisher
    assert "identically to flagging nothing" not in publisher
    assert "worth **+77**" not in publisher
    assert "assay_full['precision']:.4f" in publisher
    assert "--extra tau2 python scripts/tau2_fetch.py" in publisher
    assert "--extra openenv --extra tau2" in publisher


def test_publisher_dataset_card_renders_dynamic_measurement_text():
    """The publication template evaluates the artifact reads it now advertises."""
    spec = importlib.util.spec_from_file_location("_publish_hf_round77", ROOT / "scripts/publish_hf.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["_publish_hf_round77"] = module
    spec.loader.exec_module(module)

    evidence = module.Evidence.collect()
    baselines = module.build_baselines(evidence)
    payload = SimpleNamespace(
        rows=[],
        probes={"openenv/textarena-wordle": {"coverage": {"NOT_APPLICABLE": 0}, "probes": []}},
        content_digest=lambda: "stub",
    )
    rendered = module.dataset_card(evidence, payload, baselines, module.build_contamination(payload))
    assay = evidence.full_run["arms"]["assay"]
    assert f"precision\n{assay['precision']:.4f}" in rendered
    assert f"with {assay['n_spurious']} spurious findings" in rendered
    n_floor_wins = sum(
        1 for d in baselines["profiles"].values() if d["arms"]["assay"]["beats_trivial_floor"]
    )
    assert f"under {n_floor_wins} of {len(baselines['profiles'])} profiles" in rendered
    assert "identically to flagging nothing" not in rendered


def test_pytest_commands_do_not_embed_volatile_collection_counts():
    docs = (
        "AGENTS.md",
        "SUBMISSION.md",
        "docs/FOR_AGENTS.md",
        "docs/REPRODUCTION.md",
        "docs/ARCHITECTURE.md",
        "docs/RUBRIC.md",
    )
    offenders = []
    for name in docs:
        for lineno, line in enumerate(_text(name).splitlines(), 1):
            if "pytest" in line and re.search(r"\b\d{3,4}\s+(?:collected|tests)\b", line):
                offenders.append(f"{name}:{lineno}: {line.strip()}")
    assert not offenders


def test_scripts_readme_is_a_scoped_map_and_every_named_script_exists():
    text = _text("scripts/README.md")
    assert "`git ls-files scripts`" in text
    assert "not a numbered inventory" in text
    assert "Twenty files" not in text
    assert "## Everything else" not in text
    assert "only five" not in text.lower()
    missing = sorted(
        name for name in set(re.findall(r"`([A-Za-z0-9_]+\.py)`", text))
        if not (ROOT / "scripts" / name).exists()
    )
    assert not missing


def test_baseline_inventory_and_results_do_not_misdate_the_artifact():
    baselines = json.loads((ROOT / "results/baselines.json").read_text(encoding="utf-8"))
    full_run = json.loads((ROOT / "results/full_run.json").read_text(encoding="utf-8"))
    assert baselines["n_environments"] == full_run["corpus_size"]
    assert baselines["n_planted_defects"] == full_run["total_planted_defects"]

    scripts_readme = _text("scripts/README.md")
    assert "older-corpus measurement" not in scripts_readme
    assert "do not read it as the current corpus table" not in scripts_readme

    results = _text("docs/RESULTS.md")
    assert "n_environments: 24" not in results
    assert "Regenerating it is outstanding work" not in results
    assert "match the committed full run" in results


def test_rubric_does_not_misdate_the_940_collection_count():
    rubric = " ".join(_text("docs/RUBRIC.md").split())
    assert "At the scoring date the suite collected **940 tests**" not in rubric
    assert "At the time of the original scoring the completed measured run was **493 passed / 18 skipped**" in rubric
    assert "later round-21 collection count was **940 tests**" in rubric


def test_external_environment_counts_match_the_committed_split():
    splits = json.loads((ROOT / "results/corpus_splits.json").read_text(encoding="utf-8"))
    n_external = splits["splits"]["external-envs"]["n_environments"]
    method = _text("docs/METHOD.md")
    for_agents = _text("docs/FOR_AGENTS.md")
    n_authored = splits["splits"]["in-process-fixtures"]["n_environments"]
    n_format = splits["splits"]["third-party-format"]["n_environments"]
    assert f"**{n_external}** are genuinely" in method
    assert f"**{n_external} genuinely external**" in for_agents
    assert f"{n_authored} authored here" in for_agents
    assert f"{n_format} our-content/third-party-format" in for_agents
    assert "6 genuinely external" not in for_agents
    assert "**7** are genuinely" not in method
