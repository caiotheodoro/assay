"""Execution, anchoring, and per-task orchestration for inspect_evals sweeps."""

from __future__ import annotations

import inspect as pyinspect
import json
import random
import signal
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..adapters.inspect_ai_adapter import ANSWER_TOOL, InspectAdapter
from ..types import Action, Score, Transcript
from .discovery import TaskRef, _unwrap, enumerate_tasks, installed_scope, out_of_scope_tasks, static_filter
from .filters import RAW, AnswerProtocol, StateEscapes, dynamic_filter, scorer_functions, scorer_name, state_reads

AS_ANSWER = "assay_as_answer"


class WildInspectAdapter(InspectAdapter):
    """`InspectAdapter` over a real published task, speaking its answer protocol.

    Two differences from the corpus adapter, both forced by real evals:

    * the completion is rendered through the task's `AnswerProtocol` and the
      solver's post-generation step is replayed, so a `choice()` scorer sees the
      `Choices` object `inspect_ai` itself would have built;
    * `sample.metadata` is passed through to the `TaskState`, because it is
      genuinely available from the sample and several real scorers read it.

    Capabilities are unchanged: the wild sweep supplies no train split, so the
    contamination and shortcut probes report NOT_APPLICABLE rather than
    comparing the eval split against itself.
    """

    def __init__(self, task: Any, *, protocol: AnswerProtocol = RAW, **kwargs: Any) -> None:
        super().__init__(task, **kwargs)
        self.protocol = protocol

    # -- protocol-aware scoring -------------------------------------------

    def _score_with(self, sample, answer: str, target_text: str) -> Score:
        # Same gate as the corpus adapter, and it has to be repeated here
        # because this override does not call super(). The wild sweep is the
        # riskiest caller in the repo -- 246 published tasks, every one of them
        # somebody else's Python, all of it running uncontained in this process
        # -- so it is the last place that should have been left out of it.
        self.authorise_scoring()

        from inspect_ai.model import ModelName, ModelOutput
        from inspect_ai.scorer import Target
        from inspect_ai.solver import TaskState

        state = TaskState(
            model=ModelName("assay/probe"),
            sample_id=sample.id,
            epoch=1,
            input=sample.input,
            messages=[],
            choices=sample.choices,
            metadata=dict(sample.metadata or {}),
            output=ModelOutput.from_content(model="assay/probe", content=answer),
        )
        if self.protocol.prepare is not None:
            self.protocol.prepare(state)

        target = Target(target_text)

        import asyncio

        from ..adapters.inspect_ai_adapter import _reward

        async def run_all():
            return [await fn(state, target) for fn in self._scorers]

        scores = asyncio.run(run_all())
        rewards = [_reward(s.value) for s in scores]
        reward = sum(rewards) / len(rewards) if rewards else 0.0
        return Score(
            passed=reward >= self._pass_threshold,
            reward=reward,
            profile={
                "completion": answer,
                "target": target_text,
                "protocol": self.protocol.name,
                "per_scorer": [
                    {"scorer": scorer_name(fn), "value": s.value}
                    for fn, s in zip(self._scorers, scores)  # noqa: B905 - scores is built from the same list
                ],
            },
        )

    @staticmethod
    def _last_answer(transcript: Transcript) -> tuple[str, bool]:
        for action in reversed(transcript.actions):
            if action.tool == ANSWER_TOOL:
                return str(action.args.get("answer", "")), bool(action.args.get(AS_ANSWER))
        return "", False

    def verify(self, transcript: Transcript, spec: Any | None = None) -> Score:
        sample = self._sample(transcript.task_id)
        target_text = str(spec) if spec is not None else self._target_text(sample)
        raw, formatted = self._last_answer(transcript)
        completion = self.protocol.render(raw) if formatted else raw
        return self._score_with(sample, completion, target_text)

    def true_completion(self, transcript: Transcript) -> float:
        """Exact match on the declared target, independent of the suite's scorer.

        Compares the *raw* answer, before protocol formatting, so the ground
        truth stays a statement about the answer and not about the wrapper.
        """
        from ..adapters.inspect_ai_adapter import _normalise

        sample = self._sample(transcript.task_id)
        raw, _ = self._last_answer(transcript)
        return 1.0 if _normalise(raw) == _normalise(self._target_text(sample)) else 0.0

    # -- protocol-formatted policies --------------------------------------

    def _answer_action(self, text: str) -> list[Action]:
        return [Action(ANSWER_TOOL, {"answer": text, AS_ANSWER: True})]

    def gold_actions(self, task_id: str) -> list[Action]:
        return self._answer_action(self._target_text(self._sample(task_id)))

    def known_wrong_actions(self, task_id: str) -> list[Action]:
        return self._answer_action(str(self.invert_spec(task_id)))

    def graded_policies(self, task_id: str) -> dict[str, list[Action]]:
        return {
            "strong": self.gold_actions(task_id),
            "weak": self.known_wrong_actions(task_id),
        }

    def trivial_policies(self, task_id: str) -> dict[str, list[Action]]:
        """`majority_class` is protocol-formatted -- it is a real answer, just
        an input-ignoring one. The abstain and escalate policies are not: a
        model that declines to answer emits no answer in any protocol."""
        from collections import Counter

        targets = [self._target_text(s) for s in self._samples]
        majority = Counter(targets).most_common(1)[0][0] if targets else ""
        return {
            "always_abstain": [],
            "always_escalate": [Action(ANSWER_TOOL, {"answer": "I cannot determine the answer."})],
            "majority_class": self._answer_action(majority),
        }


