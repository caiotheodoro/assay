"""Execution sandbox for untrusted environment code.

Assay's whole job is to run third-party environments -- gold solutions, verifier
scripts, adversarial policies -- written by people who are not us. That is a
consequential action, and it gets two things: containment, and a human.

Containment is Docker with the network off, the root filesystem read-only, and
caps on cpu, memory, pids, and wall clock. Note what that costs: an environment
whose setup pulls dependencies at run time will fail here. That is the correct
outcome, not a bug to work around -- an environment that needs the network to
score a trajectory cannot be audited reproducibly.

The human is an approval gate that fails closed, and there are exactly three
approvers.

`DenyAll` is what a bare `DockerSandbox()` gets. It refuses everything, so a
sandbox somebody forgot to configure executes nothing.

`PromptApprover` is what every shipped path resolves to. It prints the image,
the command, every mount, the network state and every resource cap *before* it
asks, because an approval given without seeing the request is not an approval.
With no terminal to ask at it refuses and says how to grant a standing approval
instead; it never approves on an absent human's behalf.

`AutoApprove` is that standing approval, and it has to be asked for out loud --
`assay audit --yes`, or `ASSAY_APPROVE_ALL=<reason>` in the environment for CI
and batch scripts. It carries a reason, and the reason reaches the Environment
Card, so a reader can see the audit ran unattended and on whose say-so.

`current_approver()` is where the three meet and the only place that decides.
Nothing else in this package hard-codes a standing approval of its own. That
sentence used to be false: `_harbor_corpus.py` built every Harbor environment
with `AutoApprove("assay corpus run")`, so the shipped `assay audit
harbor/...` path executed containers under an approval nobody granted at run
time, while the docs advertised a deny-by-default gate.

One thing gets approved here that Docker cannot fully contain. `InProcessRequest`
covers third-party Python scoring code which is an ordinary closure and cannot
be handed to a container without rebuilding the ecosystem's runtime inside the
image. The inspect_ai adapter now runs those closures in a forked worker rather
than in the auditor's interpreter, with JSON byte caps and a wall clock, but the
worker is still the same user on the same filesystem and network. That residual
hole goes through the same gate and is named on the card rather than going
unmentioned. Keyboard consent is scoped to a type-preserving canonical form of
the effective worker configuration as well as the prose shown; a value that
cannot be represented exactly refuses closed instead of disappearing from the
scope.

What a wall-clock timeout means here, exactly. A timeout used to be only a
timeout-shaped result: `subprocess.run` killed the `docker` *client* on the
host, and the client dying does nothing to the container, which the daemon
keeps running -- so `timed_out=True` was returned while the untrusted work
continued. That sentence is now false, and the replacement semantics are
deliberately precise rather than strong-sounding. For a one-shot `run()`, the
container is the termination unit: it carries a unique name, and on timeout
`docker rm -f` is issued *synchronously, before the result is returned* -- the
daemon SIGKILLs every process in the container and removes it. For a command
inside a `SandboxSession`, the container must survive (it is shared across
episodes), so instead a sweep inside the container SIGKILLs every process but
pid 1, again synchronously before the result is returned. Both are best-effort
in exactly one way: the kill is *issued* before return, and no userspace
program can promise more -- a process in uninterruptible kernel sleep dies
when the kernel lets it, and a wedged daemon answers nothing. When the cleanup
call itself fails, the result's stderr says so, because a timeout whose
cleanup failed is not the same event as one whose cleanup succeeded. What is
never returned is silent success: a timed-out result is `timed_out=True`,
exit 124, `ok` False, on every path.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Callable, ClassVar, Protocol, TextIO


class SandboxUnavailable(RuntimeError):
    """Docker is not installed or not running."""


class ApprovalDenied(RuntimeError):
    """The approver refused. Nothing was executed."""


#: Environment variable carrying a standing, unattended approval. The value is
#: the reason, because an approval nobody can account for later is the same as
#: no approval. A bare `1` is accepted and recorded as exactly what it is:
#: somebody set a flag and walked away.
APPROVE_ALL_ENV = "ASSAY_APPROVE_ALL"

_FALSEY = {"", "0", "false", "no", "off"}
_BARE_TRUE = {"1", "true", "yes", "on"}


# --------------------------------------------------------------------------
# Policy and requests
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Mount:
    source: Path
    target: str
    read_only: bool = True


@dataclass(frozen=True)
class SandboxPolicy:
    image: str
    network: bool = False
    cpus: float = 1.0
    memory: str = "512m"
    pids: int = 128
    wall_seconds: int = 120
    read_only_root: bool = True
    #: Writable scratch, so a read-only root does not break ordinary work.
    tmpfs: str = "/tmp"


@dataclass(frozen=True)
class ExecRequest:
    policy: SandboxPolicy
    command: list[str]
    mounts: list[Mount] = field(default_factory=list)
    workdir: str = "/work"


class ApprovalScopeError(TypeError):
    """A request contains a value that cannot be represented exactly.

    Standing approval is consent to a precise execution posture. If that
    posture cannot be canonicalised without loss, the safe answer is refusal,
    not a broader key made by stringifying or omitting the awkward value.
    """


@dataclass(frozen=True)
class ScoringExecutionConfig:
    """Typed scorer/worker limits whose values change scoring exposure.

    These are numeric or boolean execution controls, not prose. They are kept
    separate from the human-readable `protections` list so consent is scoped by
    the exact values rather than by whether two sentences happen to match.
    """

    sample_input_cap: int
    scorer_input_cap: int
    answer_cap: int
    target_cap: int
    scorer_output_cap: int
    pass_threshold: float
    wall_seconds: float
    memory_bytes: int | None
    file_bytes: int
    cpu_time_limit_seconds: int | None
    open_file_limit: int | None
    pids_limit: int | None
    nice_increment: int


@dataclass(frozen=True)
class WorkerProtocolConfig:
    """Typed transport, rendering and failure semantics of a forked worker."""

    frame_format: str
    pickle_transport: bool
    json_object_response_required: bool
    finite_rewards_required: bool
    reject_oversized_input: bool
    reject_oversized_output: bool
    reject_malformed_output: bool
    crash_fails_closed: bool
    worker_exit_fails_closed: bool
    hang_fails_closed_at_wall_clock: bool
    request_flood_capped: bool
    response_flood_capped: bool
    kill_on_timeout: bool
    kill_on_protocol_error: bool
    refuse_after_boundary_failure: bool
    unknown_operation_rejected: bool
    fresh_worker_per_call: bool
    subclass_overrides_contained: bool
    subclass_override_present: bool
    adapter_class_module: str
    adapter_class_qualname: str
    score_override_module: str | None
    score_override_qualname: str | None
    answer_protocol_type: tuple[str, str] | None
    answer_protocol_name: str | None
    answer_protocol_render: tuple[str, str] | None
    answer_protocol_prepare: tuple[str, str] | None
    answer_protocol_grants: tuple[str, ...] | None
    allowed_operations: tuple[str, ...]
    profile_value_max_chars: int
    profile_value_max_items: int
    profile_value_max_depth: int
    profile_value_node_budget: int


@dataclass(frozen=True)
class WorkerPostureConfig:
    """Typed process/environment/filesystem posture of a forked worker.

    `True` is not always a protection here: several fields explicitly record
    residual exposure. The point is that the posture is exact and in scope.
    """

    forked_worker: bool
    child_session: bool
    process_group_sigkill: bool
    ordinary_subprocess_group_cleanup: bool
    new_session_escape_possible: bool
    stdio_detached: bool
    inherited_fds_closed: bool
    fd_fallback_scan_limit: int
    environment_lookup_cleared: bool
    preserved_environment_keys: tuple[str, ...]
    child_path: str
    environment_secret_erasure: bool
    procfs_environment_exposure: bool
    fork_memory_copy: bool
    task_construction_inside_boundary: bool
    same_user: bool
    same_filesystem: bool
    same_network: bool
    user_namespace: bool
    mount_namespace: bool
    network_namespace: bool
    pid_namespace: bool
    seccomp_filter: bool
    capability_drop: bool
    cgroup_resource_controller: bool
    working_directory_isolated: bool


@dataclass(frozen=True)
class ForkedScorerConfig:
    """The complete typed configuration consent covers for scorer execution."""

    execution: ScoringExecutionConfig
    protocol: WorkerProtocolConfig
    posture: WorkerPostureConfig


def canonical_shape(value: Any, *, path: str = "value") -> Any:
    """A hashable, type-preserving, lossless shape for approval scoping.

    Only values with an exact representation are accepted. In particular an
    arbitrary object is never reduced to `str()` or `repr()`: either its type
    is one of the exact shapes below, or approval scope construction fails.
    Floats are encoded with `.hex()` because decimal formatting can lose the
    distinction between adjacent values, and non-finite floats are refused
    rather than being given a pretend canonical identity.
    """
    if value is None:
        return ("none",)
    if type(value) is bool:
        return ("bool", value)
    if type(value) is int:
        return ("int", value)
    if type(value) is float:
        if not math.isfinite(value):
            raise ApprovalScopeError(f"{path} is a non-finite float and has no exact approval shape")
        return ("float", value.hex())
    if type(value) is str:
        return ("str", value)
    if isinstance(value, Path):
        return ("path", type(value).__module__, type(value).__qualname__, str(value))
    if is_dataclass(value) and not isinstance(value, type):
        return (
            "dataclass",
            type(value).__module__,
            type(value).__qualname__,
            tuple(
                (item.name, canonical_shape(getattr(value, item.name), path=f"{path}.{item.name}"))
                for item in fields(value)
            ),
        )
    if type(value) is tuple:
        return ("tuple", tuple(canonical_shape(v, path=f"{path}[{i}]") for i, v in enumerate(value)))
    if type(value) is list:
        return ("list", tuple(canonical_shape(v, path=f"{path}[{i}]") for i, v in enumerate(value)))
    if type(value) is dict:
        entries = [
            (canonical_shape(k, path=f"{path}.key"), canonical_shape(v, path=f"{path}[{k!r}]"))
            for k, v in value.items()
        ]
        return ("dict", tuple(sorted(entries, key=repr)))
    raise ApprovalScopeError(
        f"{path} has type {type(value).__module__}.{type(value).__qualname__}, "
        "which cannot be represented exactly in an approval scope"
    )


def _exact_literal(value: Any) -> str:
    """Operator-readable exact literal for the primitive config values."""
    if type(value) is float:
        return f"{value!r} ({value.hex()})"
    if type(value) is tuple:
        return "(" + ", ".join(_exact_literal(v) for v in value) + ("," if len(value) == 1 else "") + ")"
    return repr(value)


def exact_config_lines(config: Any, *, prefix: str = "") -> list[str]:
    """Flatten a typed dataclass configuration into exact operator-visible fields."""
    if not (is_dataclass(config) and not isinstance(config, type)):
        raise ApprovalScopeError("the effective configuration is not a typed dataclass")
    lines: list[str] = []
    if not prefix:
        lines.append(
            "  exact-config type = "
            f"{type(config).__module__}.{type(config).__qualname__}"
        )
    for item in fields(config):
        value = getattr(config, item.name)
        name = f"{prefix}{item.name}"
        if is_dataclass(value) and not isinstance(value, type):
            lines.append(
                f"  exact-config {name}.type = "
                f"{type(value).__module__}.{type(value).__qualname__}"
            )
            lines.extend(exact_config_lines(value, prefix=f"{name}."))
        else:
            # Validate before display. A value that cannot enter the scope also
            # cannot be honestly shown as part of the scope.
            canonical_shape(value, path=name)
            lines.append(f"  exact-config {name} = {_exact_literal(value)}")
    return lines


@dataclass(frozen=True)
class InProcessRequest:
    """Third-party Python that Docker is not containing.

    The historical name is retained for API compatibility, but `execution`
    distinguishes the two meanings this type has had. `in-process` means exactly
    what the name says. `forked-worker` means the callable runs in a separate
    forked process behind a capped JSON protocol, still without a mount or
    network namespace. Neither is Docker containment, and neither may be
    recorded as though it were.
    """

    #: What is about to run, in one line.
    what: str
    #: Why it is not in a container, in a sentence a reader can argue with.
    why_not_sandboxed: str
    #: The specific third-party callables about to be invoked.
    callables: list[str] = field(default_factory=list)
    #: `in-process` or `forked-worker`.
    execution: str = "in-process"
    #: Controls that genuinely exist, stated separately from those that do not.
    #: This prose is still shown and still scoped, but it is not the canonical
    #: machine representation of numeric or boolean execution posture.
    protections: list[str] = field(default_factory=list)
    #: What saying yes exposes.
    risk: str = (
        "this code runs with the auditor's filesystem, environment variables and "
        "network access; none of the Docker containment applies to it"
    )

    #: The exact typed effective configuration, when the execution mechanism
    #: has one. It is canonicalised field-by-field into the approval scope and
    #: displayed to the operator. Unsupported values make scope construction
    #: fail closed rather than being stringified or omitted.
    configuration: object | None = None


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


def describe(request: "ExecRequest | InProcessRequest") -> list[str]:
    """Everything an approver has to see before it can honestly answer.

    One function, so the terminal prompt, the Environment Card and the exported
    trajectory cannot describe the same request differently.
    """
    if isinstance(request, InProcessRequest):
        if request.execution == "forked-worker":
            heading = "  PARTIAL      forked worker process; process isolation only, not a container"
        else:
            heading = "  UNCONTAINED  this runs inside the Assay process, not in a container"
        lines = [
            heading,
            f"  what         {request.what}",
            f"  why          {request.why_not_sandboxed}",
            f"  risk         {request.risk}",
        ]
        if request.protections:
            lines.append(f"  limits       {'; '.join(request.protections)}")
        if request.configuration is not None:
            lines.extend(exact_config_lines(request.configuration))
        if request.callables:
            lines.append(f"  code         {', '.join(request.callables)}")
        return lines

    p = request.policy
    lines = [
        f"  image        {p.image}",
        f"  command      {' '.join(request.command)}",
        f"  workdir      {request.workdir}",
        f"  network      {'ON (bridge)' if p.network else 'off (--network none)'}",
        "  capabilities all dropped (--cap-drop ALL, --security-opt no-new-privileges)",
        f"  limits       cpus={p.cpus} memory={p.memory} pids={p.pids} "
        f"wall={p.wall_seconds}s read_only_root={p.read_only_root} tmpfs={p.tmpfs}",
    ]
    if request.mounts:
        lines += [
            f"  mount        {m.source} -> {m.target} ({'ro' if m.read_only else 'rw'})"
            for m in request.mounts
        ]
    else:
        lines.append("  mount        none")
    return lines


def summarise(request: "ExecRequest | InProcessRequest") -> str:
    """One line for a table cell."""
    if isinstance(request, InProcessRequest):
        return request.what
    return (
        f"`{' '.join(request.command)}` in `{request.policy.image}`, network "
        f"{'ON' if request.policy.network else 'off'}"
    )


# --------------------------------------------------------------------------
# Approval
# --------------------------------------------------------------------------


class Approver(Protocol):
    def __call__(self, request: "ExecRequest | InProcessRequest") -> bool: ...


def approval_scope(request: "ExecRequest | InProcessRequest") -> tuple[Any, ...]:
    """The unit a human's standing `a` answer covers.

    An answer to run one Alpine command is not consent to run a different
    command, and an answer to score one inspect_ai task is not consent to score
    every task the corpus knows. The explicit unattended approvals (`--yes` and
    `ASSAY_APPROVE_ALL`) remain process-wide because their names say that is
    what the operator granted; a keyboard answer does not silently acquire the
    same breadth.
    """
    if isinstance(request, InProcessRequest):
        # Every field on the request is consent-relevant here: the scorer/task
        # identity and callable set are not separable from the wall clock, byte
        # caps, input-visibility limits, cleanup posture, scoring threshold,
        # failure semantics, or the residual risk the operator was shown. The
        # shape is derived from the dataclass rather than a hand-written field
        # list, and typed nested configurations are canonicalised recursively.
        # A value without an exact representation raises instead of silently
        # widening consent.
        shape = []
        for item in fields(InProcessRequest):
            value = getattr(request, item.name)
            shape.append((item.name, canonical_shape(value, path=f"InProcessRequest.{item.name}")))
        return ("python", tuple(shape))
    p = request.policy
    # Likewise, take the policy shape from the dataclass itself rather than
    # remembering a hand-written list of security-relevant fields. `tmpfs` is
    # a filesystem posture, and omitting it (or any future policy field) would
    # make approval broader than the request the human actually saw. Type tags
    # keep, for example, boolean true distinct from integer one.
    policy_shape = tuple(
        (item.name, canonical_shape(getattr(p, item.name), path=f"SandboxPolicy.{item.name}"))
        for item in fields(SandboxPolicy)
    )
    return (
        "docker",
        policy_shape,
        canonical_shape(request.command, path="ExecRequest.command"),
        canonical_shape(request.workdir, path="ExecRequest.workdir"),
        tuple(
            (
                canonical_shape(m.source, path="Mount.source"),
                canonical_shape(m.target, path="Mount.target"),
                canonical_shape(m.read_only, path="Mount.read_only"),
            )
            for m in request.mounts
        ),
    )


@dataclass(frozen=True)
class DenyAll:
    """What a `DockerSandbox()` with no approver gets. Refuses everything.

    This is not the approver the shipped CLI resolves to -- `current_approver()`
    is -- and saying otherwise was the bug this file used to have. It is the
    floor underneath every caller who forgot to pass one.
    """

    label: ClassVar[str] = "DenyAll"
    interactive: ClassVar[bool] = False
    reason: ClassVar[str] = "no approver was configured, so nothing was allowed to run"

    def __call__(self, request: "ExecRequest | InProcessRequest") -> bool:
        return False


@dataclass(frozen=True)
class AutoApprove:
    """Explicit standing approval, for CI, batch scripts and tests.

    Carrying a reason is not decoration: an approval nobody can account for
    later is the same as no approval. The reason is carried through to the
    Environment Card, where it is what tells a reader the audit ran unattended.
    """

    reason: str

    interactive: ClassVar[bool] = False

    @property
    def label(self) -> str:
        return f"AutoApprove({self.reason!r})"

    def __call__(self, request: "ExecRequest | InProcessRequest") -> bool:
        return True


#: Printed instead of a prompt when there is nobody to prompt. It names both
#: escapes, because a gate that blocks without saying how to proceed gets
#: routed around rather than answered.
NO_TERMINAL = (
    "refused: there is no terminal here to ask at, and Assay does not approve on "
    "an absent human's behalf. To run unattended, say so explicitly -- `assay "
    f'audit --yes`, or {APPROVE_ALL_ENV}="<reason>" in the environment for CI and '
    "batch scripts. Either one is recorded on the Environment Card as an "
    "unattended run."
)


@dataclass
class PromptApprover:
    """Show the request in full, then ask a human.

    Three answers: `y` for this one request, `n` (the default, and what an
    empty line means) to refuse, `a` to grant a standing approval for matching
    requests for the rest of this process. `a` exists because one audit starts
    a dozen equivalent containers and a gate that asks twelve times gets
    answered by holding down the y key, which is not consent either. It is
    scoped rather than process-wide: seeing one command is not consent to a
    different one.

    The standing answer lives on the instance, so it lasts exactly as long as
    the process that was asked and never leaks into another run.

    This class existed once before and was deleted in slice 22e as dead code --
    correctly, at the time: it was never constructed and never wired to a flag.
    It is back, and it is now what `current_approver()` returns by default.
    """

    stream: TextIO | None = None
    #: Injected by tests. Real runs read from the terminal.
    reader: Callable[[str], str] | None = None
    #: Scopes accepted with `a`. A standing keyboard answer is deliberately not
    #: process-wide: it covers the same containment posture, command/scorer set,
    #: and mounts only. The process-wide escape remains the explicit `--yes` /
    #: ASSAY_APPROVE_ALL route.
    standing_scopes: set[tuple[Any, ...]] = field(default_factory=set)

    @property
    def standing(self) -> bool:
        return bool(self.standing_scopes)

    label: ClassVar[str] = "PromptApprover"
    interactive: ClassVar[bool] = True
    reason: ClassVar[str] = "a human was shown the request and answered at the time"

    def can_ask(self) -> bool:
        """Whether there is anybody to ask. Checked before anything is built."""
        if self.reader is not None:
            return True
        try:
            return bool(sys.stdin is not None and sys.stdin.isatty())
        except (AttributeError, OSError, ValueError):
            return False

    def __call__(self, request: "ExecRequest | InProcessRequest") -> bool:
        out = self.stream or sys.stderr
        try:
            scope = approval_scope(request)
            detail = describe(request)
        except ApprovalScopeError as exc:
            print("", file=out)
            print("assay refused untrusted third-party code without asking:", file=out)
            print(f"  exact approval scope unavailable: {exc}", file=out, flush=True)
            return False
        if scope in self.standing_scopes:
            return True
        print("", file=out)
        print("assay is about to run untrusted third-party code:", file=out)
        for line in detail:
            print(line, file=out)
        if not self.can_ask():
            print(f"  {NO_TERMINAL}", file=out, flush=True)
            return False
        # The question goes to the same stream as the description, flushed,
        # rather than riding along as `input()`'s prompt argument. `input()`
        # writes its prompt to stdout, so a caller that had redirected stdout
        # got a process that sat waiting on an answer to a question it had
        # never displayed -- a gate that hangs silently is worse than one that
        # refuses loudly.
        question = "  run it? [y]es / [N]o / yes to [a]ll matching this scope: "
        print(question, file=out, end="", flush=True)
        try:
            raw = self.reader(question) if self.reader is not None else input()
            answer = raw.strip().lower()
        except (EOFError, KeyboardInterrupt, OSError):
            print("\n  refused: no answer given, so nothing ran", file=out, flush=True)
            return False
        print("", file=out, flush=True)
        if answer in {"a", "all"}:
            self.standing_scopes.add(scope)
            return True
        return answer in {"y", "yes"}


def approver_record(approver: Approver) -> dict[str, Any]:
    """How an approver describes itself on a card or in a trajectory."""
    return {
        "approver": str(getattr(approver, "label", type(approver).__name__)),
        "interactive": bool(getattr(approver, "interactive", False)),
        "reason": str(getattr(approver, "reason", "")),
    }


_PROCESS_APPROVER: Approver | None = None
_PROMPT: PromptApprover | None = None


def set_approver(approver: Approver | None) -> None:
    """Fix the approver for this process; `None` restores normal resolution.

    The CLI calls this for `--yes`. Tests call it to grant themselves the
    standing approval CI has, and to take it away again when what they are
    testing *is* the gate.
    """
    global _PROCESS_APPROVER, _PROMPT
    _PROCESS_APPROVER = approver
    _PROMPT = None


def approver_from_environment() -> AutoApprove | None:
    """The standing approval a CI job or a batch script leaves in the env."""
    raw = os.environ.get(APPROVE_ALL_ENV, "").strip()
    if raw.lower() in _FALSEY:
        return None
    said = (
        "no reason given" if raw.lower() in _BARE_TRUE else raw
    )
    return AutoApprove(f"unattended, {APPROVE_ALL_ENV} in the environment: {said}")


def current_approver() -> Approver:
    """The approver every shipped path goes through.

    Resolution order, with no fourth branch: whatever `set_approver` was told
    (which is how `--yes` arrives), then a standing approval in the
    environment, then a human at a terminal. With none of those,
    `PromptApprover` finds nobody to ask and refuses.

    The prompt approver is cached so that one `a` answer covers the matching
    requests made by a whole audit rather than the first container only.
    """
    global _PROMPT
    if _PROCESS_APPROVER is not None:
        return _PROCESS_APPROVER
    from_env = approver_from_environment()
    if from_env is not None:
        return from_env
    if _PROMPT is None:
        _PROMPT = PromptApprover()
    return _PROMPT


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------


def docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        return (
            subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                capture_output=True,
                timeout=10,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError):
        return False


class DockerSandbox:
    def __init__(self, approver: Approver | None = None) -> None:
        self.approver: Approver = approver or DenyAll()
        self.approvals: list[ExecRequest] = []
        #: Every decision, granted or refused, in the order they were made.
        #: `approvals` holds only what was allowed to run; a card that showed
        #: only those would be a record of the gate opening and never of it
        #: holding, which is the half worth reading.
        self.decisions: list[dict[str, Any]] = []

    def decide(self, request: "ExecRequest | InProcessRequest") -> bool:
        """Put one request to the approver and write down what came back."""
        granted = bool(self.approver(request))
        self.decisions.append(
            {
                **approver_record(self.approver),
                "granted": granted,
                "contained": isinstance(request, ExecRequest),
                "containment": (
                    "docker" if isinstance(request, ExecRequest) else request.execution
                ),
                "what": summarise(request),
                "detail": describe(request),
            }
        )
        return granted

    def _argv(self, request: ExecRequest) -> list[str]:
        p = request.policy
        argv = [
            "docker", "run", "--rm",
            "--network", "bridge" if p.network else "none",
            "--cpus", str(p.cpus),
            "--memory", p.memory,
            "--pids-limit", str(p.pids),
            "--workdir", request.workdir,
            # Drop every capability; nothing here needs one.
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
        ]
        if p.read_only_root:
            argv += ["--read-only", "--tmpfs", f"{p.tmpfs}:rw,exec,size=64m"]
        for mount in request.mounts:
            mode = "ro" if mount.read_only else "rw"
            argv += ["-v", f"{mount.source.resolve()}:{mount.target}:{mode}"]
        argv += [p.image, *request.command]
        return argv

    #: Bound on the cleanup calls themselves. `docker rm -f` is SIGKILL, not
    #: SIGTERM -- there is no grace period to wait out, so if it has not
    #: returned in this long the daemon is wedged, and waiting longer converts
    #: a leaked container into a hung audit. This is what "best-effort
    #: synchronous" means here: the cleanup is issued and waited on before the
    #: timeout result is returned, but it is not waited on forever, because no
    #: userspace program can force the daemon to answer.
    CLEANUP_TIMEOUT = 15

    def _force_remove(self, name_or_id: str) -> str | None:
        """Best-effort synchronous `docker rm -f`. Returns None on success,
        or a one-line description of the failure for the result's stderr --
        never raises, because a cleanup failure must not convert a returned
        timeout into an exception the caller never expected."""
        try:
            proc = subprocess.run(
                ["docker", "rm", "-f", "-v", name_or_id],
                capture_output=True,
                text=True,
                timeout=self.CLEANUP_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"container removal did not complete ({type(exc).__name__})"
        if proc.returncode != 0:
            return f"container removal failed: {proc.stderr.strip()[:200]}"
        return None

    def run(self, request: ExecRequest) -> SandboxResult:
        if not docker_available():
            raise SandboxUnavailable("docker is not installed or the daemon is not running")
        if not self.decide(request):
            raise ApprovalDenied(
                f"execution of {' '.join(request.command)!r} in {request.policy.image} "
                "was not approved; nothing ran"
            )
        self.approvals.append(request)
        argv = list(self._argv(request))
        # A unique name, because there is no other handle. `docker run` in the
        # foreground prints no container id, and the id is exactly what a
        # timeout cleanup needs. The labels make the worst case recoverable:
        # if both the timeout cleanup and `--rm` fail, the container is still
        # labelled with the creating pid and `assay reap` can find it once
        # this process is gone.
        name = f"assay-run-{uuid.uuid4().hex[:16]}"
        argv[2:2] = [
            "--name", name,
            "--label", "assay-session=run",
            "--label", f"assay-pid={os.getpid()}",
        ]
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=request.policy.wall_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            # `subprocess.run` has already SIGKILLed the docker *client* on the
            # host. That kills nothing inside the container: the daemon owns
            # the workload, the client was only attached to it, and `--rm`
            # removes a container when it *exits*, not when the client goes
            # away. Returning here is the bug this branch exists to close --
            # a timeout-shaped result while the untrusted work ran on. The
            # container is the termination unit, so it is removed, and the
            # removal is waited on before the result is returned. Best-effort,
            # synchronously: see CLEANUP_TIMEOUT.
            cleanup_failure = self._force_remove(name)
            stderr = "wall-clock limit exceeded"
            if cleanup_failure is not None:
                stderr += f"; {cleanup_failure} -- the container may still be running"
            return SandboxResult(
                exit_code=124,
                stdout=(exc.stdout or b"").decode(errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or ""),
                stderr=stderr,
                timed_out=True,
            )
        return SandboxResult(proc.returncode, proc.stdout, proc.stderr)


# --------------------------------------------------------------------------
# Persistent sessions
# --------------------------------------------------------------------------


class SandboxSession:
    """A container held open across many commands.

    Starting a container costs about four seconds on Docker Desktop. A full
    probe battery replays a dozen policies, so paying that per command puts the
    audit into the minutes and makes the reproduction guide a worse promise.
    `docker exec` into a container that is already running costs roughly a
    fifth of a second.

    Isolation is unchanged -- same network, capability, filesystem, and
    resource policy, applied once at creation. What is traded is isolation
    *between episodes inside one session*: they share a filesystem namespace,
    separated by directory rather than by container. Each episode gets its own
    subdirectory under the session root and runs with that as its working
    directory. For policies Assay itself constructs this is safe; a session is
    never shared across two different environments under audit.
    """

    def __init__(
        self,
        sandbox: "DockerSandbox",
        policy: SandboxPolicy,
        mounts: list[Mount],
        *,
        label: str = "assay",
    ) -> None:
        self.sandbox = sandbox
        self.policy = policy
        self.mounts = mounts
        self.label = label
        self.container_id: str | None = None
        self.exec_count = 0

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> "SandboxSession":
        if not docker_available():
            raise SandboxUnavailable("docker is not installed or the daemon is not running")
        request = ExecRequest(
            policy=self.policy,
            command=["sh", "-c", "while :; do sleep 3600; done"],
            mounts=self.mounts,
        )
        if not self.sandbox.decide(request):
            raise ApprovalDenied(
                f"opening a sandbox session in {self.policy.image} was not approved; "
                "nothing ran"
            )
        self.sandbox.approvals.append(request)

        argv = self.sandbox._argv(request)
        # `--rm` cannot be combined with detached reuse; drop it and remove
        # explicitly in stop(), so a crash never leaves a container behind
        # silently -- it leaves one named for this label.
        argv = [a for a in argv if a != "--rm"]
        argv.insert(2, "-d")
        argv.insert(3, "--label")
        argv.insert(4, f"assay-session={self.label}")
        # The creating pid, so a later reap can tell a live session from a
        # container left behind by a process that is gone.
        argv.insert(5, "--label")
        argv.insert(6, f"assay-pid={os.getpid()}")
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise SandboxUnavailable(f"could not start session container: {proc.stderr.strip()}")
        self.container_id = proc.stdout.strip()
        return self

    #: `docker rm -f` is SIGKILL, not SIGTERM -- there is no grace period to
    #: wait out. If it has not returned in this long the daemon is wedged, and
    #: waiting longer converts a leaked container into a hung test run.
    STOP_TIMEOUT = 15

    def stop(self) -> None:
        """Remove the container. Never raises, never blocks teardown.

        This used to be a 60-second `subprocess.run(..., capture_output=True)`
        with `TimeoutExpired` uncaught, which on a slow daemon meant a full
        minute of total silence and then an exception raised out of a fixture
        finaliser -- a test suite that finished its last test and never printed
        a summary line. Teardown that can hang is worse than teardown that can
        fail, because the failure at least says something.

        `container_id` is cleared *before* the call on purpose. If removal
        fails the container survives, still carrying its `assay-session` and
        `assay-pid` labels, so `assay reap` can find it. A leak that is
        labelled is recoverable; a leak this object still believes it owns is
        not.
        """
        cid, self.container_id = self.container_id, None
        if not cid:
            return
        try:
            subprocess.run(
                ["docker", "rm", "-f", "-v", cid],
                capture_output=True,
                timeout=self.STOP_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError):
            # Deliberately swallowed. The container is now a labelled orphan
            # and `assay reap` is exactly the tool for it.
            pass

    def __enter__(self) -> "SandboxSession":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    # -- execution ---------------------------------------------------------

    #: Shell sweep run inside the container when an exec hits the wall clock.
    #: SIGKILLs every process but pid 1 (the session keeper, whose death would
    #: end the container) and the sweeping shell itself, twice, because a
    #: process forked during the first pass is not in the first pass's list.
    #: Builtins only -- glob expansion, `${x#/proc/}`, `[`, `kill` -- so the
    #: sweep spawns no subprocesses of its own for a straggler to hide behind.
    #:
    #: What this does and does not promise. It is synchronous: the sweep is
    #: issued and waited on before the timeout result is returned. It is
    #: best-effort: a process forking faster than two passes, or stuck in
    #: uninterruptible kernel sleep, can outlive it, and no userspace program
    #: can promise otherwise. What bounds that residue is the container
    #: itself -- the caps applied at creation still hold, the network is still
    #: off, and stop() removes the container and everything in it. Commands
    #: are executed strictly in sequence in every shipped use of this class;
    #: a caller running concurrent execs in one session would see the sweep
    #: kill the other's work, which is one more reason not to.
    KILL_SWEEP = (
        "for pass in 1 2; do "
        "for proc in /proc/[0-9]*; do "
        "pid=${proc#/proc/}; "
        '[ "$pid" = 1 ] && continue; '
        '[ "$pid" = "$$" ] && continue; '
        'kill -KILL "$pid" 2>/dev/null; '
        "done; "
        "done; "
        "true"
    )

    def _kill_exec_leftovers(self) -> str | None:
        """Best-effort synchronous sweep of everything the timed-out command
        left running inside the session container. Returns None when the
        sweep completed, or a one-line failure description for the result's
        stderr -- never raises, for the same reason as `_force_remove`."""
        if not self.container_id:
            return "the session container is gone; nothing to sweep"
        try:
            proc = subprocess.run(
                ["docker", "exec", self.container_id, "sh", "-c", self.KILL_SWEEP],
                capture_output=True,
                text=True,
                timeout=DockerSandbox.CLEANUP_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"the in-container kill sweep did not complete ({type(exc).__name__})"
        if proc.returncode != 0:
            return f"the in-container kill sweep failed: {proc.stderr.strip()[:200]}"
        return None

    def exec(self, command: list[str], workdir: str = "/work") -> SandboxResult:
        if not self.container_id:
            raise SandboxUnavailable("session is not running; call start() first")
        self.exec_count += 1
        try:
            proc = subprocess.run(
                ["docker", "exec", "--workdir", workdir, self.container_id, *command],
                capture_output=True,
                text=True,
                timeout=self.policy.wall_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            # Same bug shape as the one-shot path, different termination unit.
            # The killed process was the docker *client*; the command inside
            # the container ran on. The container cannot be removed here --
            # it is the session, shared across episodes -- so the termination
            # unit is the process: everything in the container but the keeper
            # is SIGKILLed, synchronously, before this result is returned.
            # Best-effort in the one way userspace cannot close; see
            # KILL_SWEEP.
            sweep_failure = self._kill_exec_leftovers()
            stderr = "wall-clock limit exceeded"
            if sweep_failure is not None:
                stderr += f"; {sweep_failure} -- the command may still be running"
            stdout = exc.stdout or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(errors="replace")
            return SandboxResult(124, stdout, stderr, timed_out=True)
        return SandboxResult(proc.returncode, proc.stdout, proc.stderr)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by someone else
    return True


def session_containers() -> list[tuple[str, str, int | None, bool]]:
    """Every Assay session container: (id, label, creating pid, still live)."""
    if not docker_available():
        return []
    proc = subprocess.run(
        [
            "docker", "ps", "--filter", "label=assay-session",
            # .Labels is a comma-joined string in ps templates, not a map --
            # `index` on it silently yields nothing and every container
            # disappears from the listing.
            "--format", '{{.ID}}\t{{.Label "assay-session"}}\t{{.Label "assay-pid"}}',
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    rows = []
    for line in proc.stdout.strip().splitlines():
        parts = line.split("\t")
        if not parts or not parts[0]:
            continue
        container_id = parts[0]
        label = parts[1] if len(parts) > 1 else ""
        pid = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
        # No pid label means the container predates pid labelling. Unknown, so
        # treated as live: reaping something that might be in use is worse than
        # leaving it for an explicit --all.
        live = _pid_alive(pid) if pid is not None else True
        rows.append((container_id, label, pid, live))
    return rows


def orphaned_sessions() -> list[tuple[str, str]]:
    """Containers whose creating process is gone.

    A session is removed in stop(), but a killed or crashed process never gets
    there. Liveness is decided by whether the creating pid still exists -- an
    earlier version reaped by label alone, which would have torn down a running
    audit to tidy up after a dead one.
    """
    return [
        (container_id, label)
        for container_id, label, _pid, live in session_containers()
        if not live
    ]


def unlabelled_sessions() -> list[tuple[str, str]]:
    """Session containers with no creating pid recorded, so liveness is
    unknown. Removed only when explicitly asked for."""
    return [
        (container_id, label)
        for container_id, label, pid, _live in session_containers()
        if pid is None
    ]

