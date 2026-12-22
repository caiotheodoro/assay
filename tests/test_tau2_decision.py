"""Scoring rules of the tau2 decision study, on synthetic truth. No model, no tau2 data."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "tau2_decision", Path(__file__).resolve().parents[1] / "scripts" / "tau2_decision.py"
)
assert _SPEC and _SPEC.loader
td = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(td)

TRUTH = {f"t{i}": i < 4 for i in range(10)}  # 4 positives, 6 negatives


def test_parse_verdict_reads_the_last_object_with_the_key():
    assert td.parse_verdict('{"defective": false} then {"defective": true, "problem": "x"}') is True
    assert td.parse_verdict('```json\n{"defective": "false"}\n```') is False
    assert td.parse_verdict('{"problem": "a \\"quoted\\" brace }"}') is None
    assert td.parse_verdict("no json here") is None


def test_parse_tool_needs_args_object():
    assert td.parse_tool('{"tool": "get_user", "args": {"user_id": "a"}}') == ("get_user", {"user_id": "a"})
    assert td.parse_tool('{"tool": "get_user"}') is None


def test_tie_ratio_makes_both_constants_cost_the_same():
    r = td.tie_ratio(TRUTH)
    assert r == pytest.approx(6 / 4)
    assert td.loss(td.confusion(TRUTH, set()), r) == td.loss(td.confusion(TRUTH, set(TRUTH)), r)


def test_saving_at_tie_ratio_is_negatives_times_youden_j():
    flagged = {"t0", "t1", "t2", "t5"}  # sens 3/4, spec 5/6
    j = 3 / 4 + 5 / 6 - 1
    assert td.saving_over_constants(TRUTH, flagged, td.tie_ratio(TRUTH)) == pytest.approx(6 * j)


def test_constants_save_nothing_and_silence_cannot_pass():
    r = td.tie_ratio(TRUTH)
    assert td.saving_over_constants(TRUTH, set(), r) == 0
    assert td.saving_over_constants(TRUTH, set(TRUTH), r) == 0
    random_like = {"t0", "t1", "t4", "t5", "t6"}  # half of each class: J = 0
    assert td.saving_over_constants(TRUTH, random_like, r) == pytest.approx(0)


def test_hypergeom_p_is_one_for_no_hits_and_small_for_perfect():
    assert td.hypergeom_p(td.confusion(TRUTH, set())) == 1.0
    assert td.hypergeom_p(td.confusion(TRUTH, {"t0", "t1", "t2", "t3"})) == pytest.approx(1 / 210)


def test_holm_steps_down_and_stops_at_the_first_failure():
    assert td.holm({"a": 0.01, "b": 0.02, "c": 0.04}) == {"a": True, "b": True, "c": True}
    assert td.holm({"a": 0.01, "b": 0.03, "c": 0.04}) == {"a": True, "b": False, "c": False}


def test_majority_counts_no_answer_as_not_flagged():
    recs = [{"task": "t0", "verdict": True}, {"task": "t0", "verdict": None}, {"task": "t0", "verdict": True}]
    recs += [{"task": "t1", "verdict": True}, {"task": "t1", "verdict": None}, {"task": "t1", "verdict": False}]
    assert td.majority(recs, 3) == {"t0"}


def test_bootstrap_counts_are_seeded_and_conserve_size():
    a = td.bootstrap_counts(TRUTH, {"t0"})
    assert a == td.bootstrap_counts(TRUTH, {"t0"})
    assert all(pos + neg == len(TRUTH) for pos, neg, _, _ in a[:50])


def test_auc_of_a_perfect_score_is_one():
    assert td.auc(TRUTH, {t: float(d) for t, d in TRUTH.items()}) == 1.0


def test_worth_running_band_is_where_both_constants_lose():
    cm = td.confusion(TRUTH, {"t0", "t1", "t2", "t5"})  # tp 3, fp 1, fn 1, tn 5
    band = td.worth_running_band(cm)
    assert band == {"lo": round(1 / 3, 4), "hi": 5.0}
    for r in (0.5, 1.0, 4.9):
        assert td.saving_over_constants(TRUTH, {"t0", "t1", "t2", "t5"}, r) > 0
    for r in (0.2, 5.5):
        assert td.saving_over_constants(TRUTH, {"t0", "t1", "t2", "t5"}, r) < 0


def test_worth_running_band_is_empty_without_a_true_finding_or_below_chance():
    assert td.worth_running_band(td.confusion(TRUTH, set())) == {"lo": None, "hi": None}
    below_chance = td.confusion(TRUTH, {"t0", "t4", "t5", "t6", "t7"})  # tp 1, fp 4, fn 3, tn 2
    assert td.worth_running_band(below_chance) == {"lo": None, "hi": None}
