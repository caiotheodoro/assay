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

One thing gets approved here that Docker cannot contain. `InProcessRequest`
covers third-party code Assay runs inside its own interpreter -- inspect_ai
scorers, which are ordinary Python closures and cannot be handed to a container
without rebuilding the ecosystem's runtime inside the image. That is a real
hole in the containment story, it is smaller than the alternative, and it goes
through the same gate and is named on the card rather than going unmentioned.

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

import os as os

# Compatibility for tests and callers that patched the stdlib modules through
# the original single-module implementation. These are the same module objects
# used by assay.sandbox.docker.
import shutil as shutil
import subprocess as subprocess
import sys as sys
import uuid as uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import (  # noqa: UP035 - graded-commit compatibility re-exports the original typing objects
    Any,
    Callable,
    ClassVar,
    Protocol,
    TextIO,
)

from .._module_compat import install_rebinding_compatibility as _install_rebinding_compatibility
from . import approval as _approval_module
from . import docker as _docker_module
from . import policy as _policy_module
from .approval import (
    _PROCESS_APPROVER as _PROCESS_APPROVER,
)
from .approval import (
    _PROMPT as _PROMPT,
)
from .approval import (
    NO_TERMINAL,
    Approver,
    AutoApprove,
    DenyAll,
    PromptApprover,
    approver_from_environment,
    approver_record,
    current_approver,
    set_approver,
)
from .docker import (
    DockerSandbox,
    SandboxSession,
    docker_available,
    orphaned_sessions,
    session_containers,
    unlabelled_sessions,
)
from .docker import (
    _pid_alive as _pid_alive,
)
from .policy import (
    _BARE_TRUE as _BARE_TRUE,
)
from .policy import (
    _FALSEY as _FALSEY,
)
from .policy import (
    APPROVE_ALL_ENV,
    ApprovalDenied,
    ExecRequest,
    InProcessRequest,
    Mount,
    SandboxPolicy,
    SandboxResult,
    SandboxUnavailable,
    describe,
    summarise,
)

__all__ = [
    "APPROVE_ALL_ENV",
    "Any",
    "ApprovalDenied",
    "Approver",
    "AutoApprove",
    "Callable",
    "ClassVar",
    "DenyAll",
    "DockerSandbox",
    "ExecRequest",
    "InProcessRequest",
    "Mount",
    "NO_TERMINAL",
    "Path",
    "PromptApprover",
    "Protocol",
    "SandboxPolicy",
    "SandboxResult",
    "SandboxSession",
    "SandboxUnavailable",
    "TextIO",
    "annotations",
    "approver_from_environment",
    "approver_record",
    "current_approver",
    "dataclass",
    "describe",
    "docker_available",
    "field",
    "orphaned_sessions",
    "os",
    "session_containers",
    "set_approver",
    "shutil",
    "subprocess",
    "summarise",
    "sys",
    "unlabelled_sessions",
    "uuid",
]

_install_rebinding_compatibility(sys.modules[__name__], (_policy_module, _approval_module, _docker_module))
del _policy_module, _approval_module, _docker_module, _install_rebinding_compatibility
