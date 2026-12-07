"""EXVAL-MECH stage-one machinery: exact arithmetic and adversarial soundness.

These tests do not execute candidate benchmarks. They pin the census grammar so
an implementation bypass cannot turn unknown Python into a negative label or a
provider failure into an empty universe.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import exval_mech_stage1 as harness  # noqa: E402
from assay import exval_stage1 as ex  # noqa: E402


def test_exact_power_corrects_the_round28_10_10_arithmetic():
    p = ex.exact_detection_power(10, 10, "0.7", "0.1", "0.025")
    assert format(float(p), ".12f") == "0.666917247688"
    p12 = ex.exact_detection_power(12, 12, "0.7", "0.1", "0.025")
    assert format(float(p12), ".12f") == "0.826171677667"
    assert ex.power_reference()["correction"]["corrected_row"].endswith("0.666917247688")


def test_hypergeometric_tail_matches_a_hand_value():
    # Two positives and two negatives, two flags, both hits: tail is 1/6.
    assert ex.hypergeom_tail_fraction(2, 4, 2, 2).numerator == 1
    assert ex.hypergeom_tail_fraction(2, 4, 2, 2).denominator == 6


def test_unseeded_shuffle_is_positive_evidence_not_a_final_label():
    source = """
import random
@task
def task_x():
    xs = [1, 2]
    random.shuffle(xs)
    return xs
"""
    out = ex.scan_python_source(source, "x.py", ["task_x"])
    assert out["status"] == "POSITIVE_EVIDENCE"
    assert out["negative_proof"] is None
    assert out["positive_evidence"][0]["kind"] == "unseeded_randomish_call"


def test_multiple_choice_scorer_constructor_is_not_a_random_choice_false_positive():
    source = """
from inspect_ai.scorer import choice
@task
def task_x():
    return choice()
"""
    out = ex.scan_python_source(source, "x.py", ["task_x"])
    assert out["status"] == "UNKNOWN"
    assert not out["positive_evidence"]
    assert out["negative_proof"] is None


def test_default_true_shuffle_keyword_is_positive_evidence():
    source = """
from inspect_ai.dataset import hf_dataset
@task
def openbookqa(shuffle: bool = True):
    return hf_dataset(path='x', shuffle=shuffle)
"""
    out = ex.scan_python_source(source, "x.py", ["openbookqa"])
    assert out["status"] == "POSITIVE_EVIDENCE"
    assert out["positive_evidence"][0]["kind"] == "default_true_shuffle_keyword_without_constant_seed"


@pytest.mark.parametrize(
    "source",
    [
        "import random\n@task\ndef task_x():\n    f = getattr(random, 'shuffle')\n    return f([1])\n",
        "import random\n@task\ndef task_x():\n    random_shuffle = random.shuffle\n    return random_shuffle([1])\n",
        "import importlib\n@task\ndef task_x():\n    m = importlib.import_module('random')\n    return m.shuffle([1])\n",
        "import external_pkg\n@task\ndef task_x():\n    return external_pkg.build()\n",
    ],
)
def test_dynamic_or_opaque_construction_bypasses_are_unknown_never_negative(source):
    out = ex.scan_python_source(source, "x.py", ["task_x"])
    assert out["status"] == "UNKNOWN"
    assert out["negative_proof"] is None
    assert out["restricted_grammar"] is False


def test_restricted_negative_proof_exists_only_in_the_tiny_grammar():
    source = """
def task_x():
    return {'dataset': [1, 2, 3]}
"""
    out = ex.scan_python_source(source, "x.py", ["task_x"])
    assert out["status"] == "RESTRICTED_GRAMMAR_NEGATIVE_PROOF"
    assert out["restricted_grammar"] is True
    assert "not a proof about unrestricted Python" in out["negative_proof"]["proof_scope"]


def test_seeded_shuffle_in_otherwise_opaque_program_is_still_unknown_not_clean():
    source = """
import random, external_pkg
@task
def task_x():
    external_pkg.prepare()
    xs=[1]
    random.shuffle(xs)
    return xs
"""
    # A seeded call would still be unknown because external construction is opaque;
    # an unseeded one is positive evidence. Both signs are pinned by this nearby case.
    out = ex.scan_python_source(source, "x.py", ["task_x"])
    assert out["status"] == "POSITIVE_EVIDENCE"
    seeded = source.replace("random.shuffle(xs)", "random.seed(7)\n    random.shuffle(xs)")
    out2 = ex.scan_python_source(seeded, "x.py", ["task_x"])
    assert out2["status"] in {"POSITIVE_EVIDENCE", "UNKNOWN"}
    assert out2["negative_proof"] is None


def test_scorer_substring_is_positive_and_exact_equality_is_only_narrow_negative():
    substring = """
def score(completion, target):
    return 1 if target in completion else 0
"""
    out = ex.scan_scorer_acceptance_source(substring, "s.py")
    assert out["status"] == "POSITIVE_EVIDENCE"

    exact = """
def score(completion, target):
    return 1 if completion == target else 0
"""
    out = ex.scan_scorer_acceptance_source(exact, "s.py")
    assert out["status"] == "RESTRICTED_GRAMMAR_NEGATIVE_PROOF"
    assert "constant-string and substring" in out["negative_proof"]["mechanism_scope"]

    opaque = """
