"""Policy, request, and result types for sandboxed execution."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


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


@dataclass(frozen=True)
class InProcessRequest:
    """Third-party code that will run in *this* interpreter, uncontained.

    There is no image, no `--cap-drop ALL` and no network namespace on this
    path: the code gets the auditor's filesystem, environment variables and
    network. It is a separate type from `ExecRequest` precisely so that an
    approver, a log line or a card can never mistake one for the other.
    """

    #: What is about to run, in one line.
    what: str
    #: Why it is not in a container, in a sentence a reader can argue with.
    why_not_sandboxed: str
    #: The specific third-party callables about to be invoked.
    callables: list[str] = field(default_factory=list)
    #: What saying yes exposes.
    risk: str = (
        "this code runs with the auditor's filesystem, environment variables and "
        "network access; none of the Docker containment applies to it"
    )


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


def describe(request: ExecRequest | InProcessRequest) -> list[str]:
    """Everything an approver has to see before it can honestly answer.

    One function, so the terminal prompt, the Environment Card and the exported
    trajectory cannot describe the same request differently.
    """
    if isinstance(request, InProcessRequest):
        lines = [
            "  UNCONTAINED  this runs inside the Assay process, not in a container",
            f"  what         {request.what}",
            f"  why          {request.why_not_sandboxed}",
            f"  risk         {request.risk}",
        ]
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
        f"wall={p.wall_seconds}s read_only_root={p.read_only_root}",
    ]
    if request.mounts:
        lines += [f"  mount        {m.source} -> {m.target} ({'ro' if m.read_only else 'rw'})" for m in request.mounts]
    else:
        lines.append("  mount        none")
    return lines


def summarise(request: ExecRequest | InProcessRequest) -> str:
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