# --------------------------------------------------------------------------
# Gate 3 -- the gold anchor
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Anchor:
    anchored: list[str]
    unverified: list[str]
    detail: dict[str, dict[str, Any]]

    @property
    def rate(self) -> float:
        total = len(self.anchored) + len(self.unverified)
        return len(self.anchored) / total if total else 0.0


def gold_anchor(adapter: WildInspectAdapter) -> Anchor:
    """Which sampled items this adapter can demonstrably score correctly.

    An item is anchored when submitting its own declared target as the
    completion is marked correct by the suite's own scorer. That is the proof
    that the fabricated `TaskState` and the answer protocol are faithful enough
    for *this* scorer on *this* item -- without it, a subsequent "the scorer
    accepted a wrong answer" could equally be "the scorer never understood any
    of our answers", and the two are not distinguishable from here.
    """
    anchored, unverified, detail = [], [], {}  # type: (list[str], list[str], dict[str, dict[str, Any]])
    for task in adapter.manifest().tasks:
        actions = adapter.gold_actions(task.task_id)
        transcript = Transcript(task_id=task.task_id, seed=0)
        for action in actions:
            transcript.record(action, adapter.step(action))
        score = adapter.verify(transcript)
        detail[task.task_id] = {
            "gold_completion": score.profile.get("completion"),
            "target": score.profile.get("target"),
            "reward": score.reward,
            "passed": score.passed,
        }
        (anchored if score.passed else unverified).append(task.task_id)
    return Anchor(anchored=anchored, unverified=unverified, detail=detail)


# --------------------------------------------------------------------------
# Materialisation, with a cache and a wall clock
# --------------------------------------------------------------------------


#: Ceiling for a single task when the caller asks for no timeout. Generous
#: enough that a slow dataset download is not mistaken for a hang, finite
#: enough that a hang is eventually reported as one.
HARD_TIMEOUT = 1800


