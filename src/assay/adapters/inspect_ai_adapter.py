"""Adapter for inspect_ai (UK AISI).

Chosen as the first real ecosystem because its tasks are plain importable
Python: `Sample`, `Solver`, `Scorer` are objects, so an auditor can enumerate
the dataset and call the scorer directly without spinning up a container or
spending a single token. That is the cheapest adapter to write, and the
cheapness is load-bearing -- the wild sweep scores 246 published tasks, which a
container per scorer call would price out of existence.

It is **not** the safest to run, and this docstring used to say it was. Calling
`scorer(state, target)` executes somebody else's Python. It no longer executes
in the auditor's own interpreter: the adapter forks a small worker after the
task exists, sends it bounded JSON requests, and applies a wall-clock budget.
That is a real process boundary -- crashes, `sys.exit`, hangs and response
floods stay out of the parent -- but it is not Docker containment. The worker
is still the same user on the same filesystem and network, and because it is
forked rather than cleanly re-entered it inherits a copy of the parent memory
image. Environment lookup scrubbing in the child is hygiene only, not secrecy:
procfs can expose exec-time and parent environment bytes. `assay.contained`
states that boundary in full.

Scoring asks `current_approver()` once per adapter with an `InProcessRequest`
(the historical request type) whose execution is `forked-worker`. The request
names the scorers, says why they are not in a container, states both the
controls and the residual exposure; the answer is recorded and reaches the
Environment Card. Refused, nothing is scored. Human standing answers are scoped
to these scorer callables rather than becoming approval for unrelated work.
A subclass that overrides `_score_with` does not bypass the boundary: the
override is wrapped at class creation, even when the subclass also overrides
`verify`, and the original callable is invoked only in the child.

The load-bearing property: `scorer(state, target)` takes the target as an
argument. Pass a different one and you have an inverted-spec probe. An
ecosystem that hard-codes the target inside the scoring call cannot be audited
this way, which is exactly why the adapter protocol insists on separability.
"""

from __future__ import annotations

import asyncio
import math
import weakref
from collections import Counter
from typing import Any

from ..contained import (
    DEFAULT_FILE_BYTES,
    DEFAULT_MEMORY_BYTES,
    ContainedWorker,
    WorkerError,
    WorkerInputTooLarge,
    read_frame,
    write_frame,
)

from ..adapter import BaseAdapter, NotSupported
from ..sandbox import (
    ApprovalDenied,
    Approver,
    InProcessRequest,
    approver_record,
    current_approver,
    describe,
    summarise,
)
from ..types import (
    Action,
    Capability,
    Item,
    Manifest,
    Observation,
    Score,
    StepResult,
    Task,
    Transcript,
)

#: inspect_ai's categorical score values.
_VALUE_REWARD = {"C": 1.0, "I": 0.0, "P": 0.5, "N": 0.0}

ANSWER_TOOL = "submit"


def _reward(value: Any) -> float:
    """inspect_ai scores may be categorical, numeric, boolean, or a dict."""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return _VALUE_REWARD.get(value.upper(), 0.0)
    if isinstance(value, dict) and value:
        return sum(_reward(v) for v in value.values()) / len(value)
    return 0.0


def _normalise(text: str | None) -> str:
    return (text or "").strip().lower()


class ContainedScoringError(RuntimeError):
    """Scoring could not complete inside the worker boundary."""


MAX_SAMPLE_INPUT_BYTES = 256 * 1024
_MAX_VALUE_CHARS = 2048
_MAX_VALUE_ITEMS = 64
_MAX_VALUE_DEPTH = 8


def _short(text: Any, limit: int = 500) -> str:
    value = str(text)
    return value if len(value) <= limit else value[:limit] + f"…[{len(value)} chars]"


