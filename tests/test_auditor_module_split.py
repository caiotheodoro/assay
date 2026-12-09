"""The Auditor module split is behavioural compatibility, not a rewrite."""

import hashlib
import importlib
import json
from pathlib import Path

from assay import auditor
from assay import auditor_semantics as semantics

ROOT = Path(__file__).resolve().parents[1]
SURFACE = json.loads((ROOT / "tests/fixtures/public_surface_8350a28.json").read_text())


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_public_surface_fixture_is_the_graded_base_commit():
    assert SURFACE["base_commit"] == "8350a28d5d80991b048e89da71018a67e64b6ca9"
    assert sorted(SURFACE["modules"]) == ["auditor", "sandbox", "sweep"]
    assert sorted(SURFACE["auditor_prompts"]) == ["_PARTS_SYSTEM", "_SYSTEM"]


def test_auditor_prompts_are_byte_identical_to_the_pre_split_prompts():
    for name, expected in SURFACE["auditor_prompts"].items():
        text = getattr(semantics, name)
        assert len(text) == expected["length"]
        assert digest(text) == expected["sha256"]
        assert getattr(auditor, name) is text


def test_every_public_name_from_the_graded_base_survives_on_all_three_modules():
    """The committed surface cache makes this test valid in archive exports too."""
    for module_name, names in SURFACE["modules"].items():
        module = importlib.import_module(f"assay.{module_name}")
        missing = [name for name in names if not hasattr(module, name)]
        assert not missing, f"assay.{module_name} lost public compatibility names: {missing}"


def test_auditor_compatibility_names_are_the_same_objects_after_the_split():
    for name in SURFACE["modules"]["auditor"]:
        if hasattr(semantics, name):
            assert getattr(auditor, name) is getattr(semantics, name), name


def test_semantic_decision_pure_functions_still_answer_their_known_cases():
    assert auditor.decide({"verdict": "no_correct_answer", "compared_against": "nothing"}) == "no_correct_answer"
    assert (
        auditor.decide({"verdict": "no_correct_answer", "compared_against": "the database state"})
        == "has_correct_answer"
    )
    assert auditor.decide({"verdict": "uncertain", "compared_against": "nothing"}) is None
    parsed = auditor._parse('{"verdict": "no_correct_answer", "compared_against": "nothing"}')
    assert parsed == {"verdict": "no_correct_answer", "compared_against": "nothing"}