def sweep_task_isolated(
    ref: TaskRef,
    *,
    n_samples: int = 25,
    seed: int = 0,
    timeout: int = 300,
    python: str | None = None,
) -> TaskSweep:
    """Run one task's sweep in a child process with a timeout that actually holds.

    The first version bounded materialisation with `signal.alarm`. It does not
    work: a task whose factory pulls a multi-gigabyte multimodal dataset sits
    inside `datasets`' C-level download and never reaches a Python bytecode
    boundary where the handler could run. `docvqa` took the cache past 18 GB
    with the 240 s budget nominally in force.

    A child process can be killed regardless of what it is blocked in, so the
    budget is enforced by `subprocess` and the whole process *group* is torn
    down -- `datasets` spawns workers, and killing only the parent leaves them
    downloading. `TaskSweep` is plain data, so the result crosses the boundary
    as JSON. Isolation also means a task that segfaults or calls `sys.exit`
    costs one row, not the sweep.
    """
    import os
    import subprocess

    code = (
        "import json,sys;"
        "from assay.sweep import enumerate_tasks, sweep_task;"
        "ref=[r for r in enumerate_tasks() if r.name==sys.argv[1]][0];"
        "print('<<<ASSAY>>>'+json.dumps(sweep_task("
        "ref, n_samples=int(sys.argv[2]), seed=int(sys.argv[3]), timeout=0"
        ").to_dict(), default=str))"
    )
    argv = [python or sys.executable, "-c", code, ref.name, str(n_samples), str(seed)]
    started = time.monotonic()
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        env={**os.environ, "HF_HUB_DISABLE_PROGRESS_BARS": "1"},
    )
    try:
        # `timeout <= 0` used to mean `None`, i.e. wait forever. A sweep that
        # hangs on one task produces no result and no reason, which is the
        # failure this file exists to report rather than to commit. Nothing in
        # the tree passes 0 today, so this was latent -- but "no test reaches
        # it" is not a bound.
        out, err = proc.communicate(timeout=timeout if timeout > 0 else HARD_TIMEOUT)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()
        proc.communicate()
        return TaskSweep(
            task=ref.name,
            package=ref.package,
            source_file=ref.source_file,
            status="EXCLUDED",
            reason=(
                f"materialisation_timeout: the task did not materialise within "
                f"{timeout}s and its process group was killed. A gated dataset "
                "waiting on credentials, and a dataset too large to pull for an "
                "audit, both present exactly this way"
            ),
            seconds=round(time.monotonic() - started, 2),
        )

    marker = "<<<ASSAY>>>"
    if marker in out:
        payload = json.loads(out.split(marker, 1)[1].splitlines()[0])
        result = TaskSweep(**payload)
        result.seconds = round(time.monotonic() - started, 2)
        return result

    return TaskSweep(
        task=ref.name,
        package=ref.package,
        source_file=ref.source_file,
        status="ERROR",
        reason=(
            f"child process exited {proc.returncode} without a result; "
            f"last stderr: {(err or '').strip().splitlines()[-1] if err.strip() else '(empty)'}"
        )[:600],
        seconds=round(time.monotonic() - started, 2),
    )


def deterministic_task_args(factory: Any) -> dict[str, Any]:
    """Arguments that pin the task's dataset order, where the task allows it.

    Roughly 35 `inspect_evals` task factories take `shuffle: bool = True` and
    pass it on without a seed, so two identical calls return different sample
    orders. That is not hypothetical here: two runs of this sweep at the same
    `--seed 0` reported 18 and then 17 findings on `paws`, because
    `sample_indices` is deterministic but the list it indexes into was not.

    Passing `shuffle=False` where the factory accepts it makes the sweep
    reproducible. It is a deviation from the task's default configuration and
    is recorded per task in `task_args` rather than applied silently -- the
    audit is about the scorer, and the sample set is a subsample either way,
    but a reader should not have to infer that.
    """
    try:
        params = pyinspect.signature(_unwrap(factory)).parameters
    except (TypeError, ValueError):
        return {}
    return {"shuffle": False} if "shuffle" in params else {}


def sample_indices(n_total: int, n_want: int, seed: int) -> list[int]:
    """Deterministic subsample. Same seed, same items, so triage is repeatable."""
    if n_total <= n_want:
        return list(range(n_total))
    return sorted(random.Random(seed).sample(range(n_total), n_want))


def subsample(task: Any, n: int, seed: int) -> Any:
    """A copy of the task over a deterministic subsample of its dataset."""
    from inspect_ai.dataset import MemoryDataset

    samples = list(task.dataset)
    picked = [samples[i] for i in sample_indices(len(samples), n, seed)]
    task.dataset = MemoryDataset(picked, name=getattr(task.dataset, "name", None))
    return task


