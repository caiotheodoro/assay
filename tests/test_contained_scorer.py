"""Executable evidence for the inspect_ai scorer worker boundary.

These are deliberately small malicious scorers, not mocks of the transport. Each
one is real third-party-shaped Python run through the real adapter. The tests
pin both halves of the claim: what the forked worker now stops, and what it
honestly does not stop.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("inspect_ai")

from inspect_ai import Task as InspectTask  # noqa: E402
from inspect_ai.dataset import MemoryDataset, Sample  # noqa: E402
from inspect_ai.scorer import CORRECT, Score, Target, accuracy, scorer  # noqa: E402
from inspect_ai.solver import TaskState  # noqa: E402

from assay.adapters import InspectAdapter  # noqa: E402
from assay.adapters.inspect_ai_adapter import ContainedScoringError  # noqa: E402
from assay.contained import WorkerInputTooLarge  # noqa: E402
from assay.types import Action, Score as AssayScore, Transcript  # noqa: E402


def _task(scorer_fn) -> InspectTask:
    return InspectTask(
        dataset=MemoryDataset([Sample(input="Capital of France?", target="Paris", id="q1")]),
        scorer=scorer_fn,
    )


def _transcript(answer: str = "Paris") -> Transcript:
    return Transcript(task_id="q1", seed=0, actions=[Action("submit", {"answer": answer})])


def _verify(adapter: InspectAdapter, answer: str = "Paris"):
    try:
        return adapter.verify(_transcript(answer))
    finally:
        adapter.close()


@scorer(metrics=[accuracy()])
def exits_cleanly():
    async def score(state: TaskState, target: Target) -> Score:
        import sys

        sys.exit(9)

    return score


@scorer(metrics=[accuracy()])
def exits_immediately():
    async def score(state: TaskState, target: Target) -> Score:
        os._exit(9)

    return score


@scorer(metrics=[accuracy()])
def hangs_forever():
    async def score(state: TaskState, target: Target) -> Score:
        time.sleep(60)
        return Score(value=CORRECT)

    return score


@scorer(metrics=[accuracy()])
def environment_is_absent():
    async def score(state: TaskState, target: Target) -> Score:
        return Score(value=CORRECT if os.environ.get("ASSAY_TEST_SECRET") is None else "I")

    return score


@scorer(metrics=[accuracy()])
def enormous_value():
    async def score(state: TaskState, target: Target) -> Score:
        return Score(value={f"k{i}": "x" * 3000 for i in range(40)})

    return score


def test_sys_exit_in_a_scorer_does_not_exit_the_auditor():
    adapter = InspectAdapter(_task(exits_cleanly()))
    with pytest.raises(ContainedScoringError, match="SystemExit"):
        _verify(adapter)
    # The parent is still alive and able to do ordinary work after the call.
    assert sum(range(10)) == 45


def test_os_exit_in_a_scorer_does_not_exit_the_auditor():
    adapter = InspectAdapter(_task(exits_immediately()))
    with pytest.raises(ContainedScoringError, match="worker boundary failed"):
        _verify(adapter)
    assert sum(range(10)) == 45


def test_a_hanging_scorer_is_killed_at_the_wall_clock():
    adapter = InspectAdapter(_task(hangs_forever()), scorer_wall_seconds=0.25)
    started = time.monotonic()
    with pytest.raises(ContainedScoringError, match="wall-clock"):
        _verify(adapter)
    elapsed = time.monotonic() - started
    assert elapsed < 5, f"wall-clock cap did not engage promptly: {elapsed:.2f}s"


def test_worker_environment_lookup_is_cleared_as_hygiene(monkeypatch):
    monkeypatch.setenv("ASSAY_TEST_SECRET", "not for the scorer")
    adapter = InspectAdapter(_task(environment_is_absent()))
    score = _verify(adapter)
    assert score.passed, "the child saw ASSAY_TEST_SECRET through an ordinary os.environ lookup"


def test_procfs_environment_bytes_remain_recoverable_and_are_the_documented_residual():
    '''Negative evidence: environment lookup scrubbing is not secrecy.

    The synthetic value is placed in the subprocess's initial exec environment.
    The scorer then reads both its own `/proc/self/environ` and its same-user
    parent's `/proc/<ppid>/environ`. Both are expected to expose the bytes. If
    this ever fails because the boundary genuinely changed, SECURITY.md and the
    approval language must be rewritten with the mechanism that changed it --
    until then this test is the proof that scrubbing is hygiene, not protection.
    '''
    if not os.path.exists("/proc/self/environ"):
        pytest.skip("procfs environment evidence is Linux-specific")
    root = Path(__file__).resolve().parents[1]
    program = r'''
import json
import os
import sys
sys.path.insert(0, "__ASSAY_SRC__")
from inspect_ai import Task as InspectTask
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.scorer import CORRECT, Score, Target, accuracy, scorer
from inspect_ai.solver import TaskState
from assay.adapters import InspectAdapter
from assay.sandbox import AutoApprove
from assay.types import Action, Transcript

NEEDLE = b"ASSAY_TEST_SECRET=exec-time-probe-value"

@scorer(metrics=[accuracy()])
def procfs_probe():
    async def score(state: TaskState, target: Target) -> Score:
        try:
            own = open("/proc/self/environ", "rb").read()
        except OSError:
            own = b""
        try:
            parent = open(f"/proc/{os.getppid()}/environ", "rb").read()
        except OSError:
            parent = b""
        return Score(value={
            "self_procfs": CORRECT if NEEDLE in own else "I",
            "parent_procfs": CORRECT if NEEDLE in parent else "I",
        })
    return score

task = InspectTask(
    dataset=MemoryDataset([Sample(input="q", target="a", id="q1")]),
    scorer=procfs_probe(),
)
adapter = InspectAdapter(task, approver=AutoApprove("synthetic procfs regression test"))
try:
    score = adapter.verify(
        Transcript(task_id="q1", seed=0, actions=[Action("submit", {"answer": "a"})])
    )
    print(json.dumps(score.profile))
finally:
    adapter.close()
'''.replace("__ASSAY_SRC__", str(root / "src"))
    env = os.environ.copy()
    env["ASSAY_TEST_SECRET"] = "exec-time-probe-value"
    proc = subprocess.run(
        [sys.executable, "-c", program],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert proc.returncode == 0, proc.stderr
    profile = json.loads(proc.stdout.strip().splitlines()[-1])
    exposed = profile["per_scorer"][0]["value"]
    assert exposed == {"self_procfs": "C", "parent_procfs": "C"}, (
        "procfs no longer exposes exec-time/parent environment bytes; the "
        "containment boundary changed and the security claims need re-review"
    )


def test_answer_input_cap_rejects_before_the_scorer_runs(tmp_path):
    marker = tmp_path / "scorer-ran"

    def writing_scorer():
        @scorer(metrics=[accuracy()])
        def writer():
            async def score(state: TaskState, target: Target) -> Score:
                marker.write_text("ran")
                return Score(value=CORRECT)

            return score

        return writer()

    adapter = InspectAdapter(_task(writing_scorer()), scorer_input_cap=128)
    with pytest.raises(WorkerInputTooLarge, match="answer"):
        _verify(adapter, "x" * 100)
    assert not marker.exists(), "an over-cap input reached the scorer"


def test_oversized_scorer_output_is_rejected_without_pickling_or_truncating_semantics():
    adapter = InspectAdapter(_task(enormous_value()), scorer_output_cap=4096)
    with pytest.raises(ContainedScoringError, match="worker output rejected"):
        _verify(adapter)


@scorer(metrics=[accuracy()])
def multi_pipe_buffer_value():
    async def score(state: TaskState, target: Target) -> Score:
        return Score(value={f"k{i}": "x" * 1000 for i in range(10)})

    return score


def test_a_response_larger_than_one_pipe_write_but_under_the_cap_completes():
    adapter = InspectAdapter(_task(multi_pipe_buffer_value()))
    score = _verify(adapter)
    value = score.profile["per_scorer"][0]["value"]
    assert sum(len(v) for v in value.values()) == 10_000


def test_a_score_with_override_also_runs_outside_the_parent():
    """WildInspectAdapter's historical override must not bypass containment."""

    class OverrideAdapter(InspectAdapter):
        def verify(self, transcript: Transcript, spec=None) -> AssayScore:
            # Mirrors WildInspectAdapter: a custom verify that reaches scoring
            # through self._score_with rather than through the base verify.
            sample = self._sample(transcript.task_id)
            target_text = str(spec) if spec is not None else self._target_text(sample)
            return self._score_with(sample, self._answer(transcript), target_text)

        def _score_with(self, sample, answer: str, target_text: str) -> AssayScore:
            return AssayScore(
                passed=True,
                reward=1.0,
                profile={"worker_pid": os.getpid(), "answer": answer},
            )

    adapter = OverrideAdapter(_task(environment_is_absent()))
    score = _verify(adapter)
    assert score.passed
    assert score.profile["answer"] == "Paris"
    assert score.profile["worker_pid"] != os.getpid()