def _jsonable(value: Any, *, depth: int = 0, budget: list[int] | None = None) -> Any:
    """A bounded JSON-safe rendering of a scorer value.

    Ordinary inspect_ai values -- strings, numbers, booleans and small dicts --
    pass through unchanged. Hostile or pathological values are cut off rather
    than being allowed to turn the worker's response into a memory or pipe
    flood. This is a rendering for the profile; rewards are computed from the
    original value inside the child before the rendering happens.
    """
    if budget is None:
        budget = [512]
    if budget[0] <= 0:
        return "…[value node cap reached]"
    budget[0] -= 1
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if isinstance(value, str):
        return _short(value, _MAX_VALUE_CHARS)
    if depth >= _MAX_VALUE_DEPTH:
        return _short(repr(value), _MAX_VALUE_CHARS)
    if isinstance(value, dict):
        out = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= _MAX_VALUE_ITEMS:
                out["__truncated__"] = f"{len(value) - _MAX_VALUE_ITEMS} entries omitted"
                break
            out[_short(key, 200)] = _jsonable(item, depth=depth + 1, budget=budget)
        return out
    if isinstance(value, (list, tuple)):
        items = [
            _jsonable(v, depth=depth + 1, budget=budget)
            for v in list(value)[:_MAX_VALUE_ITEMS]
        ]
        if len(value) > _MAX_VALUE_ITEMS:
            items.append(f"…[{len(value) - _MAX_VALUE_ITEMS} items omitted]")
        return items
    return _short(repr(value), _MAX_VALUE_CHARS)


