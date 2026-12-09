"""The Auditor module split is behavioural compatibility, not a rewrite."""

import hashlib

from assay import auditor
from assay import auditor_semantics as semantics


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_auditor_prompts_are_byte_identical_to_the_pre_split_prompts():
    assert len(semantics._SYSTEM) == 1639
    assert digest(semantics._SYSTEM) == "03e484dedf204584e7ebef487c06409ddd969f794cc8d88ed7c3c2494875bd8d"
    assert len(semantics._PARTS_SYSTEM) == 1649
    assert digest(semantics._PARTS_SYSTEM) == "f90b2b49ccc5f7c4312df8d297a2394929f20853a6f6d7519e2347835a559de0"


def test_auditor_keeps_its_public_compatibility_names():
    for name in (
        "Auditor",
        "Override",
        "decide",
        "_SYSTEM",
        "_PARTS_SYSTEM",
        "_parse",
        "_names_nothing",
        "_quotes_something",
    ):
        assert hasattr(auditor, name), name
    for name in ("decide", "_SYSTEM", "_PARTS_SYSTEM", "_parse", "_names_nothing", "_quotes_something"):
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