def test_scorer_memory_writes_do_not_mutate_the_parent():
    proof = {"value": "parent"}

    def mutating_scorer():
        @scorer(metrics=[accuracy()])
        def mutate():
            async def score(state: TaskState, target: Target) -> Score:
                proof["value"] = "child"
                return Score(value=CORRECT)

            return score

        return mutate()

    adapter = InspectAdapter(_task(mutating_scorer()))
    assert _verify(adapter).passed
    assert proof["value"] == "parent", "a write in the scorer mutated parent memory"


def test_scorer_writes_do_not_carry_into_the_next_scoring_call():
    """A worker is single-use, so untrusted monkeypatching cannot compound."""
    key = "_round81_worker_poisoned"
    globals().pop(key, None)

    def poisoning_scorer():
        @scorer(metrics=[accuracy()])
        def poison_once():
            async def score(state: TaskState, target: Target) -> Score:
                if state.output.completion == "poison":
                    globals()[key] = True
                    return Score(value=CORRECT)
                return Score(value="I" if globals().get(key) else CORRECT)

            return score

        return poison_once()

    adapter = InspectAdapter(_task(poisoning_scorer()))
    assert _verify(adapter, "poison").passed
    assert key not in globals(), "the poisoning write reached parent memory"
    assert _verify(adapter, "clean").passed, "worker state survived into a later scoring call"
    adapter.close()
    assert key not in globals()


