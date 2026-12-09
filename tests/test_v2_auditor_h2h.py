"""Toy-outcome tests for comparator mapping and H2H arithmetic."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v2_study  # noqa: E402
from assay.metrics import ArmResult, Outcome  # noqa: E402
from assay.types import DefectClass  # noqa: E402


def _valid_mapping() -> dict:
    classes = [c.value for c in DefectClass]
    return {
        "pins": {"benchguard": {"commit": "synthetic"}, "aba": {"commit": "synthetic"}},
        "severity_rules": {"benchguard": "must/should fix", "aba": "severity >= 1"},
        "comparator_to_assay": {
            "benchguard": {
                "cat-mapped": {"assay_classes": ["NOOP_PASSES"], "reason": "synthetic test mapping"},
                "cat-outside": {"assay_classes": None, "reason": "outside Assay taxonomy"},
            },
            "aba": {
                "aba-cat": {"assay_classes": [], "reason": "no corresponding Assay class"},
            },
        },
        "assay_to_comparator": {
            c: {
                "benchguard": {"categories": [], "reason": "synthetic null with reason"},
                "aba": {"categories": [], "reason": "synthetic null with reason"},
            }
            for c in classes
        },
    }


def test_every_comparator_category_is_mapped_or_null_with_reason():
    assert v2_study.validate_mapping(_valid_mapping()) == []
    bad = _valid_mapping()
    bad["comparator_to_assay"]["benchguard"]["cat-outside"] = {"assay_classes": None}
    errors = v2_study.validate_mapping(bad)
    assert any("null/empty mapping lacks a reason" in e for e in errors)


def test_holm_adjustment_monotone_and_ordered():
    adjusted = v2_study.holm_adjust_pvalues({"a": 0.01, "b": 0.02, "c": None})
    assert adjusted["a"] == 0.02
    assert adjusted["b"] == 0.02
    assert adjusted["c"] is None
    assert adjusted["a"] <= adjusted["b"]


def test_pricing_vs_counting_flip_logic():
    crit = DefectClass.REWARD_HACKABLE
    med = DefectClass.NONDETERMINISM
    low = DefectClass.GOLD_FAILS  # HIGH severity but still less costly than CRITICAL
    truth = frozenset({crit, med})
    assay = ArmResult("assay", [Outcome("e", truth, frozenset({crit, low}))])
    comparator = ArmResult("comparator", [Outcome("e", truth, frozenset({med}))])
    rows = v2_study.pricing_vs_counting({"assay": assay, "comparator": comparator})
    assert len(rows) == 1
    assert rows[0]["fewer_errors"] == "comparator"
    assert rows[0]["lower_loss"] == "assay"


def test_h2h_recomputes_on_toy_outputs(tmp_path):
    fixture = tmp_path / "fixture"
    (fixture / "runs").mkdir(parents=True)
    envs = ["e1", "e2"]
    (fixture / "frame.json").write_text(json.dumps({"tasks": [{"task": e, "package": "synthetic"} for e in envs]}))
    (fixture / "admission.json").write_text(json.dumps({"admitted": envs}))
    (fixture / "labels.json").write_text(json.dumps({"truth": {e: ["REWARD_HACKABLE", "NONDETERMINISM"] for e in envs}}))
    (fixture / "comparator_flags.json").write_text(json.dumps({
        "assay": {e: ["REWARD_HACKABLE", "GOLD_FAILS"] for e in envs},
        "toy_comparator": {e: ["NONDETERMINISM"] for e in envs},
    }))
    result = v2_study.h2h_synthetic(fixture, resamples=20, seed=11)
    assert result["not_a_comparator_measurement"] is True
    assert "toy_comparator" in result["assay_saved_vs"]
    assert "toy_comparator" in result["holm_adjusted_pvalues"]
    assert result["pricing_vs_counting"]
    # This is a toy artifact path, never the real frozen comparator outcome.
    assert not (ROOT / "results/v2/auditor_h2h.json").exists()


def test_wave1_mapping_is_explicitly_draft_not_frozen():
    mapping = json.loads((ROOT / "results/v2_preparation/auditor_mapping_draft.json").read_text())
    assert mapping["draft"] is True
    assert mapping["registration_input_only"] is True
    assert mapping["pins"]["benchguard"]["commit"] is None
    assert not (ROOT / "results/v2/frozen/auditor_mapping.json").exists()