import external_scorer
def score(completion, target):
    return external_scorer.score(completion, target)
"""
    out = ex.scan_scorer_acceptance_source(opaque, "s.py")
    assert out["status"] == "UNKNOWN"
    assert out["negative_proof"] is None


def test_strict_schema_rejects_additional_properties_and_bad_enums():
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["status"],
        "properties": {"status": {"type": "string", "enum": ["UNKNOWN"]}},
    }
    assert not ex.validate_json_schema({"status": "UNKNOWN"}, schema)
    assert ex.validate_json_schema({"status": "ABSENT"}, schema)
    assert ex.validate_json_schema({"status": "UNKNOWN", "smuggled": True}, schema)
    assert ex.validate_json_schema({}, schema)


def _candidate(cluster, state, strict=True, mechanism="CONSTRUCTION_NONDETERMINISM"):
    evidence = {
        "status": state,
        "positive_evidence": [],
        "negative_proof": {"grammar": "restricted"} if state == "RESTRICTED_GRAMMAR_NEGATIVE_PROOF" else None,
        "unknown_reason": None,
        "restricted_grammar": state == "RESTRICTED_GRAMMAR_NEGATIVE_PROOF",
        "scan_scope": "test",
    }
    return {
        "candidate_id": f"c/{cluster}",
        "selection": {"eligible_for_stage_two_strict": strict},
        "independence": {"effective_cluster": cluster},
        "mechanism_evidence": {
            "CONSTRUCTION_NONDETERMINISM": evidence,
            "SCORER_ACCEPTANCE": dict(evidence),
        },
    }


def test_power_gate_fail_closed_for_provider_error_and_unknowns_are_not_negative():
    candidates = [_candidate(f"r{i}", "UNKNOWN") for i in range(30)]
    gate = ex.census_power_gate(candidates, ["broken_provider"], {"a", "b", "c"})
    assert gate["verdict"] == "INFEASIBLE"
    assert gate["fail_closed"] is True
    for mechanism in gate["mechanisms"].values():
        assert mechanism["negative_clusters"] == 0
        assert mechanism["unknown_clusters"] == 30


def test_power_gate_is_underpowered_below_12_12_even_with_many_unknowns():
    candidates = [_candidate(f"p{i}", "POSITIVE_EVIDENCE") for i in range(12)]
    candidates += [_candidate(f"n{i}", "RESTRICTED_GRAMMAR_NEGATIVE_PROOF") for i in range(11)]
    candidates += [_candidate(f"u{i}", "UNKNOWN") for i in range(100)]
    gate = ex.census_power_gate(candidates, [], {"a", "b", "c"})
    assert gate["verdict"] == "PILOT_UNDERPOWERED"
    assert gate["mechanisms"]["CONSTRUCTION_NONDETERMINISM"]["positive_clusters"] == 12
    assert gate["mechanisms"]["CONSTRUCTION_NONDETERMINISM"]["negative_clusters"] == 11


def test_dedup_marks_exact_and_near_duplicates_without_reversing_survivor_order():
    def cand(cid, text):
        return {
            "candidate_id": cid,
            "content_hashes": ex.content_fingerprint({"x": text}),
        }
    text = "the quick brown fox jumps over the lazy dog " * 20
    rows = [cand("b/dup", text), cand("a/original", text), cand("c/other", "completely different words " * 20)]
    ex.deduplicate(rows)
    by_id = {r["candidate_id"]: r for r in rows}
    assert by_id["b/dup"]["dedup"]["exact_duplicate_of"] == "a/original"
    assert by_id["a/original"]["dedup"]["exact_duplicate_of"] is None
    assert by_id["c/other"]["dedup"]["exact_duplicate_of"] is None


def test_generated_artifacts_are_stage_one_only_and_validate_when_present():
    required = [
        ROOT / "results/exval_mech/frozen/stage1_vocabulary.json",
        ROOT / "results/exval_mech/frozen/power_reference.json",
        ROOT / "results/exval_mech/census.json",
        ROOT / "results/exval_mech/openedness.json",
    ]
    if not all(p.is_file() for p in required):
        pytest.skip("stage-one artifacts not generated in this checkout")
    assert harness.validate_artifacts() == []
    vocab = json.loads(required[0].read_text())
    assert all(arm["validation_ready"] is False for arm in vocab["arms"])
    assert any(o["object"] == "scoring harness and utility-power model" for o in vocab["stage_two_open_objects"])
    census = json.loads(required[2].read_text())
    assert census["power_gate"]["fail_closed"] is True
    assert census["power_gate"]["verdict"] in {"PILOT_UNDERPOWERED", "INFEASIBLE"}
    assert not (ROOT / "results/exval_mech/score.json").exists()
    assert not (ROOT / "results/exval_mech/runs").exists()
    for candidate in census["candidates"]:
        assert candidate["reach"]["admission_reach_status"] != "ADMITTED"
        for mechanism in ex.MECHANISMS:
            evidence = candidate["mechanism_evidence"][mechanism]
            if evidence["status"] == "UNKNOWN":
                assert evidence["negative_proof"] is None
    opened = json.loads(required[3].read_text())
    assert "never means provably never opened anywhere" in opened["negative_claim_boundary"]
