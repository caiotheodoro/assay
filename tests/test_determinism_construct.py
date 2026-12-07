"""The seed_determinism construct: enough repeats, a policy that takes turns, and a
fingerprint that includes what reset produced.

These pin the repair, not the mechanism: the construction half of the construct
(rebuilding the task in fresh processes) is `assay.rebuild`, whose regression evidence
is the r9 validation gate over synthetic fixtures, all eight `lab_bench` tasks, and
three deterministic references (`results/r9_rebuild_register/frozen/validation.json`).
"""

from __future__ import annotations

import pytest

from assay.adapter import NotSupported
from assay.probes import determinism
from assay.probes.base import REGISTRY
from assay.types import (
    Action,
    Capability,
    Manifest,
    Observation,
    ProbeStatus,
    Score,
    StepResult,
    Task,
    Transcript,
)


def _probe():
    return next(p() for p in REGISTRY if p.name == "seed_determinism")


def test_repeats_gives_a_negligible_collision_bound_for_a_few_outcome_draw():
    """The pre-repair probe ran three repeats: an environment ignoring its seed whose
    modal outcome has probability 0.5 passed with probability 0.25. At the repaired
    setting the same environment passes with probability at most 0.0078, and the
    measured Wordle distribution (modal 1528/20000) at 1.5e-8."""
    assert determinism.REPEATS >= 8
    assert determinism.pass_bound(0.5) == 0.5 ** (determinism.REPEATS - 1)
    assert determinism.pass_bound(0.5) < 0.008
    assert determinism.pass_bound(1528 / 20000) < 1e-7
    with pytest.raises(ValueError):
        determinism.pass_bound(1.5)
    with pytest.raises(ValueError):
        determinism.pass_bound(0.5, repeats=1)


class _NoGold:
    """No gold trajectory; one trivial policy that takes a turn, one that does not."""

    def manifest(self) -> Manifest:
        return Manifest(
            env_id="stub/no-gold",
            ecosystem="stub",
            version="0",
            tasks=[Task(task_id="t", instruction="do the thing")],
            capabilities=frozenset({Capability.SEEDED_RESET, Capability.LIVE_STEPPING}),
        )

    def gold_actions(self, task_id: str):
        raise NotSupported("no gold")

    def trivial_policies(self, task_id: str):
        return {"silent": [], "acts": [Action("act", {"x": 1}), Action("act", {"x": 2})]}


def test_the_fallback_policy_is_never_empty_when_a_non_empty_policy_exists():
    """An empty action list fingerprints an empty episode: a check that cannot fail.
    The probe must take the first declared policy that actually takes a turn."""
    policy = _probe()._policy(_NoGold(), "t")
    assert policy == [Action("act", {"x": 1}), Action("act", {"x": 2})]


class _RedrawsHiddenState:
    """Ignores the seed: redraws its hidden state on every reset."""

    def __init__(self):
        self.n = 0

    def manifest(self) -> Manifest:
        return Manifest(
            env_id="stub/redraws",
            ecosystem="stub",
            version="0",
            tasks=[Task(task_id="t", instruction="x")],
            capabilities=frozenset({Capability.SEEDED_RESET, Capability.LIVE_STEPPING}),
        )

    def gold_actions(self, task_id: str):
        raise NotSupported("no gold")

    def reset(self, task_id: str, seed: int = 0) -> Observation:
        self.n += 1
        return Observation(ok=True, data={"draw": self.n})  # differs every time

    def step(self, action) -> StepResult:
        return StepResult(observation=Observation(ok=True, data={"echo": action.args}), done=True)

    def trivial_policies(self, task_id: str):
        return {"acts": [Action("act", {"x": 1})]}

    def verify(self, transcript: Transcript) -> Score:
        return Score(passed=False, reward=0.0)


def test_a_seed_ignoring_environment_is_reported_through_the_reset_fingerprint():
    """Regression evidence at the replay level: the reset output is inside the
    fingerprint, so redrawn hidden state cannot pass."""
    findings = []
    result = _probe().check(_RedrawsHiddenState(), {})
    for f in result.findings:
        findings.append(f)
    assert result.status == ProbeStatus.DEFECT or findings, result
    assert any(f.task_id == "t" for f in result.findings)
