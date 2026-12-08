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


def test_recursive_local_helper_is_scanned_before_any_negative_or_positive_claim():
    helper_positive = """
import random
def helper():
    xs = [1, 2]
    random.shuffle(xs)
    return xs
def task_x():
    return helper()
"""
    out = ex.scan_python_source(helper_positive, "x.py", ["task_x"])
    assert out["status"] == "POSITIVE_EVIDENCE"
    assert out["positive_evidence"][0]["function"] == "helper"

    helper_negative = """
def helper():
    return 1
def task_x():
    return helper()
"""
    out = ex.scan_python_source(helper_negative, "x.py", ["task_x"])
    assert out["status"] == "RESTRICTED_GRAMMAR_NEGATIVE_PROOF"
    assert out["negative_proof"]["scanned_local_functions"] == ["helper", "task_x"]

    nested = """
def task_x():
    def helper():
        return 1
    return helper()
"""
    out = ex.scan_python_source(nested, "x.py", ["task_x"])
    assert out["status"] == "UNKNOWN"
    assert out["negative_proof"] is None


def test_scorer_ignores_noncredit_comparisons_and_rejects_mixed_credit_returns():
    unrelated = """
def unused_check(a, b):
    return a == b
def score(completion, target):
    return 1
"""
    out = ex.scan_scorer_acceptance_source(unrelated, "s.py")
    assert out["status"] == "UNKNOWN"
    assert not out["positive_evidence"]

    dead_comparison = """
def score(completion, target):
    if completion == target:
        return 1
    return 1
"""
    out = ex.scan_scorer_acceptance_source(dead_comparison, "s.py")
    assert out["status"] == "UNKNOWN"
    assert out["negative_proof"] is None

    routing_containment = """
def score(completion, target):
    sandbox_type = 'docker'
    if sandbox_type not in ('docker', 'k8s'):
        return 0
    return 1 if completion == target else 0
"""
    out = ex.scan_scorer_acceptance_source(routing_containment, "s.py")
    assert out["status"] == "UNKNOWN"
    assert not any("sandbox_type" in row.get("code", "") for row in out["positive_evidence"])

    helper_intermediate = """
def helper(completion, target):
    return target in completion
def score(completion, target):
    return helper(completion, target)
"""
    out = ex.scan_scorer_acceptance_source(helper_intermediate, "s.py")
    assert out["status"] == "UNKNOWN"
    assert out["negative_proof"] is None


def test_mixed_cluster_positive_dominates_and_negative_requires_all_negative():
    rows = []
    for i in range(12):
        rows.append(_candidate(f"m{i}", "POSITIVE_EVIDENCE"))
        negative = _candidate(f"m{i}", "RESTRICTED_GRAMMAR_NEGATIVE_PROOF")
        negative["candidate_id"] = f"n/m{i}"
        rows.append(negative)
    gate = ex.census_power_gate(rows, [], {"a", "b", "c"})
    counts = gate["mechanisms"]["CONSTRUCTION_NONDETERMINISM"]
    assert counts["positive_clusters"] == 12
    assert counts["negative_clusters"] == 0
    assert counts["positive_cluster_ids"] == sorted(f"m{i}" for i in range(12))
    assert counts["negative_cluster_ids"] == []
    assert gate["verdict"] == "PILOT_UNDERPOWERED"

    strict_negative_rows = []
    for i in range(12):
        strict_negative_rows.append(_candidate(f"n{i}", "RESTRICTED_GRAMMAR_NEGATIVE_PROOF"))
        second = _candidate(f"n{i}", "RESTRICTED_GRAMMAR_NEGATIVE_PROOF")
        second["candidate_id"] = f"second/n{i}"
        strict_negative_rows.append(second)
    gate = ex.census_power_gate(strict_negative_rows, [], {"a", "b", "c"})
    assert gate["mechanisms"]["CONSTRUCTION_NONDETERMINISM"]["negative_clusters"] == 12


def test_unit_aware_exact_dedup_does_not_merge_shared_file_task_identities():
    def cand(cid, unit_hash, text):
        hashes = ex.content_fingerprint({"x": text})
        hashes["unit_exact_sha256"] = unit_hash
        return {"candidate_id": cid, "content_hashes": hashes}
    text = "the quick brown fox jumps over the lazy dog " * 20
    rows = [
        cand("z/arc_easy", "1" * 64, text),
        cand("a/arc_challenge", "2" * 64, text),
        cand("b/copy", "1" * 64, text),
    ]
    ex.deduplicate(rows)
    by_id = {r["candidate_id"]: r for r in rows}
    assert by_id["a/arc_challenge"]["dedup"]["exact_duplicate_of"] is None
    assert by_id["z/arc_easy"]["dedup"]["exact_duplicate_of"] == "b/copy"
    assert by_id["b/copy"]["dedup"]["exact_duplicate_of"] is None
    assert "unit-aware exact hash" in by_id["b/copy"]["dedup"]["method"]
    assert "no exclusion authority" in by_id["b/copy"]["dedup"]["method"]


