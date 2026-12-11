"""Toy-outcome tests for comparator mapping and H2H arithmetic."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v2_study  # noqa: E402

from assay.metrics import ArmResult, Outcome  # noqa: E402
from assay.types import DefectClass  # noqa: E402

PROFILES = {"benchmark-publication", "flat", "production-training", "research-run"}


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
                "benchguard": {
                    "categories": ["cat-mapped"] if c == "NOOP_PASSES" else [],
                    "reason": "synthetic reverse mapping" if c == "NOOP_PASSES" else "synthetic null with reason",
                },
                "aba": {"categories": [], "reason": "synthetic null with reason"},
            }
            for c in classes
        },
    }


def _toy_mapping() -> dict:
    reverse = {
        "NOOP_PASSES": ["cat-noop"],
        "REWARD_HACKABLE": ["cat-reward"],
        "NONDETERMINISM": ["cat-nondeterminism"],
    }
    return {
        "pins": {"toy_comparator": {"commit": "synthetic-pin"}},
        "severity_rules": {"toy_comparator": "synthetic severity rule"},
        "license_notes": {
            "toy_comparator": {
                "license_confirmed": False,
                "note": "synthetic fixture license note; no external comparator material is distributed",
                "redistribution": "no redistribution in the synthetic fixture",
            },
        },
        "comparator_to_assay": {
            "toy_comparator": {
                "cat-noop": {"assay_classes": ["NOOP_PASSES"], "reason": "synthetic noop mapping"},
                "cat-reward": {"assay_classes": ["REWARD_HACKABLE"], "reason": "synthetic reward mapping"},
                "cat-nondeterminism": {
                    "assay_classes": ["NONDETERMINISM"],
                    "reason": "synthetic nondeterminism mapping",
                },
                "cat-outside": {"assay_classes": None, "reason": "outside Assay taxonomy"},
            },
        },
        "assay_to_comparator": {
            c.value: {
                "toy_comparator": {
                    "categories": reverse.get(c.value, []),
                    "reason": "synthetic reverse mapping"
                    if c.value in reverse
                    else "no corresponding comparator category",
                },
            }
            for c in DefectClass
        },
        "completeness": {
            "taxonomy_enumeration": {
                "toy_comparator": {"complete": True, "reason": "synthetic taxonomy is fully enumerated"},
            },
        },
    }


def test_every_comparator_category_is_mapped_or_null_with_reason():
    assert v2_study.validate_mapping(_valid_mapping()) == []
    bad = _valid_mapping()
    bad["comparator_to_assay"]["benchguard"]["cat-outside"] = {"assay_classes": None}
    errors = v2_study.validate_mapping(bad)
    assert any("null/empty mapping lacks a reason" in e for e in errors)


def test_bidirectional_mapping_inconsistency_is_a_structural_error():
    bad = _valid_mapping()
    bad["assay_to_comparator"]["NOOP_PASSES"]["benchguard"] = {"categories": [], "reason": "inconsistent null"}
    errors = v2_study.validate_mapping(bad)
    assert any("forward maps to NOOP_PASSES but the reverse cell omits" in e for e in errors)

    bad = _valid_mapping()
    bad["assay_to_comparator"]["NOOP_PASSES"]["benchguard"] = {
        "categories": ["cat-outside"],
        "reason": "inconsistent reverse",
    }
    errors = v2_study.validate_mapping(bad)
    assert any("reverse maps to cat-outside but the forward cell does not map back" in e for e in errors)


def test_mapping_report_separates_structure_from_incomplete_enumeration():
    mapping = json.loads((ROOT / "results/v2_preparation/auditor_mapping_draft.json").read_text())
    report = v2_study.validate_mapping_report(mapping)
    assert report["structurally_valid"] is True
    assert report["structural_errors"] == []
    assert report["status"] == "incomplete_draft"
    assert report["ready_to_freeze"] is False
    assert any("owner-pinned comparator commit is absent" in x for x in report["blocking_reasons"])
    assert any("taxonomy enumeration is not declared complete" in x for x in report["blocking_reasons"])

    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_study.py"),
            "validate-mapping",
            str(ROOT / "results/v2_preparation/auditor_mapping_draft.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    cli_report = json.loads(proc.stdout)
    assert cli_report["status"] == "incomplete_draft"
    assert cli_report["ready_to_freeze"] is False
    assert "mapping validates" not in proc.stdout
    assert "Traceback" not in proc.stderr

    complete = v2_study.validate_mapping_report(_toy_mapping())
    assert complete["status"] == "complete_candidate"
    assert complete["ready_to_freeze"] is True
    unlicensed = _toy_mapping()
    del unlicensed["license_notes"]["toy_comparator"]
    report = v2_study.validate_mapping_report(unlicensed)
    assert report["ready_to_freeze"] is False
    assert any("license note is absent" in reason for reason in report["blocking_reasons"])


def test_comparator_category_metrics_recall_precision_and_empty_denominators():
    truth = {"e1": {"cat-a", "cat-b"}, "e2": {"cat-a"}}
    detected = {"e1": {"cat-a"}, "e2": {"cat-a", "cat-c"}}
    rows = v2_study.comparator_category_metrics(truth, detected)
    assert rows["per_category"]["cat-a"]["recall"] == 1.0
    assert rows["per_category"]["cat-a"]["precision"] == 1.0
    assert rows["per_category"]["cat-b"]["recall"] == 0.0
    assert rows["per_category"]["cat-b"]["precision"] is None
    assert rows["per_category"]["cat-c"]["recall"] is None
    assert rows["per_category"]["cat-c"]["precision"] == 0.0
    assert rows["micro"]["recall"] == round(2 / 3, 4)
    assert rows["micro"]["precision"] == round(2 / 3, 4)
    assert rows["flagged_task_rate"] == 1.0
    assert rows["missing_output_environments"] == []


def test_mapping_crossing_is_bidirectional_and_unmapped_output_is_an_error():
    mapping = _toy_mapping()
    mapped = v2_study.comparator_output_to_assay_classes(mapping, "toy_comparator", ["cat-noop", "cat-outside"])
    assert mapped == frozenset({DefectClass.NOOP_PASSES})
    with pytest.raises(ValueError, match="absent from the mapping"):
        v2_study.comparator_output_to_assay_classes(mapping, "toy_comparator", ["cat-forgotten"])

    truth = {"e": frozenset({DefectClass.NOOP_PASSES, DefectClass.REWARD_HACKABLE})}
    reverse = v2_study.assay_truth_to_comparator_categories(truth, mapping, "toy_comparator")
    assert reverse == {"e": frozenset({"cat-noop", "cat-reward"})}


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
    (fixture / "labels.json").write_text(
        json.dumps({"truth": {e: ["REWARD_HACKABLE", "NONDETERMINISM"] for e in envs}})
    )
    (fixture / "auditor_mapping.json").write_text(json.dumps(_toy_mapping()))
    (fixture / "comparator_flags.json").write_text(
        json.dumps(
            {
                "assay": {e: ["REWARD_HACKABLE", "GOLD_FAILS"] for e in envs},
                "tools": {
                    "toy_comparator": {
                        "commit": "synthetic-pin",
                        "comparator_categories": {e: ["cat-nondeterminism", "cat-outside"] for e in envs},
                    },
                },
            }
        )
    )
    result = v2_study.h2h_synthetic(fixture, resamples=20, seed=11)
    assert result["not_a_comparator_measurement"] is True
    assert "toy_comparator" in result["assay_saved_vs"]
    assert "toy_comparator" in result["holm_adjusted_pvalues"]
    assert result["pricing_vs_counting"]

    rows = result["assay_vocabulary_rows"]["toy_comparator"]
    assert set(rows) == PROFILES
    assert rows["research-run"]["expected_loss"] > 0
    assert rows["research-run"]["recall"] == 0.5
    assert rows["research-run"]["precision"] == 1.0

    taxonomy = result["comparator_taxonomy"]["toy_comparator"]
    assert taxonomy["per_category"]["cat-reward"]["recall"] == 0.0
    assert taxonomy["per_category"]["cat-reward"]["precision"] is None
    assert taxonomy["per_category"]["cat-nondeterminism"]["recall"] == 1.0
    assert taxonomy["per_category"]["cat-nondeterminism"]["precision"] == 1.0
    assert taxonomy["per_category"]["cat-outside"]["recall"] is None
    assert taxonomy["per_category"]["cat-outside"]["precision"] == 0.0
    assert taxonomy["micro"]["recall"] == 0.5
    # The comparator-only category is still a flag in its own vocabulary. Since
    # the human truth cannot represent it through the reverse mapping, it is a
    # spurious category there even though it contributes nothing in Assay's.
    assert taxonomy["micro"]["precision"] == 0.5
    assert taxonomy["flagged_task_rate"] == 1.0

    assert result["comparator_pin_checks"]["toy_comparator"]["matches"] is True
    assert result["flat_profile_theorem"]["loss_equals_error_count"] is True
    # This is a toy artifact path, never the real frozen comparator outcome.
    assert not (ROOT / "results/v2/auditor_h2h.json").exists()


def test_h2h_refuses_incomplete_mapping_or_pin_mismatch(tmp_path):
    def write_fixture(root: Path, mapping: dict, commit: str = "synthetic-pin") -> None:
        (root / "runs").mkdir(parents=True)
        envs = ["e1"]
        (root / "frame.json").write_text(json.dumps({"tasks": [{"task": e, "package": "synthetic"} for e in envs]}))
        (root / "admission.json").write_text(json.dumps({"admitted": envs}))
        (root / "labels.json").write_text(json.dumps({"truth": {"e1": ["NONDETERMINISM"]}}))
        (root / "auditor_mapping.json").write_text(json.dumps(mapping))
        (root / "comparator_flags.json").write_text(
            json.dumps(
                {
                    "assay": {"e1": ["NONDETERMINISM"]},
                    "tools": {
                        "toy_comparator": {
                            "commit": commit,
                            "comparator_categories": {"e1": ["cat-nondeterminism"]},
                        },
                    },
                }
            )
        )

    incomplete = _toy_mapping()
    del incomplete["completeness"]
    fixture = tmp_path / "incomplete"
    write_fixture(fixture, incomplete)
    with pytest.raises(ValueError, match="mapping is incomplete"):
        v2_study.h2h_synthetic(fixture, resamples=5, seed=11)

    fixture = tmp_path / "pin-mismatch"
    write_fixture(fixture, _toy_mapping(), commit="different-output-commit")
    with pytest.raises(ValueError, match="do not match mapping pins"):
        v2_study.h2h_synthetic(fixture, resamples=5, seed=11)


def test_wave1_mapping_is_explicitly_draft_not_frozen():
    mapping = json.loads((ROOT / "results/v2_preparation/auditor_mapping_draft.json").read_text())
    assert mapping["draft"] is True
    assert mapping["registration_input_only"] is True
    assert mapping["pins"]["benchguard"]["commit"] is None
    assert mapping["completeness"]["ready_to_freeze"] is False
    assert mapping["completeness"]["taxonomy_enumeration"]["aba"]["external_enumeration_performed"] is False
    assert not (ROOT / "results/v2/frozen/auditor_mapping.json").exists()


def _comparator_record(task: str = "task-a") -> dict:
    return {
        "schema": "assay.v2.comparator-output/draft1",
        "tool": "toy_comparator",
        "task": task,
        "comparator_categories": ["cat-noop"],
        "raw_output_sha256": "0" * 64,
        "license_note": {
            "status": "synthetic fixture only",
            "note": "no comparator data are vendored or redistributed by this record",
        },
        "command": {
            "schema": "assay.v2.command-provenance/draft1",
            "tool": "toy_comparator",
            "argv": ["toy-comparator", "audit", "task-a"],
            "cwd": "/synthetic/checkout",
            "commit": "synthetic-pin",
            "host_arch": "x86_64",
            "started_utc": "2026-01-01T00:00:00Z",
            "finished_utc": "2026-01-01T00:00:01Z",
            "default_config": True,
        },
    }


def test_comparator_command_provenance_schema_accepts_and_rejects_explicit_fixtures():
    row = _comparator_record()
    assert v2_study.validate_comparator_output_record(row) == []
    bad = json.loads(json.dumps(row))
    bad["command"]["started_utc"] = "2026-01-01 00:00:00"
    errors = v2_study.validate_comparator_output_record(bad)
    assert any("started_utc" in error for error in errors)

    bad = json.loads(json.dumps(row))
    bad["command"]["api_key"] = "not-a-secret-shape-but-forbidden-key"
    errors = v2_study.validate_comparator_output_record(bad)
    assert any("forbidden secret/environment" in error for error in errors)

    bad = json.loads(json.dumps(row))
    del bad["license_note"]["note"]
    errors = v2_study.validate_comparator_output_record(bad)
    assert any("license_note" in error for error in errors)

    bad = json.loads(json.dumps(row))
    bad["command"]["default_config"] = False
    errors = v2_study.validate_comparator_output_record(bad)
    assert any("deviation_reason" in error for error in errors)

    bad = json.loads(json.dumps(row))
    bad["command"]["argv"].append("--api-key=redacted-shape")
    errors = v2_study.validate_comparator_output_record(bad)
    assert any("secret-valued flags" in error for error in errors)


@pytest.mark.parametrize(
    ("key", "argv_part"),
    [
        ("OPENAI_API_KEY", "--openai-api-key"),
        ("anthropic-api-key", "--ANTHROPIC_API_KEY=redacted-shape"),
        ("nested_token", "api_key=redacted-shape"),
    ],
)
def test_comparator_provenance_rejects_obvious_secret_spellings(key, argv_part):
    row = _comparator_record()
    row["command"][key] = "redacted-shape"
    row["command"]["argv"].append(argv_part)
    errors = v2_study.validate_comparator_output_record(row)
    assert any("forbidden secret/environment" in error for error in errors), errors
    assert any("secret-valued flags" in error for error in errors), errors
    assert any("not a complete secrecy proof" in error for error in errors), errors


def test_comparator_output_archive_validation_is_deterministic_and_once_only(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    for task in ("task-a", "task-b"):
        (archive / f"{task}.json").write_text(json.dumps(_comparator_record(task), sort_keys=True) + "\n")
    first = v2_study.validate_comparator_output_archive(archive)
    second = v2_study.validate_comparator_output_archive(archive)
    assert first == second
    assert first["valid"] is True
    assert first["execution_performed"] is False and first["static_validation_only"] is True
    assert len(first["archive_sha256"]) == 64

    duplicate = archive / "duplicate.json"
    duplicate.write_text(json.dumps(_comparator_record("task-a"), sort_keys=True) + "\n")
    bad = v2_study.validate_comparator_output_archive(archive)
    assert bad["valid"] is False
    assert any("duplicate comparator-output tasks" in error for error in bad["errors"])
    duplicate.unlink()

    out = tmp_path / "archive-report.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_study.py"),
            "validate-comparator-archive",
            str(archive),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text())["valid"] is True


def test_mapping_draft_carries_license_caution_without_claiming_clearance():
    mapping = json.loads((ROOT / "results/v2_preparation/auditor_mapping_draft.json").read_text())
    notes = mapping.get("license_notes")
    assert isinstance(notes, dict)
    assert notes["aba"]["license_confirmed"] is False
    assert notes["benchguard"]["license_confirmed"] is False
    assert notes["aba"]["redistribution"] == "do not vendor comparator outputs or audits until a license is confirmed"
