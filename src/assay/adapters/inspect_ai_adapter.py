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
controls and the residual exposure, and carries a typed exact representation of
the effective scorer/worker configuration; the answer is recorded and reaches
the Environment Card. Refused, nothing is scored. Human standing answers are
scoped to the whole request and that typed configuration rather than becoming
approval for unrelated work or a different protection posture.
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
import os
import weakref
from collections import Counter
from typing import Any

from ..contained import (
    DEFAULT_CHILD_PATH,
    DEFAULT_FILE_BYTES,
    DEFAULT_MEMORY_BYTES,
    FD_FALLBACK_SCAN_LIMIT,
    FRAME_FORMAT,
    NICE_INCREMENT,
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
    ForkedScorerConfig,
    InProcessRequest,
    ScoringExecutionConfig,
    WorkerPostureConfig,
    WorkerProtocolConfig,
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
_MAX_VALUE_NODES = 512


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
        budget = [_MAX_VALUE_NODES]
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


def _callable_identity(fn: Any, *, label: str) -> tuple[str, str]:
    """Module/qualname identity for an executable configuration hook.

    The hook itself remains code, not a numeric setting, but the identity is
    still consent-relevant. If it cannot even be identified without lossy
    `repr()`, the adapter fails before approval rather than omitting it.
    """
    module = getattr(fn, "__module__", None)
    qualname = getattr(fn, "__qualname__", None)
    if type(module) is not str or type(qualname) is not str:
        raise ValueError(f"{label} has no exact module/qualname identity")
    return module, qualname


def _validate_scoring_knobs(
    *,
    scorer_wall_seconds: float,
    scorer_input_cap: int,
    scorer_output_cap: int,
    sample_input_cap: int,
    pass_threshold: float,
    worker_child_path: str,
) -> None:
    """Reject a scoring posture that cannot mean what approval says it means."""
    for name, value in (
        ("scorer_input_cap", scorer_input_cap),
        ("scorer_output_cap", scorer_output_cap),
        ("sample_input_cap", sample_input_cap),
    ):
        if type(value) is not int or value < 1:
            raise ValueError(f"{name} must be a positive int, got {value!r}")
    for name, value in (
        ("scorer_wall_seconds", scorer_wall_seconds),
        ("pass_threshold", pass_threshold),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be finite, got {value!r}")
    if float(scorer_wall_seconds) <= 0:
        raise ValueError(f"scorer_wall_seconds must be positive, got {scorer_wall_seconds!r}")
    if type(worker_child_path) is not str:
        raise ValueError(f"worker child PATH must be a string, got {worker_child_path!r}")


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
        self._approved_scoring_config: ForkedScorerConfig | None = None
        self._approvals: list[dict[str, Any]] = []
        self._task = task
        self._samples = list(task.dataset)
        self._by_id = {str(s.id or i): s for i, s in enumerate(self._samples)}
        self._train = list(train_dataset) if train_dataset is not None else None
        self._env_id = env_id or getattr(task, "name", None) or "inspect_ai/task"
        # Validate at construction, before approval or task use. These values
        # are part of the exact consent object; a bool masquerading as an int,
        # a zero/negative cap, or a non-finite timeout/threshold cannot be
        # represented as a meaningful protection posture and is refused here.
        initial_child_path = os.environ.get("PATH", DEFAULT_CHILD_PATH)
        _validate_scoring_knobs(
            scorer_wall_seconds=scorer_wall_seconds,
            scorer_input_cap=scorer_input_cap,
            scorer_output_cap=scorer_output_cap,
            sample_input_cap=sample_input_cap,
            pass_threshold=pass_threshold,
            worker_child_path=initial_child_path,
        )

        self._pass_threshold = float(pass_threshold)
        self._current: str | None = None
        self._scorer_wall_seconds = float(scorer_wall_seconds)
        self._scorer_input_cap = scorer_input_cap
        self._scorer_output_cap = scorer_output_cap
        self._sample_input_cap = sample_input_cap
        # Capture the exact PATH posture the worker will receive. The child
        # clears every other environment lookup; PATH is the one deliberately
        # preserved value and therefore belongs in the consent object.
        self._worker_child_path = initial_child_path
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

    def scoring_worker_config(self) -> ForkedScorerConfig:
        """The complete typed execution posture consent covers.

        This is the enumeration of the scorer/worker configuration surface:
        input visibility and byte caps, wall-clock and resource limits, the one
        deliberately preserved environment value, process/filesystem/network
        posture, output rendering bounds, scoring threshold, and fail-closed
        semantics. Fixed implementation constants are represented alongside
        constructor-supplied values because both are effective posture. Keeping
        them typed prevents prose drift and makes any future change alter the
        approval scope instead of hiding behind an unchanged sentence.
        """
        _validate_scoring_knobs(
            scorer_wall_seconds=self._scorer_wall_seconds,
            scorer_input_cap=self._scorer_input_cap,
            scorer_output_cap=self._scorer_output_cap,
            sample_input_cap=self._sample_input_cap,
            pass_threshold=self._pass_threshold,
            worker_child_path=self._worker_child_path,
        )
        answer_target_cap = self._scorer_input_cap // 2
        originals = getattr(type(self), "_assay_original_score_with", ())
        if originals:
            override_module, override_qualname = _callable_identity(
                originals[0], label="scoring override"
            )
        else:
            override_module = override_qualname = None

        protocol = getattr(self, "protocol", None)
        if protocol is None:
            protocol_type = protocol_name = protocol_render = protocol_prepare = None
            protocol_grants = None
        else:
            # WildInspectAdapter's answer protocol is a scoring-behavior
            # configuration: RAW and MULTIPLE_CHOICE must never share consent.
            # Its callables are identified exactly by module/qualname rather
            # than reduced to a display string; malformed custom objects fail
            # before approval instead of being partially represented.
            protocol_type = (type(protocol).__module__, type(protocol).__qualname__)
            protocol_name = getattr(protocol, "name", None)
            if type(protocol_name) is not str:
                raise ValueError("answer protocol has no exact string name")
            render = getattr(protocol, "render", None)
            if not callable(render):
                raise ValueError("answer protocol has no callable render hook")
            protocol_render = _callable_identity(render, label="answer protocol render")
            prepare = getattr(protocol, "prepare", None)
            if prepare is not None and not callable(prepare):
                raise ValueError("answer protocol prepare hook is neither callable nor None")
            protocol_prepare = (
                None if prepare is None else _callable_identity(prepare, label="answer protocol prepare")
            )
            grants = getattr(protocol, "grants", None)
            if grants is None:
                raise ValueError("answer protocol has no exact grants set")
            protocol_grants = tuple(sorted(grants))
            if any(type(item) is not str for item in protocol_grants):
                raise ValueError("answer protocol grants are not exact strings")

        return ForkedScorerConfig(
            execution=ScoringExecutionConfig(
                sample_input_cap=self._sample_input_cap,
                scorer_input_cap=self._scorer_input_cap,
                answer_cap=answer_target_cap,
                target_cap=answer_target_cap,
                scorer_output_cap=self._scorer_output_cap,
                pass_threshold=self._pass_threshold,
                wall_seconds=self._scorer_wall_seconds,
                memory_bytes=DEFAULT_MEMORY_BYTES,
                file_bytes=DEFAULT_FILE_BYTES,
                cpu_time_limit_seconds=None,
                open_file_limit=None,
                pids_limit=None,
                nice_increment=NICE_INCREMENT,
            ),
            protocol=WorkerProtocolConfig(
                frame_format=FRAME_FORMAT,
                pickle_transport=False,
                json_object_response_required=True,
                finite_rewards_required=True,
                reject_oversized_input=True,
                reject_oversized_output=True,
                reject_malformed_output=True,
                crash_fails_closed=True,
                worker_exit_fails_closed=True,
                hang_fails_closed_at_wall_clock=True,
                request_flood_capped=True,
                response_flood_capped=True,
                kill_on_timeout=True,
                kill_on_protocol_error=True,
                refuse_after_boundary_failure=True,
                unknown_operation_rejected=True,
                fresh_worker_per_call=True,
                subclass_overrides_contained=True,
                subclass_override_present=bool(originals),
                adapter_class_module=type(self).__module__,
                adapter_class_qualname=type(self).__qualname__,
                score_override_module=override_module,
                score_override_qualname=override_qualname,
                answer_protocol_type=protocol_type,
                answer_protocol_name=protocol_name,
                answer_protocol_render=protocol_render,
                answer_protocol_prepare=protocol_prepare,
                answer_protocol_grants=protocol_grants,
                allowed_operations=("score", "score_override"),
                profile_value_max_chars=_MAX_VALUE_CHARS,
                profile_value_max_items=_MAX_VALUE_ITEMS,
                profile_value_max_depth=_MAX_VALUE_DEPTH,
                profile_value_node_budget=_MAX_VALUE_NODES,
            ),
            posture=WorkerPostureConfig(
                forked_worker=True,
                child_session=True,
                process_group_sigkill=True,
                ordinary_subprocess_group_cleanup=True,
                new_session_escape_possible=True,
                stdio_detached=True,
                inherited_fds_closed=True,
                fd_fallback_scan_limit=FD_FALLBACK_SCAN_LIMIT,
                environment_lookup_cleared=True,
                preserved_environment_keys=("PATH",),
                child_path=self._worker_child_path,
                environment_secret_erasure=False,
                procfs_environment_exposure=True,
                fork_memory_copy=True,
                task_construction_inside_boundary=False,
                same_user=True,
                same_filesystem=True,
                same_network=True,
                user_namespace=False,
                mount_namespace=False,
                network_namespace=False,
                pid_namespace=False,
                seccomp_filter=False,
                capability_drop=False,
                cgroup_resource_controller=False,
                working_directory_isolated=False,
            ),
        )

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
                f"answer cap {self._scorer_input_cap // 2} bytes",
                f"target cap {self._scorer_input_cap // 2} bytes",
                f"sample input cap {self._sample_input_cap} bytes before scorer execution",
                f"response cap {self._scorer_output_cap} bytes",
                "responses are JSON, never pickle",
                "inherited stdout/stderr/stdin closed",
                f"child address-space rlimit {DEFAULT_MEMORY_BYTES} bytes",
                f"child file-write size rlimit {DEFAULT_FILE_BYTES} bytes",
                "child process group is SIGKILLed when the scoring call ends",
                "each worker is single-use, so scorer state cannot carry across calls",
            ],
            configuration=self.scoring_worker_config(),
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
            if self.scoring_worker_config() != self._approved_scoring_config:
                raise ApprovalDenied(
                    "the scorer worker configuration changed after approval; "
                    "the changed posture was not executed"
                )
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
            self._approved_scoring_config = request.configuration if granted else None
        if not self._scoring_approved:
            raise ApprovalDenied(
                f"running {self._env_id}'s scorer in a forked worker was not "
                "approved; nothing was scored. The worker is only partially "
                "contained -- pass `--yes` or set ASSAY_APPROVE_ALL if you accept that"
            )

    def _require_approved_scoring_posture(self) -> None:
        """Approve, then prove the posture being executed is the posture approved.

        Python privacy is a convention, so a caller can technically mutate the
        cap attributes after answering the prompt. That mutation must not make
        consent travel through time: every scoring call re-reads the effective
        typed configuration and refuses if it differs from the approved object.
        """
        self.authorise_scoring()
        current = self.scoring_worker_config()
        if current != self._approved_scoring_config:
            raise ApprovalDenied(
                "the scorer worker configuration changed after approval; "
                "the changed posture was not executed"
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
            memory_bytes=DEFAULT_MEMORY_BYTES,
            file_bytes=DEFAULT_FILE_BYTES,
            child_path=self._worker_child_path,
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
        self._require_approved_scoring_posture()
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
        self._require_approved_scoring_posture()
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