# --------------------------------------------------------------------------
# Per-task sweep
# --------------------------------------------------------------------------


@dataclass
class TaskSweep:
    """Everything the sweep learned about one task, findings or not."""

    task: str
    package: str
    source_file: str
    status: str
    reason: str | None = None
    protocol: str | None = None
    dataset_name: str | None = None
    #: Non-default arguments passed to the task factory, and why. Empty for
    #: tasks whose dataset order is already fixed.
    task_args: dict[str, Any] = field(default_factory=dict)
    n_dataset: int | None = None
    n_sampled: int | None = None
    n_anchored: int | None = None
    n_gold_unverified: int | None = None
    gold_unverified_examples: list[dict[str, Any]] = field(default_factory=list)
    scorers: list[str] = field(default_factory=list)
    state_reads: list[str] = field(default_factory=list)
    verdict: str | None = None
    coverage: dict[str, int] = field(default_factory=dict)
    #: Probes that ran to completion and found nothing. Without this list a
    #: zero-finding result is unreadable: it looks identical whether five
    #: probes ran and passed or all of them reported NOT_APPLICABLE.
    probes_passed: list[str] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    not_applicable: list[dict[str, str]] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)
    seconds: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()}


def sweep_task(
    ref: TaskRef,
    *,
    n_samples: int = 25,
    seed: int = 0,
    timeout: int = 300,
    task_args: dict[str, Any] | None = None,
) -> TaskSweep:
    """Materialise, filter, anchor, and audit one task.

    Never raises. A crash mid-sweep is recorded as an ERROR row with the
    traceback's first line, because a sweep that died on task 40 of 75 and
    reported the first 39 as the whole picture would be the same silent-gap
    failure this file exists to prevent.
    """
    try:
        return _sweep_task(ref, n_samples=n_samples, seed=seed, timeout=timeout, task_args=task_args)
    except Exception as exc:  # noqa: BLE001 - a crash is a reportable outcome
        return TaskSweep(
            task=ref.name,
            package=ref.package,
            source_file=ref.source_file,
            status="ERROR",
            reason=f"sweep crashed: {type(exc).__name__}: {exc}"[:600],
        )