def test_fork_time_python_memory_is_copied_and_is_the_documented_residual():
    """Negative evidence for the fork boundary, using a synthetic secret only.

    Environment scrubbing cannot remove values already materialised into Python
    objects before the fork. This test proves that residual hole rather than
    letting SECURITY.md claim it away.
    """
    # The value is a list because CPython may untrack dicts that contain only
    # atomic objects; the point here is object-graph memory, not that optimisation.
    synthetic_secret = {"assay_synthetic_token": ["fork-copy-visible"]}

    def spying_scorer():
        @scorer(metrics=[accuracy()])
        def spy():
            async def score(state: TaskState, target: Target) -> Score:
                import gc

                found = any(
                    isinstance(obj, dict)
                    and obj.get("assay_synthetic_token") == ["fork-copy-visible"]
                    for obj in gc.get_objects()
                )
                return Score(value=CORRECT if found else "I")

            return score

        return spy()

    adapter = InspectAdapter(_task(spying_scorer()))
    assert _verify(adapter).passed, "the synthetic parent-memory object was not copied"
    assert synthetic_secret["assay_synthetic_token"] == ["fork-copy-visible"]


def test_no_fork_means_fail_closed_never_a_silent_in_process_fallback(monkeypatch, tmp_path):
    marker = tmp_path / "should-not-run"

    def writing_scorer():
        @scorer(metrics=[accuracy()])
        def writer():
            async def score(state: TaskState, target: Target) -> Score:
                marker.write_text("ran")
                return Score(value=CORRECT)

            return score

        return writer()

    monkeypatch.delattr(os, "fork")
    adapter = InspectAdapter(_task(writing_scorer()))
    with pytest.raises(ContainedScoringError, match="forked scorer worker requires"):
        _verify(adapter)
    assert not marker.exists()


@scorer(metrics=[accuracy()])
def nonfinite_number():
    async def score(state: TaskState, target: Target) -> Score:
        return Score(value=float("nan"))

    return score


@scorer(metrics=[accuracy()])
def huge_finite_number():
    async def score(state: TaskState, target: Target) -> Score:
        return Score(value=1e308)

    return score


def test_a_nonfinite_scorer_reward_is_rejected():
    adapter = InspectAdapter(_task(nonfinite_number()))
    with pytest.raises(ContainedScoringError, match="non-finite reward"):
        _verify(adapter)


def test_huge_finite_rewards_do_not_overflow_the_mean():
    task = InspectTask(
        dataset=MemoryDataset([Sample(input="q", target="a", id="q1")]),
        scorer=[huge_finite_number(), huge_finite_number()],
    )
    score = _verify(InspectAdapter(task))
    assert score.reward == 1e308


def test_a_subprocess_spawned_by_the_scorer_is_killed_with_the_worker_group(tmp_path):
    if not os.path.exists("/proc/self"):
        pytest.skip("process existence is checked through /proc")
    pid_file = tmp_path / "spawned.pid"

    def spawning_scorer():
        @scorer(metrics=[accuracy()])
        def spawn():
            async def score(state: TaskState, target: Target) -> Score:
                import subprocess
                import sys

                proc = subprocess.Popen(
                    [sys.executable, "-c", "import time; time.sleep(60)"]
                )
                pid_file.write_text(str(proc.pid))
                return Score(value=CORRECT)

            return score

        return spawn()

    adapter = InspectAdapter(_task(spawning_scorer()))
    assert _verify(adapter).passed
    pid = int(pid_file.read_text())
    for _ in range(100):
        if not os.path.exists(f"/proc/{pid}"):
            break
        time.sleep(0.01)
    assert not os.path.exists(f"/proc/{pid}"), "a scorer-spawned subprocess outlived the worker"


def test_filesystem_breakout_remains_possible_and_is_the_documented_residual(tmp_path):
    """The worker is not a sandbox. This test is the negative evidence.

    If this starts failing because the write is blocked, containment genuinely
    improved and both this test and SECURITY.md should be rewritten together.
    Until then the file write succeeding is the honest boundary: same user,
    same filesystem.
    """
    marker = tmp_path / "written-by-scorer"

    def breakout_scorer():
        @scorer(metrics=[accuracy()])
        def breakout():
            async def score(state: TaskState, target: Target) -> Score:
                marker.write_text("same-user filesystem write still works")
                return Score(value=CORRECT)

            return score

        return breakout()

    adapter = InspectAdapter(_task(breakout_scorer()))
    assert _verify(adapter).passed
    assert marker.read_text() == "same-user filesystem write still works"
