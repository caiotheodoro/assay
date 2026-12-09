"""`assay.rebuild`: a task that is rebuilt differently is reported; one that cannot be built is not passed."""

import os
from pathlib import Path

import pytest

pytest.importorskip("inspect_ai")

from assay import rebuild  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ENV = {
    **os.environ,
    "PYTHONPATH": os.pathsep.join([str(ROOT / "tests"), str(ROOT / "src"), os.environ.get("PYTHONPATH", "")]),
}


def check(name: str, **kw) -> rebuild.RebuildResult:
    return rebuild.rebuild_check(
        f"fixtures_rebuild.tasks:{name}", approve="synthetic fixture", env=ENV, timeout=120, **kw
    )


def test_a_seeded_task_with_chat_messages_and_images_is_identical_across_processes():
    r = check("seeded")
    assert r.status == rebuild.IDENTICAL and r.distinct_builds == 1 and r.n_samples == [40, 40, 40]
    assert not r.nondeterministic


def test_an_unseeded_sample_shuffle_is_reported_as_a_reordering():
    r = check("unseeded_order")
    assert r.status == rebuild.DIFFERS and r.kind == "sample_order"
    assert r.samples_not_shared == 0 and r.positions_differing > 0


def test_an_unseeded_choice_shuffle_is_reported_as_changed_content():
    r = check("unseeded_choices")
    assert r.status == rebuild.DIFFERS and r.kind == "sample_content" and r.samples_not_shared > 0


def test_an_unseeded_global_rng_draw_baked_into_the_prompt_is_seen():
    assert check("global_rng_fewshot").status == rebuild.DIFFERS


def test_a_task_that_reseeds_the_global_rng_is_not_a_finding():
    assert check("reseeds_global_rng").status == rebuild.IDENTICAL


@pytest.mark.parametrize("name", ["raises", "empty"])
def test_a_task_that_cannot_be_built_is_not_passed_and_not_flagged(name):
    r = check(name)
    assert r.status == rebuild.NOT_BUILT and r.reason and not r.nondeterministic


def test_consent_is_required_and_two_builds_are_the_minimum():
    with pytest.raises(PermissionError):
        rebuild.rebuild_check("fixtures_rebuild.tasks:seeded", approve=" ")
    with pytest.raises(ValueError):
        rebuild.rebuild_check("fixtures_rebuild.tasks:seeded", approve="x", builds=1)


def test_compare_is_pure_and_names_the_kind():
    a = {"n_samples": 3, "n_hashed": 3, "sample_hashes": ["x", "y", "z"]}
    b = {"n_samples": 3, "n_hashed": 3, "sample_hashes": ["z", "y", "x"]}
    c = {"n_samples": 3, "n_hashed": 3, "sample_hashes": ["x", "y", "w"]}
    assert rebuild.compare("t", [a, a, a]).status == rebuild.IDENTICAL
    assert rebuild.compare("t", [a, b, a]).kind == "sample_order"
    assert rebuild.compare("t", [a, c]).kind == "sample_content"
    assert rebuild.compare("t", [a]).status == rebuild.NOT_BUILT
    # a prefix of a larger dataset cannot tell reordering from changed content
    big = [{"n_samples": 9, "n_hashed": 3, "sample_hashes": h} for h in (["x", "y", "z"], ["q", "y", "x"])]
    assert rebuild.compare("t", big).kind == "sample_order_or_content"


def test_message_ids_and_object_addresses_do_not_make_two_builds_differ():
    from inspect_ai.dataset import Sample
    from inspect_ai.model import ChatMessageUser

    one = Sample(input=[ChatMessageUser(content="q")], target="t")
    two = Sample(input=[ChatMessageUser(content="q")], target="t")
    assert rebuild.sample_hash(one) == rebuild.sample_hash(two)
    assert rebuild.canonical(object()) == rebuild.canonical(object())


def test_a_build_that_hangs_is_killed_and_not_passed():
    r = rebuild.rebuild_check("fixtures_rebuild.tasks:hangs", approve="synthetic fixture", env=ENV, timeout=3)
    assert r.status == rebuild.NOT_BUILT and r.reason.startswith("build_timeout")


def test_the_watchdog_can_stop_a_build_and_its_reason_is_kept():
    r = rebuild.rebuild_check(
        "fixtures_rebuild.tasks:hangs",
        approve="synthetic fixture",
        env=ENV,
        timeout=120,
        watchdog=lambda: "cache directory exceeded its allowance",
    )
    assert r.status == rebuild.NOT_BUILT
    assert r.reason == "build_stopped: cache directory exceeded its allowance"
    assert r.build_seconds[0] < 30