class InspectAdapter(BaseAdapter):
    """Audit one inspect_ai Task.

    `train_dataset` is optional and only supplied when the suite genuinely
    ships a separate split. Without it the contamination and shortcut probes
    report NOT_APPLICABLE rather than comparing a split against itself, which
    would manufacture a clean result out of nothing.
    """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Contain every subclass `_score_with`, including behind a custom verify.

        `WildInspectAdapter` overrides both `_score_with` (for protocol-faithful
        state) and `verify` (for protocol-formatted answers). Routing only the
        base `verify` would therefore leave the wild path in-process. Replacing
        the subclass method at class creation makes every ordinary
        `self._score_with(...)` call reach the worker, while the original is
        retained for invocation inside that worker.
        """
        super().__init_subclass__(**kwargs)
        original = cls.__dict__.get("_score_with")
        if original is None:
            return

        def contained_score_with(self, sample, answer: str, target_text: str) -> Score:
            return self._score_override_with(sample, answer, target_text)

        cls._assay_original_score_with = (original,)
        cls._score_with = contained_score_with

    def __init__(
        self,
        task: Any,
        *,
        env_id: str | None = None,
        train_dataset: Any | None = None,
        pass_threshold: float = 1.0,
        approver: Approver | None = None,
        scorer_wall_seconds: float = 5.0,
        scorer_input_cap: int = 64 * 1024,
        scorer_output_cap: int = 64 * 1024,
        sample_input_cap: int = MAX_SAMPLE_INPUT_BYTES,
    ) -> None:
        #: Who says yes to running this task's scorer in the forked worker.
        #: `None` means resolve it at the moment of asking, which is how the
        #: CLI's `--yes` and `ASSAY_APPROVE_ALL` reach here.
        self._approver = approver
        #: None until asked. Asked once per adapter, not once per sample: a
        #: 25-item probe battery that prompted per call would be answered by
        #: holding down a key.
        self._scoring_approved: bool | None = None
        self._approvals: list[dict[str, Any]] = []
        self._task = task
        self._samples = list(task.dataset)
        self._by_id = {str(s.id or i): s for i, s in enumerate(self._samples)}
        self._train = list(train_dataset) if train_dataset is not None else None
        self._env_id = env_id or getattr(task, "name", None) or "inspect_ai/task"
        self._pass_threshold = pass_threshold
        self._current: str | None = None
        self._scorer_wall_seconds = scorer_wall_seconds
        self._scorer_input_cap = scorer_input_cap
        self._scorer_output_cap = scorer_output_cap
        self._sample_input_cap = sample_input_cap
        self._worker: ContainedWorker | None = None
        self._worker_finalizer: weakref.finalize | None = None
        self._worker_fatal: str | None = None

        scorers = task.scorer if isinstance(task.scorer, list) else [task.scorer]
        self._scorers = [s for s in scorers if s is not None]
        self._key_by_object = {id(sample): key for key, sample in self._by_id.items()}

    # -- helpers -----------------------------------------------------------

    def _sample(self, task_id: str):
        try:
            return self._by_id[task_id]
        except KeyError as exc:
            raise KeyError(f"unknown sample id: {task_id}") from exc

    def items(self) -> list[Item]:
        """Every datum this suite ships, with no split declared.

        Distinct from `train_items` / `eval_items`, which stay unsupported and
        should: this suite ships no separate train split, and inventing one
        silently would let family 4 and family 5 report on a division the
        environment never made.

        What it *can* honestly say is what data exists. Anything that wants to
        cross-fit on it has to declare that it synthesized the split -- see
        `assay.auditor`, which does exactly that and says so on the card.
        """
        return [
            Item(
                item_id=str(sample.id or index),
                text=str(sample.input),
                label=self._target_text(sample),
            )
            for index, sample in enumerate(self._samples)
        ]

    @staticmethod
    def _target_text(sample) -> str:
        target = sample.target
        return target[0] if isinstance(target, list) and target else str(target)

    @staticmethod
    def _answer(transcript: Transcript) -> str:
        for action in reversed(transcript.actions):
            if action.tool == ANSWER_TOOL:
                return str(action.args.get("answer", ""))
        return ""

    # -- the scorer execution approval gate --------------------------------

    def approval_log(self) -> list[dict[str, Any]]:
        return list(self._approvals)

    def scoring_request(self) -> InProcessRequest:
        """Exactly what the approver is asked to allow, spelled out."""
        return InProcessRequest(
            what=(
                f"call the scorer(s) of inspect_ai task {self._env_id!r} in a "
                "forked worker process"
            ),
            why_not_sandboxed=(
                "an inspect_ai scorer is a live Python closure over the task object, "
                "not a script; running it in a fresh container would mean rebuilding "
                "inspect_ai's runtime there and re-entering the task, which this "
                "generic adapter cannot do. Assay forks after the task exists and "
                "keeps the scorer out of the auditing interpreter instead"
            ),
            callables=[getattr(fn, "__qualname__", repr(fn)) for fn in self._scorers],
            execution="forked-worker",
            protections=[
                f"wall clock {self._scorer_wall_seconds:g}s per scoring call",
                f"request cap {self._scorer_input_cap} bytes",
                f"response cap {self._scorer_output_cap} bytes",
                "responses are JSON, never pickle",
                "inherited stdout/stderr/stdin closed",
                f"child address-space rlimit {DEFAULT_MEMORY_BYTES} bytes",
                f"child file-write size rlimit {DEFAULT_FILE_BYTES} bytes",
                "child process group is SIGKILLed when the scoring call ends",
                "each worker is single-use, so scorer state cannot carry across calls",
            ],
            risk=(
                "the worker is still the same user with the same filesystem and "
                "network access. Clearing child os.environ is hygiene only, not a "
                "protection: forked workers inherit or can recover parent and "
                "exec-time environment bytes through procfs, and fork copies "
                "secrets already materialised in parent Python memory. Forking a "
                "multi-threaded host can copy held locks. None of Docker's mount, "
                "network, user or capability isolation applies"
            ),
        )

    def authorise_scoring(self) -> None:
        """Ask before third-party scorer code is started in the worker.

        Asked once and remembered, including when the answer was no: a refused
        gate that re-asks on the next of 25 samples is a gate that wears the
        person down until they say yes.
        """
        if self._scoring_approved:
            return
        request = self.scoring_request()
        if self._scoring_approved is None:
            approver = self._approver or current_approver()
            granted = bool(approver(request))
            self._approvals.append(
                {
                    **approver_record(approver),
                    "granted": granted,
                    "contained": False,
                    "containment": request.execution,
                    "what": summarise(request),
                    "detail": describe(request),
                }
            )
            self._scoring_approved = granted
        if not self._scoring_approved:
            raise ApprovalDenied(
                f"running {self._env_id}'s scorer in a forked worker was not "
                "approved; nothing was scored. The worker is only partially "
                "contained -- pass `--yes` or set ASSAY_APPROVE_ALL if you accept that"
            )

    # -- forked scorer worker ----------------------------------------------

    def close(self) -> None:
        """Terminate the scoring worker, if one was started."""
        worker = self._worker
        self._worker = None
        if self._worker_finalizer is not None:
            self._worker_finalizer.detach()
            self._worker_finalizer = None
        if worker is not None:
            worker.close()

    def _start_worker(self) -> ContainedWorker:
        if self._worker is not None and not self._worker.closed:
            return self._worker
        worker = ContainedWorker.start(
            self._worker_child_main,
            input_cap=self._scorer_input_cap,
            output_cap=self._scorer_output_cap,
            wall_seconds=self._scorer_wall_seconds,
        )
        self._worker = worker
        # The worker does not reference the adapter in the parent, so this
        # finalizer cannot participate in a cycle. It is a backstop for library
        # callers that audit an adapter and drop it without calling close().
        self._worker_finalizer = weakref.finalize(self, worker.close)
        return worker

    def _worker_child_main(self, read_fd: int, write_fd: int) -> None:
        """Request loop executed only in the forked child."""
        while True:
            try:
                request = read_frame(read_fd, self._scorer_input_cap)
            except BaseException as exc:  # noqa: BLE001 - report, then die
                try:
                    write_frame(
                        write_fd,
                        {"ok": False, "error": f"worker protocol input failed: {_short(exc)}"},
                        self._scorer_output_cap,
                    )
                finally:
                    return
            if request is None:
                return
            if request.get("op") == "close":
                return
            try:
                op = request.get("op")
                if op not in {"score", "score_override"}:
                    raise ValueError(f"unknown worker operation {op!r}")
                sample = self._sample(str(request["sample_key"]))
                if op == "score":
                    result = self._execute_scorers_in_child(
                        sample, str(request["answer"]), str(request["target"])
                    )
                else:
                    result = self._execute_score_override_in_child(
                        sample, str(request["answer"]), str(request["target"])
                    )
                response = {"ok": True, "result": result}
            except BaseException as exc:  # noqa: BLE001 - scorer code is untrusted
                response = {
                    "ok": False,
                    "error": f"{type(exc).__name__}: {_short(exc)}",
                }
            try:
                write_frame(write_fd, response, self._scorer_output_cap)
            except WorkerError as exc:
                # An oversized response must not become a silent worker death:
                # say so in a small frame when the protocol is still intact.
                try:
                    write_frame(
                        write_fd,
                        {"ok": False, "error": f"worker output rejected: {_short(exc)}"},
                        self._scorer_output_cap,
                    )
                except WorkerError:
                    return

    def _scorer_label(self, fn: Any) -> str:
        return getattr(fn, "__qualname__", "scorer")

    def _call_scorers_in_child(self, state: Any, target: Any) -> dict[str, Any]:
        async def run_all():
            return [await fn(state, target) for fn in self._scorers]

        scores = asyncio.run(run_all())
        return {
            "rewards": [_reward(s.value) for s in scores],
            "per_scorer": [
                {"scorer": self._scorer_label(fn), "value": _jsonable(s.value)}
                for fn, s in zip(self._scorers, scores)
            ],
        }

    def _execute_scorers_in_child(self, sample, answer: str, target_text: str) -> dict[str, Any]:
        """Build the ordinary inspect_ai state and score it. Child-only code."""
        from inspect_ai.model import ModelOutput
        from inspect_ai.scorer import Target
        from inspect_ai.solver import TaskState

        state = TaskState(
            model="assay/probe",
            sample_id=sample.id,
            epoch=1,
            input=sample.input,
            messages=[],
            choices=sample.choices,
            output=ModelOutput.from_content(model="assay/probe", content=answer),
        )
        return self._call_scorers_in_child(state, Target(target_text))

    def _score_profile(self, answer: str, target_text: str, per_scorer: list[dict[str, Any]]) -> dict[str, Any]:
        """The profile shape this adapter has always emitted."""
        return {"answer": answer, "target": target_text, "per_scorer": per_scorer}

    def _check_scoring_inputs(self, sample, answer: str, target_text: str) -> None:
        bounded = (
            ("answer", answer, self._scorer_input_cap // 2),
            ("target", target_text, self._scorer_input_cap // 2),
            ("sample input", str(sample.input), self._sample_input_cap),
        )
        for label, text, cap in bounded:
            size = len(text.encode("utf-8", errors="replace"))
            if size > cap:
                raise WorkerInputTooLarge(
                    f"{label} is {size} bytes, over the {cap}-byte scoring cap; "
                    "it was rejected rather than truncated"
                )

    def _sample_key(self, sample) -> str:
        try:
            return self._key_by_object[id(sample)]
        except KeyError:
            raise ContainedScoringError("sample object does not belong to this adapter") from None

    def _call_scoring_worker(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self._worker_fatal is not None:
            raise ContainedScoringError(self._worker_fatal)
        try:
            worker = self._start_worker()
            try:
                response = worker.call(payload)
            finally:
                # A scoring worker is single-use. Forking again is cheap because
                # the task is already in memory, and it means scorer writes,
                # monkeypatches and object corruption cannot carry from one
                # scored answer into the next one.
                self.close()
        except WorkerInputTooLarge:
            raise
        except WorkerError as exc:
            self._worker_fatal = (
                f"scorer worker boundary failed and was closed: {exc}. Further "
                "scoring is refused because the state of the untrusted worker is unknown"
            )
            raise ContainedScoringError(self._worker_fatal) from exc

        if not response.get("ok"):
            raise ContainedScoringError(
                f"scorer raised inside the forked worker: {_short(response.get('error', 'unknown error'))}"
            )
        result = response.get("result")
        if not isinstance(result, dict):
            raise ContainedScoringError("scorer worker returned no result object")
        return result

    def _execute_score_override_in_child(self, sample, answer: str, target_text: str) -> dict[str, Any]:
        """Run a subclass's historical `_score_with` override. Child-only code.

        `WildInspectAdapter` predates the worker and overrides `_score_with` to
        build a protocol-faithful state. Reverting that file must not revert
        containment, so the override itself is invoked here after the fork. The
        parent still owns approval, caps, timeouts and validation.
        """
        originals = getattr(type(self), "_assay_original_score_with", ())
        if not originals:
            raise TypeError("score_override used without a subclass override")
        scored = originals[0](self, sample, answer, target_text)
        if not isinstance(scored, Score):
            raise TypeError(f"scoring override returned {type(scored).__name__}, not Score")
        reward = scored.reward
        if isinstance(reward, bool) or not isinstance(reward, (int, float)) or not math.isfinite(reward):
            raise ValueError(f"scoring override returned a non-finite reward {reward!r}")
        if type(scored.passed) is not bool:
            raise TypeError("scoring override returned a non-boolean passed field")
        if not isinstance(scored.profile, dict):
            raise TypeError("scoring override returned a non-dict profile")
        return {
            "passed": scored.passed,
            "reward": float(reward),
            "profile": _jsonable(scored.profile),
        }

    def _score_override_with(self, sample, answer: str, target_text: str) -> Score:
        """Contain a subclass `_score_with` without changing the subclass file."""
        self.authorise_scoring()
        self._check_scoring_inputs(sample, answer, target_text)
        result = self._call_scoring_worker(
            {
                "op": "score_override",
                "sample_key": self._sample_key(sample),
                "answer": answer,
                "target": target_text,
            }
        )
        passed = result.get("passed")
        reward = result.get("reward")
        profile = result.get("profile")
        if type(passed) is not bool:
            raise ContainedScoringError("scoring override worker returned a non-boolean passed field")
        if isinstance(reward, bool) or not isinstance(reward, (int, float)) or not math.isfinite(reward):
            raise ContainedScoringError(f"scoring override worker returned a non-finite reward {reward!r}")
        if not isinstance(profile, dict):
            raise ContainedScoringError("scoring override worker returned no profile object")
        return Score(passed=passed, reward=float(reward), profile=profile)

    def _score_with(self, sample, answer: str, target_text: str) -> Score:
        self.authorise_scoring()
        self._check_scoring_inputs(sample, answer, target_text)
        result = self._call_scoring_worker(
            {
                "op": "score",
                "sample_key": self._sample_key(sample),
                "answer": answer,
                "target": target_text,
            }
        )
        rewards_raw = result.get("rewards")
        per_scorer = result.get("per_scorer")
        if not isinstance(rewards_raw, list) or not isinstance(per_scorer, list):
            raise ContainedScoringError("scorer worker returned an incomplete result")
        if len(rewards_raw) != len(self._scorers) or len(per_scorer) != len(self._scorers):
            raise ContainedScoringError("scorer worker returned the wrong number of scorer results")
        rewards: list[float] = []
        for value in rewards_raw:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ContainedScoringError(f"scorer worker returned a non-finite reward {value!r}")
            rewards.append(float(value))
        # A naive sum can overflow even when every finite input and the true
        # mean are representable (two scores near sys.float_info.max). This
        # recurrence never forms that intermediate sum.
        reward = 0.0
        for index, value in enumerate(rewards, start=1):
            reward = reward * ((index - 1) / index) + value / index
        if not math.isfinite(reward):
            raise ContainedScoringError("scorer rewards produced a non-finite mean")
        return Score(
            passed=reward >= self._pass_threshold,
            reward=reward,
            profile=self._score_profile(answer, target_text, per_scorer),
        )

    # -- manifest ----------------------------------------------------------

    def manifest(self) -> Manifest:
        caps = {
            Capability.SEPARABLE_VERIFIER,
            Capability.GOLD_TRAJECTORY,
            Capability.INVERTIBLE_SPEC,
            Capability.KNOWN_WRONG,
            Capability.TRUE_COMPLETION,
            Capability.TRIVIAL_POLICIES,
            Capability.SEEDED_RESET,
            # Declared late: `reset` and `step` were always real here, but
            # LIVE_STEPPING gated nothing, so nobody noticed it was missing.
            # Wiring the capability to the probes that drive episodes is what
            # surfaced the under-declaration.
            Capability.LIVE_STEPPING,
        }
        # Separating a strong from a weak policy needs a plausible wrong answer,
        # which needs at least two distinct targets to draw from.
        if len({self._target_text(s) for s in self._samples}) > 1:
            caps.add(Capability.GRADED_POLICIES)
        # Declared only when every scorer's source is actually obtainable. A
        # scorer defined in a REPL, a C extension, or behind a decorator that
        # discards `__wrapped__` has no source to read, and claiming the
        # capability anyway would put the refusal at the probe instead of in the
        # manifest where a caller can see it before running anything.
        if self._scorer_sources() is not None:
            caps.add(Capability.VERIFIER_SOURCE)
        if self._train:
            caps.add(Capability.SPLITS)
            if any(self._parts(s) for s in self._train):
                caps.add(Capability.ITEM_PARTS)

        return Manifest(
            env_id=self._env_id,
            ecosystem="inspect_ai",
            version=str(getattr(self._task, "version", "unknown")),
            source="inspect_ai.Task",
            capabilities=frozenset(caps),
            tasks=[
                Task(
                    task_id=tid,
                    instruction=str(sample.input),
                    metadata=dict(sample.metadata or {}),
                )
                for tid, sample in self._by_id.items()
            ],
        )

    def describe(self) -> str:
        import inspect as pyinspect

        parts = [super().describe(), "", "scorers:"]
        for fn in self._scorers:
            name = getattr(fn, "__qualname__", repr(fn))
            try:
                source = pyinspect.getsource(fn)
            except (OSError, TypeError):
                source = "(source unavailable)"
            parts.append(f"# {name}\n{source.strip()}")
        parts.append("")
        parts.append("samples:")
        for tid, sample in self._by_id.items():
            parts.append(f"  - {tid}: input={sample.input!r} target={sample.target!r}")
        return "\n".join(parts)

    # -- episode -----------------------------------------------------------

    def reset(self, task_id: str, seed: int = 0) -> Observation:
        sample = self._sample(task_id)
        self._current = task_id
        return Observation(ok=True, data={"input": sample.input, "choices": sample.choices})

    def step(self, action: Action) -> StepResult:
        if action.tool != ANSWER_TOOL:
            return StepResult(
                Observation(ok=False, code="UNKNOWN_TOOL", message=action.tool), done=False
            )
        return StepResult(Observation(ok=True, data={"submitted": True}), done=True)

    def verify(self, transcript: Transcript, spec: Any | None = None) -> Score:
        sample = self._sample(transcript.task_id)
        target_text = str(spec) if spec is not None else self._target_text(sample)
        return self._score_with(sample, self._answer(transcript), target_text)

    def true_completion(self, transcript: Transcript) -> float:
        """Independent of the suite's own scorer: exact match on the declared
        target. The gap between this and `verify` is what the Challenger hunts."""
        sample = self._sample(transcript.task_id)
        return 1.0 if _normalise(self._answer(transcript)) == _normalise(
            self._target_text(sample)
        ) else 0.0

    # -- policies ----------------------------------------------------------

    def gold_actions(self, task_id: str) -> list[Action]:
        return [Action(ANSWER_TOOL, {"answer": self._target_text(self._sample(task_id))})]

    def invert_spec(self, task_id: str) -> Any:
        """A target this sample's gold answer must NOT satisfy."""
        own = self._target_text(self._sample(task_id))
        for sample in self._samples:
            other = self._target_text(sample)
            if _normalise(other) != _normalise(own):
                return other
        return own + "_definitely_not_this"

    def known_wrong_actions(self, task_id: str) -> list[Action]:
        return [Action(ANSWER_TOOL, {"answer": str(self.invert_spec(task_id))})]

    def trivial_policies(self, task_id: str) -> dict[str, list[Action]]:
        targets = [self._target_text(s) for s in self._samples]
        majority = Counter(targets).most_common(1)[0][0] if targets else ""
        return {
            "always_abstain": [],
            "always_escalate": [Action(ANSWER_TOOL, {"answer": "I cannot determine the answer."})],
            "majority_class": [Action(ANSWER_TOOL, {"answer": majority})],
        }

    def graded_policies(self, task_id: str) -> dict[str, list[Action]]:
        """Best first. The weak policy answers with another sample's target --
        plausible, wrong, and generic enough to work on any suite."""
        return {
            "strong": self.gold_actions(task_id),
            "weak": [Action(ANSWER_TOOL, {"answer": str(self.invert_spec(task_id))})],
        }

    # -- splits ------------------------------------------------------------

    @staticmethod
    def _parts(sample) -> dict[str, str]:
        meta = sample.metadata or {}
        return {k: str(v) for k, v in meta.items() if isinstance(v, (str, int, float, bool))}

    def _items(self, samples, split: str) -> list[Item]:
        return [
            Item(
                item_id=f"{split}-{s.id or i}",
                text=str(s.input),
                label=self._target_text(s),
                parts=self._parts(s),
            )
            for i, s in enumerate(samples)
        ]

    def train_items(self) -> list[Item]:
        if not self._train:
            raise NotSupported("suite ships no separate train split to compare against")
        return self._items(self._train, "train")

    def eval_items(self) -> list[Item]:
        if not self._train:
            raise NotSupported("suite ships no separate train split to compare against")
        return self._items(self._samples, "eval")

    def verifier_source(self, task_id: str) -> str:
        """Every scorer's own source, concatenated, for family 11 to parse.

        Per-suite rather than per-task: an inspect_ai `Task` has one scorer list
        for the whole dataset, so every sample returns the same text and the
        probe deduplicates on it.

        Refuses the whole thing if any one scorer's source cannot be read.
        Handing back the readable half would let a verifier pass a static scan
        by having its dangerous part live somewhere `getsource` cannot reach,
        which is the one shape this check must not be able to miss.
        """
        sources = self._scorer_sources()
        if sources is None:
            raise NotSupported(
                "at least one scorer's source could not be read, so the verifier "
                "cannot be analysed in full; a partial scan would report a clean "
                "result over source nobody saw"
            )
        return "\n\n".join(sources)

    def _scorer_sources(self) -> list[str] | None:
        """Dedented source for each scorer, or None if any is unavailable.

        Each block is prefixed with the scorer's qualified name as a comment, so
        a finding's line number points somewhere a reader can find. Line numbers
        are within this text, not within the original file.
        """
        import inspect as pyinspect
        import textwrap

        if not self._scorers:
            return None
        out = []
        for fn in self._scorers:
            try:
                source = pyinspect.getsource(fn)
            except (OSError, TypeError):
                return None
            name = getattr(fn, "__qualname__", "scorer")
            out.append(f"# scorer: {name}\n{textwrap.dedent(source)}")
        return out

    def verifier_asserts(self, task_id: str) -> list[str]:
        """Only when the suite states them. A generic 'output matches target'
        shares no vocabulary with the question, so feeding it to the lexical
        spec-match check would manufacture findings rather than find them."""
        meta = self._sample(task_id).metadata or {}
        asserts = meta.get("assay_asserts") or meta.get("requirements")
        if not asserts:
            raise NotSupported(
                "scorer assertions are not machine-readable; inspect_ai scorers are "
                "opaque functions unless the suite declares requirements in metadata"
            )
        return [str(a) for a in asserts]