def test_openedness_fixed_string_matcher_reports_overlapping_suffix_needles():
    assert harness._matches_in_text("abcd", ["abcd", "bcd", "cd"]) == {"abcd", "bcd", "cd"}


def test_strict_nested_census_schema_rejects_invalid_evidence_effort_and_gate():
    census_path = ROOT / "results/exval_mech/census.json"
    if not census_path.is_file():
        pytest.skip("stage-one census artifact not generated")
    schema = json.loads((ROOT / "schemas/exval/census.schema.json").read_text())
    census = json.loads(census_path.read_text())

    bad_evidence = json.loads(json.dumps(census))
    bad_evidence["candidates"][0]["mechanism_evidence"]["CONSTRUCTION_NONDETERMINISM"]["status"] = "ABSENT"
    assert ex.validate_json_schema(bad_evidence, schema)

    bad_gate = json.loads(json.dumps(census))
    bad_gate["power_gate"]["verdict"] = "CENSUS_COMPLETE_MINIMUM_MET"
    bad_gate["power_gate"]["fail_closed"] = False
    # Schema alone cannot know that this verdict is inconsistent with the
    # candidates; the artifact-validator test below covers that internal check.

    bad_effort = json.loads(json.dumps(census))
    bad_effort["effort"]["model_calls"] = 99
    assert ex.validate_json_schema(bad_effort, schema)

    missing_power_pointer = json.loads(json.dumps(census))
    del missing_power_pointer["power_reference_freeze"]
    assert ex.validate_json_schema(missing_power_pointer, schema)



def test_validate_rejects_forged_detector_hash_and_inconsistent_power_gate(tmp_path, monkeypatch):
    required = [
        ROOT / "results/exval_mech/frozen/stage1_vocabulary.json",
        ROOT / "results/exval_mech/frozen/power_reference.json",
        ROOT / "results/exval_mech/census.json",
        ROOT / "results/exval_mech/openedness.json",
    ]
    if not all(p.is_file() for p in required):
        pytest.skip("stage-one artifacts not generated in this checkout")
    out = tmp_path / "exval"
    frozen = out / "frozen"
    frozen.mkdir(parents=True)
    originals = {}
    for path in required:
        dest = frozen / path.name if path.parent.name == "frozen" else out / path.name
        data = path.read_text()
        originals[path.name] = data
        dest.write_text(data)
    monkeypatch.setattr(harness, "OUT", out)
    monkeypatch.setattr(harness, "FROZEN", frozen)
    assert harness.validate_artifacts() == []

    vocab = json.loads(originals["stage1_vocabulary.json"])
    row = vocab["detector"]["files"][0]
    row["sha256"] = "0" * 64
    (frozen / "stage1_vocabulary.json").write_text(json.dumps(vocab, indent=1, sort_keys=True) + "\n")
    assert any("detector" in e or "vocabulary hash" in e for e in harness.validate_artifacts())
    (frozen / "stage1_vocabulary.json").write_text(originals["stage1_vocabulary.json"])

    census = json.loads(originals["census.json"])
    census["power_gate"]["verdict"] = "CENSUS_COMPLETE_MINIMUM_MET"
    census["power_gate"]["fail_closed"] = False
    (out / "census.json").write_text(json.dumps(census, indent=1, sort_keys=True) + "\n")
    assert any("power gate does not recompute" in e for e in harness.validate_artifacts())
    (out / "census.json").write_text(originals["census.json"])

    census = json.loads(originals["census.json"])
    census["effort"]["model_calls"] = 99
    (out / "census.json").write_text(json.dumps(census, indent=1, sort_keys=True) + "\n")
    assert any("model_calls" in e for e in harness.validate_artifacts())


def test_pinned_cache_verification_rejects_tampered_worktree_and_wrong_remote(tmp_path):
    import subprocess

    origin = tmp_path / "origin"
    origin.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=origin, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=origin, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=origin, check=True)
    (origin / "keep").mkdir()
    (origin / "keep" / "file.py").write_text("x = 1\n")
    (origin / "LICENSE").write_text("MIT\n")
    subprocess.run(["git", "add", "."], cwd=origin, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "pin"], cwd=origin, check=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=origin, check=True, capture_output=True, text=True).stdout.strip()

    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    subprocess.run(["git", "sparse-checkout", "init", "--cone"], cwd=clone, check=True, capture_output=True)
    subprocess.run(["git", "sparse-checkout", "set", "keep"], cwd=clone, check=True, capture_output=True)
    spec = {"repo": str(origin), "commit": commit, "sparse": ["keep"]}
    assert harness.verify_cached_clone(clone, spec) is True

    (clone / "keep" / "file.py").write_text("x = 2\n")
    assert harness.verify_cached_clone(clone, spec) is False
    (clone / "keep" / "file.py").write_text("x = 1\n")

    subprocess.run(["git", "remote", "set-url", "origin", str(tmp_path / "elsewhere")], cwd=clone, check=True)
    assert harness.verify_cached_clone(clone, spec) is False