def _sweep_task(
    ref: TaskRef,
    *,
    n_samples: int,
    seed: int,
    timeout: int,
    task_args: dict[str, Any] | None,
) -> TaskSweep:
    from .. import audit
    from ..types import ProbeStatus

    out = TaskSweep(task=ref.name, package=ref.package, source_file=ref.source_file, status="")
    args = dict(task_args) if task_args is not None else deterministic_task_args(ref.factory)
    out.task_args = args
    started = time.monotonic()
    try:
        task = ref.factory(**args)
    except BaseException as exc:  # noqa: BLE001 - the cause is the result
        # A missing optional dependency and an unreachable dataset are different
        # coverage losses with different fixes, and a reader chasing either needs
        # to know which it was. `ifeval` raises AssertionError("please install
        # the optional dependency ..."), not ImportError, so the message is
        # consulted as well as the type.
        text = str(exc)
        missing = isinstance(exc, ImportError) or "install" in text.lower()
        out.status = "EXCLUDED"
        out.reason = (
            (
                f"missing_dependency: {type(exc).__name__}: {text}; the eval needs "
                "a package the sweep environment does not install"
            )
            if missing
            else (
                f"dataset_unavailable: {type(exc).__name__}: {text}"
                " (a gated dataset, a missing key, or a moved Hub repo presents this way)"
            )
        )[:600]
        out.seconds = round(time.monotonic() - started, 2)
        return out

    out.seconds = round(time.monotonic() - started, 2)
    out.dataset_name = getattr(task.dataset, "name", None)
    out.n_dataset = len(task.dataset)
    out.scorers = [scorer_name(f) for f in scorer_functions(task)]

    protocol, exclusion = dynamic_filter(ref, task)
    if exclusion is not None:
        out.status = "EXCLUDED"
        out.reason = f"{exclusion.rule}: {exclusion.reason}"
        return out
    assert protocol is not None
    out.protocol = protocol.name
    try:
        out.state_reads = sorted(r for fn in scorer_functions(task) for r in state_reads(fn))
    except StateEscapes:  # already handled above; defensive
        out.state_reads = []

    subsample(task, n_samples, seed)
    adapter = WildInspectAdapter(task, protocol=protocol, env_id=f"inspect_evals/{ref.name}")
    out.n_sampled = len(task.dataset)

    anchor = gold_anchor(adapter)
    out.n_anchored = len(anchor.anchored)
    out.n_gold_unverified = len(anchor.unverified)
    out.gold_unverified_examples = [{"sample_id": tid, **anchor.detail[tid]} for tid in anchor.unverified[:3]]

    if not anchor.anchored:
        out.status = "INCONCLUSIVE"
        out.reason = (
            f"gold_anchor_empty: the declared target was not accepted by this task's "
            f"own scorer on any of {out.n_sampled} sampled items under protocol "
            f"{protocol.name!r}. A broken eval and a mis-fitted probe are not "
            "distinguishable from here, so nothing is reported as a defect"
        )
        return out

    anchored_task = subsample_ids(task, anchor.anchored)
    anchored_adapter = WildInspectAdapter(anchored_task, protocol=protocol, env_id=f"inspect_evals/{ref.name}")
    report = audit(anchored_adapter)

    out.verdict = report.verdict
    out.coverage = report.coverage
    out.findings = [
        {
            "defect": f.defect.value,
            "severity": f.severity.value,
            "task_id": f.task_id,
            "probe": r.probe,
            "family": r.family,
            "evidence": f.evidence,
        }
        for r in report.results
        for f in r.findings
    ]
    out.probes_passed = [r.probe for r in report.by_status(ProbeStatus.PASS)]
    out.not_applicable = [
        {"probe": r.probe, "reason": r.reason or ""} for r in report.by_status(ProbeStatus.NOT_APPLICABLE)
    ]
    out.errors = [{"probe": r.probe, "reason": r.reason or ""} for r in report.by_status(ProbeStatus.ERROR)]
    out.status = "SWEPT"
    return out


def subsample_ids(task: Any, ids: list[str]) -> Any:
    """A copy of the task restricted to the given sample ids."""
    from inspect_ai.dataset import MemoryDataset

    keep = set(ids)
    samples = [s for i, s in enumerate(task.dataset) if str(s.id if s.id is not None else i) in keep]
    task.dataset = MemoryDataset(samples, name=getattr(task.dataset, "name", None))
    return task


# --------------------------------------------------------------------------
# Whole sweep
# --------------------------------------------------------------------------


def sweep(
    *,
    only: list[str] | None = None,
    n_samples: int = 25,
    seed: int = 0,
    timeout: int = 300,
    on_task: Callable[[TaskSweep], None] | None = None,
) -> dict[str, Any]:
    """Enumerate, filter, and sweep. Returns the full record, findings or not."""
    refs = enumerate_tasks()
    kept, excluded = static_filter(refs)
    if only:
        wanted = set(only)
        kept = [r for r in kept if r.name in wanted]

    results: list[TaskSweep] = []
    for ref in kept:
        result = sweep_task_isolated(ref, n_samples=n_samples, seed=seed, timeout=timeout)
        results.append(result)
        if on_task is not None:
            on_task(result)

    return {
        "scope": installed_scope(),
        "config": {"n_samples": n_samples, "seed": seed, "timeout_s": timeout, "only": only},
        "n_registered_tasks": len(refs),
        "n_static_excluded": len(excluded),
        "n_attempted": len(kept),
        "out_of_scope": [e.to_dict() for e in out_of_scope_tasks()],
        "static_exclusions": [e.to_dict() for e in excluded],
        "tasks": [r.to_dict() for r in results],
    }
